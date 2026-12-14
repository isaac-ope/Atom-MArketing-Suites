"""Configure and run typed marketing agents; no unrestricted model execution."""
import time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.telemetry import ids,record_transition
from app.api.lifecycle import admin,owned
from app.api.marketing_intelligence import current_member
from app.models.agents import AgentDefinition,AgentRun,AgentCheckpoint
from app.models.marketing_data import MarketingDataset
from app.models.lifecycle import LandingRelease
from app.models.research import CompetitorWatch
from app.services import agents as svc,visibility

router=APIRouter(prefix="/api/agents",tags=["agents"])
def view(row):
    return {"id":row.id,"name":row.name,"enabled":row.enabled,"interval_minutes":row.interval_minutes,
        "next_run":row.next_run,"active_run":row.active_run,"configuration":row.configuration,"created_at":row.created_at}
def run_view(r):
    return {"id":r.id,"agent_id":r.agent_id,"status":r.status,"created_at":r.created_at,"started_at":r.started_at,"finished_at":r.finished_at,
            "origin":r.origin}
def checkpoint_view(r):
    return {"id":r.id,"step_index":r.step_index,"kind":r.kind,"status":r.status,"started_at":r.started_at,"finished_at":r.finished_at,"result":r.result}
def queue(db,a,actor,key):
    r=AgentRun(org_id=a.org_id,agent_id=a.id,request_key=key,configuration=a.configuration,origin=ids(),requested_by=actor,created_at=int(time.time()))
    db.add(r);db.flush()
    for i,step in enumerate(a.configuration["steps"]):
        db.add(AgentCheckpoint(org_id=a.org_id,run_id=r.id,step_index=i,kind=step["kind"],status="queued"))
    record_transition(db,a.org_id,"agent",r.id,"queued",actor)
    return r
@router.get("/capabilities")
def capabilities(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"worker_enabled":settings.marketing_agents_enabled,"model_summary":svc.model_summary_allowed() and m.org_id!="org-demo-001",
        "visibility_providers":visibility.available_providers(m.org_id),"external_writes":False}
@router.post("",status_code=201)
def create(body:svc.Definition,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if db.query(AgentDefinition).filter_by(org_id=m.org_id,enabled=True).count()>=10:raise HTTPException(409,"Active agent limit reached")
    for s in body.steps:
        if s.kind=="ads_audit":owned(db,MarketingDataset,m.org_id,s.dataset_id)
        if s.kind=="page_report":owned(db,LandingRelease,m.org_id,s.page_id)
        if s.kind=="competitor":owned(db,CompetitorWatch,m.org_id,s.watch_id)
        if s.kind=="visibility" and s.provider not in visibility.available_providers(m.org_id):raise HTTPException(409,"Visibility provider unavailable")
        if s.kind=="summary" and s.use_model and (not svc.model_summary_allowed() or m.org_id=="org-demo-001"):raise HTTPException(409,"Model synthesis unavailable")
    now=int(time.time())
    row=AgentDefinition(org_id=m.org_id,name=body.name,configuration=body.model_dump(mode="json"),created_by=m.id,
        interval_minutes=body.interval_minutes,next_run=now+body.interval_minutes*60 if body.interval_minutes else None,
        created_at=now)
    db.add(row);db.commit();return view(row)
@router.get("")
def agents(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[view(r) for r in db.query(AgentDefinition).filter_by(org_id=m.org_id).order_by(AgentDefinition.created_at.desc()).limit(100).all()]}
@router.post("/{id}/run",status_code=201)
def run(id:str,body:svc.RunRequest,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);a=owned(db,AgentDefinition,m.org_id,id)
    key="manual:"+body.request_key
    old=db.query(AgentRun).filter_by(org_id=m.org_id,agent_id=id,request_key=key).first()
    if old:return run_view(old)
    if not a.enabled:raise HTTPException(409,"Agent stopped")
    if db.query(AgentRun).filter(AgentRun.org_id==m.org_id,AgentRun.status.in_(["queued","running"])).count()>=10:
        raise HTTPException(409,"Workspace agent queue is full")
    try:r=queue(db,a,m.id,key);db.commit()
    except IntegrityError:
        db.rollback();r=db.query(AgentRun).filter_by(org_id=m.org_id,agent_id=id,request_key=key).first()
        if not r:raise HTTPException(409,"Agent queue changed") from None
    return run_view(r)
@router.post("/{id}/stop")
def stop(id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);a=owned(db,AgentDefinition,m.org_id,id);a.enabled=False
    now=int(time.time())
    queued=db.query(AgentRun).filter_by(org_id=m.org_id,agent_id=id,status="queued").all()
    for r in queued:
        changed=db.execute(update(AgentRun).where(AgentRun.id==r.id,AgentRun.status=="queued").values(status="cancelled",finished_at=now),execution_options={"synchronize_session":False})
        if changed.rowcount==1:
            db.execute(update(AgentCheckpoint).where(AgentCheckpoint.run_id==r.id,AgentCheckpoint.status=="queued").values(status="skipped",finished_at=now))
            record_transition(db,m.org_id,"agent",r.id,"cancelled",m.id)
    db.commit();return view(a)
@router.get("/runs")
def runs(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[run_view(r) for r in db.query(AgentRun).filter_by(org_id=m.org_id).order_by(AgentRun.created_at.desc()).limit(limit).all()]}
@router.get("/runs/{id}")
def receipt(id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);r=owned(db,AgentRun,m.org_id,id)
    return {"run":run_view(r),"steps":[checkpoint_view(s) for s in db.query(AgentCheckpoint).filter_by(org_id=m.org_id,run_id=id).order_by(AgentCheckpoint.step_index).all()]}
