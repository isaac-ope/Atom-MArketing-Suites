"""Read-only quantitative planning APIs."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.marketing_intelligence import current_member, check_write_origin
from app.services.measurement import BudgetRequest, ExperimentInput, optimize_budget, experiment

router = APIRouter(prefix="/api/measurement", tags=["measurement"])


@router.post("/budget-scenario")
def budget(body:BudgetRequest,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request)
    current_member(request, db)
    try:
        return optimize_budget(body)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.post("/experiment")
def test_experiment(body:ExperimentInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request)
    current_member(request,db)
    return experiment(body)


# Explicitly save calculated, tenant-scoped reports; never accept a caller-supplied result.
from typing import Literal
from pydantic import Field
from app.services.growth import Contract
from app.models.research import ResearchRecord
from app.api.research import record,view
from app.api.lifecycle import attribution,owned
from fastapi import Query

REPORT_KINDS=("attribution_report","experiment_report","budget_scenario","bayesian_mmm")

class AttributionReport(Contract):
    days:int=Field(default=30,ge=1,le=365)
    lookback:int=Field(default=30,ge=1,le=90)

@router.post("/reports/attribution",status_code=201)
def save_attribution(body:AttributionReport,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    data=attribution(request,body.days,body.lookback,db)
    return record(db,m,"attribution_report",f"Attribution · {body.days} days",{"inputs":body.model_dump(),**data})

@router.post("/reports/experiment",status_code=201)
def save_experiment(body:ExperimentInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    return record(db,m,"experiment_report",body.reference[:160],{"inputs":body.model_dump(mode="json"),**experiment(body)})

@router.post("/reports/budget-scenario",status_code=201)
def save_budget(body:BudgetRequest,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    try:data=optimize_budget(body)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    return record(db,m,"budget_scenario",body.evidence_reference[:160],{"inputs":body.model_dump(mode="json"),**data})

@router.get("/reports")
def reports(request:Request,kind:Literal["attribution_report","experiment_report","budget_scenario","bayesian_mmm"]|None=None,
            limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=100000),db:Session=Depends(get_db)):
    m=current_member(request,db);q=db.query(ResearchRecord).filter(ResearchRecord.org_id==m.org_id,ResearchRecord.kind.in_(REPORT_KINDS))
    if kind:q=q.filter(ResearchRecord.kind==kind)
    return {"total":q.count(),"items":[view(r) for r in q.order_by(ResearchRecord.created_at.desc(),ResearchRecord.id).offset(offset).limit(limit).all()]}

@router.get("/reports/{report_id}")
def get_report(report_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);r=owned(db,ResearchRecord,m.org_id,report_id)
    if r.kind not in REPORT_KINDS:raise HTTPException(404,"Report not found")
    return view(r,True)
