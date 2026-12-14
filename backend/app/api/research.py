"""Tenant-owned research reports, competitor watches and Bayesian model fitting."""
import time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.lifecycle import admin,owned
from app.api.marketing_intelligence import current_member
from app.models.research import ResearchRecord,CompetitorWatch,CompetitorRun
from app.services import research as svc,bayesian_mmm as mmm
from app.services.provider_data import ProviderError
from app.services import crowther_search
from app.core.local_auth import consume_bucket

router=APIRouter(prefix="/api/research",tags=["research"])
def record(db,m,kind,title,payload):
    r=ResearchRecord(org_id=m.org_id,kind=kind,title=title,payload=payload,created_by=m.id,created_at=int(time.time()))
    db.add(r);db.commit();return view(r,True)
def view(r,detail=False):
    return {"id":r.id,"kind":r.kind,"title":r.title,"created_at":r.created_at,**({"report":r.payload} if detail else {})}
@router.post("/mmm")
def fit(body:mmm.MMMInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    try:data=mmm.fit(body)
    except (ValueError,ArithmeticError) as exc:raise HTTPException(422,str(exc)) from None
    return record(db,m,"bayesian_mmm",body.title,{"model_input":body.model_dump(mode="json"),**data})
@router.post("/google")
def google(body:svc.GoogleReport,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if m.org_id=="org-demo-001":raise HTTPException(403,"Native credentials disabled in demo")
    try:data=svc.google_report(body)
    except (ProviderError,ValueError,TypeError,KeyError):raise HTTPException(502,"Google report unavailable; check property and OAuth scopes") from None
    return record(db,m,body.source,body.property_id,data)
@router.get("/records")
def records(request:Request,limit:int=Query(100,ge=1,le=200),db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[view(r) for r in db.query(ResearchRecord).filter_by(org_id=m.org_id).order_by(ResearchRecord.created_at.desc()).limit(limit).all()]}
@router.get("/records/{id}")
def get(id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);return view(owned(db,ResearchRecord,m.org_id,id),True)
def watch_view(w):
    return {"id":w.id,"name":w.name,"url":w.url,"enabled":w.enabled,"interval_hours":w.interval_hours,"next_run":w.next_run}
@router.post("/competitors",status_code=201)
def create(body:svc.WatchInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if db.query(CompetitorWatch).filter_by(org_id=m.org_id,enabled=True).count()>=10:raise HTTPException(409,"Watch limit reached")
    w=CompetitorWatch(org_id=m.org_id,name=body.name,url=body.url,interval_hours=body.interval_hours,
        next_run=int(time.time()),created_by=m.id)
    db.add(w);db.commit();return watch_view(w)
@router.get("/competitors")
def watches(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[watch_view(w) for w in db.query(CompetitorWatch).filter_by(org_id=m.org_id).limit(100).all()],
        "runs":[{"id":r.id,"watch_id":r.watch_id,"status":r.status,"record_id":r.record_id,"started_at":r.started_at}
            for r in db.query(CompetitorRun).filter_by(org_id=m.org_id).order_by(CompetitorRun.started_at.desc()).limit(100).all()]}
@router.post("/competitors/{id}/stop")
def stop(id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);w=owned(db,CompetitorWatch,m.org_id,id);w.enabled=False;db.commit();return watch_view(w)


@router.get("/crowther/capabilities")
def crowther_capabilities(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"configured":crowther_search.configured(m.org_id),"categories":["companies","competitors","markets","news","pricing"]}

@router.post("/crowther")
def crowther_research(body:crowther_search.ResearchInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if not crowther_search.configured(m.org_id):raise HTTPException(503,"Crowther Search is not configured for this organisation")
    if not consume_bucket(db,"crowther-research:"+m.org_id,seconds=86400,limit=30,now=int(time.time())):
        db.rollback();raise HTTPException(429,"Daily research limit reached")
    db.commit()
    try:result=crowther_search.research(m.org_id,body)
    except (ProviderError,ValueError,TypeError,KeyError,AttributeError):raise HTTPException(502,"Crowther Search could not return confirmed evidence") from None
    return record(db,m,"crowther_research",body.title,result)


@router.post("/answer",status_code=201)
def research_answer(body:crowther_search.AnswerInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if not crowther_search.configured(m.org_id):raise HTTPException(503,"Crowther Search is not configured for this organisation")
    if not consume_bucket(db,"crowther-research:"+m.org_id,seconds=86400,limit=30,now=int(time.time())):
        db.rollback();raise HTTPException(429,"Daily research limit reached")
    db.commit()
    try:result=crowther_search.answer(m.org_id,body)
    except (ProviderError,ValueError,TypeError,KeyError,AttributeError):raise HTTPException(502,"Crowther Search could not return confirmed evidence") from None
    return record(db,m,"crowther_answer",body.query[:160],result)
