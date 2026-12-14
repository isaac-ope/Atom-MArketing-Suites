"""Separate, fail-closed polling worker. No autonomous provider mutations."""
import logging
import time
from datetime import date,timedelta
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from app.core.config import settings,validate_runtime
from app.core.telemetry import configure, worker_span, record_transition, heartbeat, emit, prune_operations
from app.core.database import SessionLocal,init_db
from app.models.monitoring import MarketingSchedule,MonitoringRun
from app.models.marketing_data import DataConnection,MarketingDataset
from app.models.user import User,Organization
from app.api.marketing_data import store,dataset_view
from app.services.provider_data import fetch_dataset,ProviderError
from app.services.evidence import DatasetInput,AuditTargets,diagnostics

LOG=logging.getLogger("atom.marketing.worker")
MAX_RUN_SECONDS=900


def claim(db,now):
    # Optimistic compare-and-swap works in SQLite and PostgreSQL.
    schedules=db.query(MarketingSchedule).filter(
        MarketingSchedule.enabled.is_(True),MarketingSchedule.next_run<=now
    ).order_by(MarketingSchedule.next_run,MarketingSchedule.id).limit(20).all()
    for schedule in schedules:
        slot=schedule.next_run
        changed=db.execute(update(MarketingSchedule).where(
            MarketingSchedule.id==schedule.id,MarketingSchedule.enabled.is_(True),
            MarketingSchedule.next_run==slot
        ).values(next_run=now+schedule.interval_minutes*60),execution_options={"synchronize_session":False})
        if changed.rowcount!=1:
            db.rollback()
            continue
        run=MonitoringRun(org_id=schedule.org_id,schedule_id=schedule.id,
                          scheduled_for=slot,started_at=now,status="running")
        db.add(run)
        try:
            db.flush()
            record_transition(db,run.org_id,'monitoring',run.id,'claimed')
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        return run.id
    return None


def abandon_interrupted(db,now):
    db.execute(update(MonitoringRun).where(MonitoringRun.status=="running",
                                          MonitoringRun.started_at<now-MAX_RUN_SECONDS)
               .values(status="interrupted",finished_at=now,result={"reason":"Worker lease expired; no successful report was recorded"}),
               execution_options={"synchronize_session":False})
    db.commit()


def finish(db,run_id,status,result,dataset_id=None):
    changed=db.execute(update(MonitoringRun).where(MonitoringRun.id==run_id,MonitoringRun.status=="running")
        .values(status=status,finished_at=int(time.time()),result=result,dataset_id=dataset_id),
        execution_options={"synchronize_session":False})
    if changed.rowcount==1:
        row=db.get(MonitoringRun,run_id)
        record_transition(db,row.org_id,'monitoring',run_id,status)
    db.commit()
    return changed.rowcount==1


def execute(db,run_id):
    run=db.get(MonitoringRun,run_id)
    if not run or run.status!="running":
        return
    schedule=db.get(MarketingSchedule,run.schedule_id)
    if not schedule or not schedule.enabled or schedule.org_id!=run.org_id:
        finish(db,run_id,"cancelled",{"reason":"Schedule disabled"})
        return
    member=db.query(User).filter_by(id=schedule.created_by,org_id=run.org_id).first()
    if not member or not db.get(Organization,run.org_id) or not isinstance(member.roles,list) or "app_admin" not in member.roles:
        finish(db,run_id,"cancelled",{"reason":"Schedule owner no longer has administrator access"})
        return
    cfg=schedule.configuration
    if schedule.connection_id:
        connection=db.query(DataConnection).filter_by(id=schedule.connection_id,org_id=run.org_id,enabled=True).first()
        if not connection:
            finish(db,run_id,"failed",{"reason":"Provider connection unavailable"})
            return
        prior_secret=connection.secret
        end=date.today()-timedelta(days=cfg["reporting_lag_days"])
        start=end-timedelta(days=cfg["lookback_days"]-1)
        try:
            data=fetch_dataset(connection,start,end)
            db.refresh(connection)
            db.refresh(schedule)
            if not schedule.enabled or not connection.enabled or connection.secret!=prior_secret:
                finish(db,run_id,"cancelled",{"reason":"Schedule or provider connection changed during refresh"})
                return
            dataset=store(db,member,data,"provider_api",connection.id)
        except ProviderError:
            db.rollback()
            finish(db,run_id,"failed",{"reason":"Provider refresh failed; no current data reported"})
            return
    else:
        # Only the exact selected account, source type, currency and attribution.
        dataset=db.query(MarketingDataset).filter_by(org_id=run.org_id,provider=cfg["provider"],
            account_id=cfg["account_id"],currency=cfg["currency"],attribution=cfg["attribution"],
            source="user_import").order_by(MarketingDataset.end_date.desc(),MarketingDataset.created_at.desc()).first()
        if not dataset:
            finish(db,run_id,"failed",{"reason":"No comparable imported dataset"})
            return
    age=(date.today()-date.fromisoformat(dataset.end_date)).days
    if age>cfg["max_age_days"]:
        finish(db,run_id,"stale",{"reason":"Dataset outside configured freshness limit","age_days":age,
                                  "dataset":dataset_view(dataset)},dataset.id)
        return
    report=diagnostics(DatasetInput.model_validate(dataset.payload),AuditTargets.model_validate(cfg["targets"]),source=dataset.source)
    result={"version":"monitoring-report/1","dataset":dataset_view(dataset),"audit":report,
            "age_days":age,"external_execution":"none"}
    finish(db,run_id,"succeeded",result,dataset.id)


def tick():
    with SessionLocal() as db:
        now=int(time.time())
        abandon_interrupted(db,now)
        run_id=claim(db,now)
    if not run_id:
        return False
    with SessionLocal() as db:
        try:
            with worker_span('monitoring',run_id):execute(db,run_id)
        except Exception:
            db.rollback()
            # No provider response, raw credentials or tenant payloads are logged.
            LOG.error("Marketing monitoring run failed: %s",run_id)
            finish(db,run_id,"failed",{"reason":"Monitoring job failed; investigate worker health"})
    return True


def main():
    if not settings.marketing_worker_enabled:
        raise RuntimeError("MARKETING_WORKER_ENABLED must be true")
    configure('atom-marketing-monitoring')
    validate_runtime()
    init_db()
    while True:
        try:
            from app.services.research import competitor_tick
            heartbeat('monitoring')
            prune_operations()
            ran=tick()
            with worker_span('competitor'):watched=competitor_tick()
            if not ran and not watched:
                time.sleep(15)
        except Exception:
            LOG.error("Marketing worker database unavailable; retrying")
            time.sleep(30)


if __name__=="__main__":
    main()
