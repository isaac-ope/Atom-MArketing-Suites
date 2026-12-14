"""Bounded asynchronous agent runner. CAS claims, checkpoints, no uncertain replay."""
import time,logging
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from app.core.config import settings,validate_runtime
from app.core.database import SessionLocal,init_db
from app.core.telemetry import configure,worker_span,record_transition,heartbeat,prune_operations,emit
from app.core.local_auth import consume_bucket
from app.models.agents import AgentDefinition,AgentRun,AgentCheckpoint
from app.models.user import User,Organization
from app.api.agents import queue
from app.services.agents import Definition,execute_step
LEASE=900

def active_admin(db,org,id):
    u=db.query(User).filter_by(org_id=org,id=id).first()
    return bool(u and isinstance(u.roles,list) and "app_admin" in u.roles and db.get(Organization,org))

def terminal(db,r,status,now):
    changed=db.execute(update(AgentRun).where(AgentRun.id==r.id,AgentRun.status=="running")
        .values(status=status,finished_at=now,lease_until=None),execution_options={"synchronize_session":False})
    if changed.rowcount!=1:db.rollback();return False
    db.execute(update(AgentCheckpoint).where(AgentCheckpoint.run_id==r.id,AgentCheckpoint.status=="queued").values(status="skipped",finished_at=now))
    db.execute(update(AgentCheckpoint).where(AgentCheckpoint.run_id==r.id,AgentCheckpoint.status=="running").values(status="interrupted",finished_at=now))
    db.execute(update(AgentDefinition).where(AgentDefinition.id==r.agent_id,AgentDefinition.active_run==r.id).values(active_run=None))
    record_transition(db,r.org_id,"agent",r.id,status)
    db.commit();return True

def sweep(db,now):
    rows=db.query(AgentRun).filter(AgentRun.status=="running",AgentRun.lease_until<now).limit(100).all()
    for r in rows:terminal(db,r,"interrupted",now)

def schedule(db,now):
    rows=db.query(AgentDefinition).filter(AgentDefinition.enabled.is_(True),AgentDefinition.next_run<=now,
        AgentDefinition.active_run.is_(None)).order_by(AgentDefinition.next_run).limit(20).all()
    for a in rows:
        slot=a.next_run
        changed=db.execute(update(AgentDefinition).where(AgentDefinition.id==a.id,AgentDefinition.next_run==slot,AgentDefinition.enabled.is_(True))
            .values(next_run=now+a.interval_minutes*60),execution_options={"synchronize_session":False})
        if changed.rowcount!=1:db.rollback();continue
        pending=db.query(AgentRun).filter_by(agent_id=a.id,status="queued").first()
        if not pending and active_admin(db,a.org_id,a.created_by):
            try:queue(db,a,a.created_by,"schedule:"+str(slot));db.commit()
            except IntegrityError:db.rollback()
        else:db.commit()

def claim(db,now):
    rows=db.query(AgentRun).filter_by(status="queued").order_by(AgentRun.created_at,AgentRun.id).limit(100).all()
    for r in rows:
        a=db.query(AgentDefinition).filter_by(id=r.agent_id,org_id=r.org_id).first()
        if not a or not a.enabled or not active_admin(db,r.org_id,a.created_by) or not active_admin(db,r.org_id,r.requested_by):
            db.execute(update(AgentRun).where(AgentRun.id==r.id,AgentRun.status=="queued").values(status="cancelled",finished_at=now))
            db.execute(update(AgentCheckpoint).where(AgentCheckpoint.run_id==r.id,AgentCheckpoint.status=="queued").values(status="skipped",finished_at=now))
            record_transition(db,r.org_id,"agent",r.id,"cancelled");db.commit();continue
        acquired=db.execute(update(AgentDefinition).where(AgentDefinition.id==a.id,AgentDefinition.active_run.is_(None),
            AgentDefinition.enabled.is_(True)).values(active_run=r.id),execution_options={"synchronize_session":False})
        changed=db.execute(update(AgentRun).where(AgentRun.id==r.id,AgentRun.status=="queued")
            .values(status="running",started_at=now,lease_until=now+LEASE),execution_options={"synchronize_session":False})
        if acquired.rowcount!=1 or changed.rowcount!=1:db.rollback();continue
        if not consume_bucket(db,"agent:"+r.org_id,seconds=86400,limit=50,now=now):
            db.rollback();continue
        record_transition(db,r.org_id,"agent",r.id,"claimed");db.commit();return r.id
    return None

def run(db,id):
    r=db.get(AgentRun,id)
    if not r or r.status!="running":return
    definition=Definition.model_validate(r.configuration)
    with worker_span("agent",r.id,origin=r.origin):
        steps=db.query(AgentCheckpoint).filter_by(org_id=r.org_id,run_id=id).order_by(AgentCheckpoint.step_index).all()
        failed=0;done=0
        for checkpoint in steps:
            a=db.get(AgentDefinition,r.agent_id,populate_existing=True);db.refresh(r)
            if r.status!="running":return
            if not settings.marketing_agents_enabled or not a or not a.enabled or not active_admin(db,r.org_id,a.created_by) or not active_admin(db,r.org_id,r.requested_by):
                terminal(db,r,"cancelled",int(time.time()));return
            now=int(time.time())
            if now>r.lease_until or now-r.started_at>LEASE:
                terminal(db,r,"interrupted",now);return
            changed=db.execute(update(AgentCheckpoint).where(AgentCheckpoint.id==checkpoint.id,AgentCheckpoint.status=="queued")
                .values(status="running",started_at=now),execution_options={"synchronize_session":False})
            if changed.rowcount!=1:db.rollback();terminal(db,r,"interrupted",now);return
            db.commit()
            with worker_span("agent",checkpoint.id):
                try:
                    prior=[x for x in steps if x.step_index<checkpoint.step_index]
                    for x in prior:db.refresh(x)
                    result=execute_step(db,r.org_id,definition.steps[checkpoint.step_index],prior,r.id,checkpoint.step_index)
                    # Limit stored checkpoint data without silently dropping required evidence.
                    import json
                    if len(json.dumps(result,allow_nan=False))>2*1024*1024:raise ValueError("Checkpoint output exceeds storage bound")
                    status="succeeded";done+=1
                except Exception as exc:
                    db.rollback();status="failed";failed+=1
                    result={"reason":"Read operation failed or evidence unavailable","error_type":type(exc).__name__}
                    emit("agent.step_failed",level=logging.WARNING,kind="agent",entity_id=checkpoint.id,error_type=type(exc).__name__)
                db.refresh(r)
                if r.status!="running":db.rollback();return
                if int(time.time())>r.lease_until:
                    terminal(db,r,'interrupted',int(time.time()));return
                db.execute(update(AgentCheckpoint).where(AgentCheckpoint.id==checkpoint.id,AgentCheckpoint.status=="running")
                    .values(status=status,result=result,finished_at=int(time.time())),execution_options={"synchronize_session":False})
                record_transition(db,r.org_id,"agent",checkpoint.id,status);db.commit()
            if failed and definition.on_failure=="stop":break
        terminal(db,r,"partial" if failed and done else "failed" if failed else "succeeded",int(time.time()))

def tick():
    with SessionLocal() as db:
        now=int(time.time());sweep(db,now);schedule(db,now);id=claim(db,now)
    if not id:return False
    with SessionLocal() as db:
        try:run(db,id)
        except Exception as exc:
            db.rollback();r=db.get(AgentRun,id)
            if r and r.status=="running":terminal(db,r,"interrupted",int(time.time()))
            emit("agent.run_interrupted",level=logging.ERROR,kind="agent",entity_id=id,error_type=type(exc).__name__)
    return True

def main():
    if not settings.marketing_agents_enabled:raise RuntimeError("Agent worker disabled")
    configure("atom-marketing-agent");validate_runtime();init_db()
    while True:
        try:
            heartbeat("agent");prune_operations()
            if not tick():time.sleep(10)
        except Exception as exc:
            emit("agent.worker_unavailable",level=logging.ERROR,worker="agent",error_type=type(exc).__name__);time.sleep(30)
if __name__=="__main__":main()
