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
