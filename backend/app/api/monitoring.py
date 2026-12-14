"""Admin-configured scheduled read-only monitoring and durable reports."""
import time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy.orm import Session
from app.api.marketing_intelligence import current_member,review_permission,check_write_origin
from app.api.marketing_data import owned_dataset
from app.core.database import get_db
from app.models.marketing_data import DataConnection
from app.models.monitoring import MarketingSchedule,MonitoringRun
from app.services.evidence import AuditTargets

router=APIRouter(prefix="/api/monitoring",tags=["monitoring"])


class ScheduleInput(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=100)
    connection_id:str|None=Field(default=None,max_length=100)
    reference_dataset_id:str|None=Field(default=None,max_length=100)
    interval_minutes:int=Field(default=1440,ge=60,le=43200)
    lookback_days:int=Field(default=14,ge=1,le=31)
    reporting_lag_days:int=Field(default=2,ge=1,le=14)
    max_age_days:int=Field(default=7,ge=1,le=90)
    targets:AuditTargets=Field(default_factory=AuditTargets)

    @model_validator(mode="after")
    def validate_source(self):
        if bool(self.connection_id)==bool(self.reference_dataset_id):
            raise ValueError("Select exactly one connection or imported reference dataset")
        if self.reporting_lag_days>self.max_age_days:
            raise ValueError("Freshness limit is shorter than reporting lag")
        return self


class Change(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled:bool


def schedule_view(row):
    return {"id":row.id,"name":row.name,"connection_id":row.connection_id,
            "interval_minutes":row.interval_minutes,"configuration":row.configuration,
            "enabled":row.enabled,"next_run":row.next_run,"created_at":row.created_at}


def run_view(row,detail=False):
    return {"id":row.id,"schedule_id":row.schedule_id,"scheduled_for":row.scheduled_for,
            "started_at":row.started_at,"finished_at":row.finished_at,"status":row.status,
            "dataset_id":row.dataset_id,**({"result":row.result} if detail else {})}


@router.post("/schedules",status_code=201)
def create(body:ScheduleInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request)
    member=current_member(request,db);review_permission(member)
    if db.query(MarketingSchedule).filter_by(org_id=member.org_id,enabled=True).count()>=25:
        raise HTTPException(409,"Active schedule limit reached")
    config={"lookback_days":body.lookback_days,"reporting_lag_days":body.reporting_lag_days,
            "max_age_days":body.max_age_days,"targets":body.targets.model_dump()}
    if body.connection_id:
        connection=db.query(DataConnection).filter_by(id=body.connection_id,org_id=member.org_id,enabled=True).first()
        if not connection:
            raise HTTPException(404,"Connection not found")
        currency=connection.currency
    else:
        reference=owned_dataset(db,member.org_id,body.reference_dataset_id)
        if reference.source!="user_import":
            raise HTTPException(422,"Select an imported dataset or use its provider connection")
        currency=reference.currency
        config.update(provider=reference.provider,account_id=reference.account_id,
                      currency=reference.currency,attribution=reference.attribution)
    if body.targets.target_cpa is not None and body.targets.currency!=currency:
        raise HTTPException(422,"CPA target currency does not match source")
    now=int(time.time())
    row=MarketingSchedule(org_id=member.org_id,created_by=member.id,name=body.name,
                          connection_id=body.connection_id,configuration=config,
                          interval_minutes=body.interval_minutes,created_at=now,next_run=now)
    db.add(row);db.commit()
    return schedule_view(row)


@router.get("/schedules")
def schedules(request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    return {"items":[schedule_view(s) for s in db.query(MarketingSchedule).filter_by(org_id=member.org_id).order_by(MarketingSchedule.created_at.desc()).limit(100).all()]}


@router.post("/schedules/{schedule_id}/state")
def change(schedule_id:str,body:Change,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);member=current_member(request,db);review_permission(member)
    row=db.query(MarketingSchedule).filter_by(id=schedule_id,org_id=member.org_id).first()
    if not row:
        raise HTTPException(404,"Schedule not found")
    if body.enabled and not row.enabled:
        if db.query(MarketingSchedule).filter_by(org_id=member.org_id,enabled=True).count()>=25:
            raise HTTPException(409,"Active schedule limit reached")
        row.next_run=int(time.time())
        row.created_by=member.id
    row.enabled=body.enabled;db.commit()
    return schedule_view(row)


@router.get("/runs")
def runs(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    member=current_member(request,db)
    return {"items":[run_view(r) for r in db.query(MonitoringRun).filter_by(org_id=member.org_id).order_by(MonitoringRun.started_at.desc()).limit(limit).all()]}


@router.get("/runs/{run_id}")
def get_run(run_id:str,request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    run=db.query(MonitoringRun).filter_by(id=run_id,org_id=member.org_id).first()
    if not run:
        raise HTTPException(404,"Run not found")
    return run_view(run,detail=True)
