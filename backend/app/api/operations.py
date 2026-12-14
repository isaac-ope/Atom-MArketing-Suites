"""Administrator-visible tenant operations and instance readiness."""
import time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from fastapi.responses import JSONResponse
from sqlalchemy import func,text
from sqlalchemy.orm import Session
from app.core.database import get_db,SessionLocal
from app.core.config import settings
from app.models.operations import OperationEvent,WorkerHeartbeat
from app.models.delivery import DeliveryJob
from app.models.monitoring import MonitoringRun
from app.models.execution import ExecutionIntent
from app.models.research import CompetitorRun
from app.models.media import MediaJob
from app.models.agents import AgentRun,AgentDefinition
from app.models.lifecycle import Contact,LandingRelease
from app.models.growth import GrowthArtifact,BrandProfile
from app.models.marketing_data import MarketingDataset
from app.services.evidence import DatasetInput,total_metrics,quotient
from collections import defaultdict
from app.api.marketing_intelligence import current_member,review_permission

router=APIRouter(tags=["operations"])

@router.get("/ready",include_in_schema=False)
def ready():
    try:
        with SessionLocal() as db:db.execute(text("SELECT 1"))
        return {"status":"ready"}
    except Exception:return JSONResponse({"status":"not_ready"},status_code=503)

def admin(request,db):
    member=current_member(request,db);review_permission(member);return member

@router.get("/api/operations/summary")
def summary(request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);now=int(time.time())
    rows=db.query(WorkerHeartbeat.service,func.max(WorkerHeartbeat.seen_at)).group_by(WorkerHeartbeat.service).all()
    heartbeat=dict(rows)
    services=[("monitoring",settings.marketing_worker_enabled),("delivery",settings.marketing_delivery_enabled),("agent",settings.marketing_agents_enabled)]
    counts={}
    for name,model in [("delivery",DeliveryJob),("monitoring",MonitoringRun),("advertising",ExecutionIntent),("competitor",CompetitorRun),("media",MediaJob),("agent",AgentRun)]:
        counts[name]=dict(db.query(model.status,func.count()).filter(model.org_id==m.org_id).group_by(model.status).all())
    return {"as_of":now,"database":"reachable","history_enabled":settings.marketing_telemetry_enabled,
            "retention_days":max(7,min(365,settings.marketing_operations_retention_days)),
            "workers":[{"service":name,"configured":enabled,"last_seen":heartbeat.get(name),
              "state":"observed_recently" if heartbeat.get(name,0)>=now-180 else "not_observed" if enabled else "not_enabled"} for name,enabled in services],
            "records_by_status":counts,"limits":["Worker heartbeat is recent loop activity, not proof of every provider's availability.",
                  "Counts are durable records for this workspace, not global platform metrics."]}

@router.get("/api/operations/events")
def events(request:Request,limit:int=Query(50,ge=1,le=100),before:int|None=Query(None,ge=1),kind:str|None=None,
           request_id:str|None=Query(None,max_length=32),entity_id:str|None=Query(None,max_length=100),trace_id:str|None=Query(None,max_length=32),db:Session=Depends(get_db)):
    m=admin(request,db);q=db.query(OperationEvent).filter_by(org_id=m.org_id)
    if before:q=q.filter(OperationEvent.created_at<before)
    if kind:q=q.filter(OperationEvent.entity_kind==kind)
    if request_id:q=q.filter(OperationEvent.request_id==request_id)
    if entity_id:q=q.filter(OperationEvent.entity_id==entity_id)
    if trace_id:q=q.filter(OperationEvent.trace_id==trace_id)
    rows=q.order_by(OperationEvent.created_at.desc(),OperationEvent.id.desc()).limit(limit).all()
    return {"items":[{"id":r.id,"kind":r.entity_kind,"entity_id":r.entity_id,"outcome":r.outcome,"route":r.route,
        "method":r.method,"status_code":r.status_code,"elapsed_ms":r.elapsed_ms,"actor_id":r.actor_id,
        "request_id":r.request_id,"trace_id":r.trace_id,"created_at":r.created_at} for r in rows]}


@router.get("/api/operations/overview")
def overview(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);org=m.org_id
    def count(model,*predicates):return db.query(func.count()).select_from(model).filter(model.org_id==org,*predicates).scalar()
    profile=db.get(BrandProfile,org)
    latest=db.query(MarketingDataset).filter_by(org_id=org).order_by(MarketingDataset.end_date.desc(),MarketingDataset.created_at.desc(),MarketingDataset.id.desc()).first()
    evidence=None
    if latest:
        data=DatasetInput.model_validate(latest.payload)
        totals=total_metrics(data.rows)
        grouped=defaultdict(list)
        for r in data.rows:grouped[r.day].append(r)
        evidence={"id":latest.id,"provider":latest.provider,"currency":latest.currency,"source":latest.source,
            "start_date":latest.start_date,"end_date":latest.end_date,"attribution":latest.attribution,
            "totals":totals,"roas":quotient(totals["conversion_value"],totals["spend"]),
            "cpa":quotient(totals["spend"],totals["conversions"]),
            "daily":[{"day":day.isoformat(),**total_metrics(rows)} for day,rows in sorted(grouped.items())]}
    return {"as_of":int(time.time()),"demo":org=="org-demo-001","brand_saved":profile is not None,
        "metrics":{"datasets":count(MarketingDataset),"contacts":count(Contact),"published_pages":count(LandingRelease,LandingRelease.active.is_(True)),
            "content_drafts":count(GrowthArtifact),"agents":count(AgentDefinition,AgentDefinition.enabled.is_(True)),
            "attention":count(ExecutionIntent,ExecutionIntent.status.in_(["pending_review","reconciliation_required"]))+
                count(DeliveryJob,DeliveryJob.status=="uncertain")+count(AgentRun,AgentRun.status.in_(["interrupted","failed","partial"]))},
        "latest_dataset":evidence,"limits":["Only the newest saved dataset is shown; accounts, currencies and attribution definitions are not combined.",
            "Contact counts do not indicate marketing permission. Attention includes historical failed runs until retained records are reviewed."]}
