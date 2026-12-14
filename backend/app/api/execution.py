"""Fail-closed single-campaign pause execution.

No model or scheduler can call these endpoints automatically. A separate admin
reviews an immutable preview; dispatch is explicit and off by default.
"""
import hashlib,json,time
from datetime import date,datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import update,case
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.api.marketing_intelligence import current_member,review_permission,check_write_origin
from app.api.marketing_data import owned_dataset
from app.models.marketing_data import DataConnection
from app.models.execution import ExecutionIntent,ExecutionPolicy
from app.models.user import User
from app.services import provider_data

router=APIRouter(prefix="/api/execution",tags=["execution"])
PREVIEW_TTL=900
RECONCILE_AFTER=600


class Contract(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)


class PolicyInput(Contract):
    enabled:bool
    expected_revision:int=Field(ge=0)
    daily_limit:int=Field(default=1,ge=1,le=20)


class PreviewInput(Contract):
    dataset_id:str=Field(min_length=1,max_length=100)
    campaign_id:str=Field(pattern=r"^[0-9]{1,30}$")
    request_key:str=Field(min_length=8,max_length=100,pattern=r"^[A-Za-z0-9_.:-]+$")
    reason:str=Field(min_length=10,max_length=1000)


class ReviewInput(Contract):
    decision:Literal["approve","dismiss"]
    preview_fingerprint:str=Field(pattern=r"^[a-f0-9]{64}$")


class ExecuteInput(Contract):
    confirm:Literal["pause_campaign"]
    preview_fingerprint:str=Field(pattern=r"^[a-f0-9]{64}$")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def connection_digest(row):
    return digest({"credential":row.secret,"configuration":row.configuration,"currency":row.currency,"attribution":row.attribution})


def policy_view(row):
    return {"enabled":row.enabled if row else False,"revision":row.revision if row else 0,
            "daily_limit":row.daily_limit if row else 1,"global_gate":settings.allow_campaign_pause,
            "active_intent":row.active_intent if row else None,
            "operation":"pause_campaign","live_verification_required":True}


def intent_view(row):
    return {"id":row.id,"dataset_id":row.dataset_id,"connection_id":row.connection_id,
            "campaign_id":row.campaign_id,"preview":row.preview,"reason":row.reason,
            "preview_fingerprint":row.preview_fingerprint,"status":row.status,
            "requested_by":row.requested_by,"reviewed_by":row.reviewed_by,"executed_by":row.executed_by,
            "created_at":row.created_at,"expires_at":row.expires_at,"reviewed_at":row.reviewed_at,
            "started_at":row.started_at,"finished_at":row.finished_at,"result":row.result}


def member_admin(request,db):
    check_write_origin(request)
    member=current_member(request,db)
    review_permission(member)
    if member.org_id=="org-demo-001":
        raise HTTPException(403,"External actions are disabled in the demo workspace")
    return member


def owned_intent(db,org_id,intent_id):
    row=db.query(ExecutionIntent).filter_by(id=intent_id,org_id=org_id).first()
    if not row:
        raise HTTPException(404,"Execution intent not found")
    return row


def active_connection(db,org_id,connection_id):
    row=db.query(DataConnection).filter_by(id=connection_id,org_id=org_id,enabled=True).first()
    if not row or row.provider not in provider_data.NATIVE:
        raise HTTPException(409,"Verified native connection unavailable")
    return row


def active_admin(db,org_id,user_id):
    user=db.query(User).filter_by(id=user_id,org_id=org_id).first()
    return bool(user and isinstance(user.roles,list) and "app_admin" in user.roles)


def policy_for(db,org_id,revision=None):
    row=db.get(ExecutionPolicy,org_id)
    if not row or not row.enabled or (revision is not None and row.revision!=revision):
        raise HTTPException(409,"Execution policy disabled or changed")
    return row


def assert_preview(row,fingerprint):
    if row.preview_fingerprint!=fingerprint:
        raise HTTPException(409,"Preview fingerprint differs")
    if row.expires_at<=int(time.time()):
        raise HTTPException(409,"Preview expired; create a new request")


@router.get("/policy")
def get_policy(request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    return policy_view(db.get(ExecutionPolicy,member.org_id))


@router.post("/policy")
def set_policy(body:PolicyInput,request:Request,db:Session=Depends(get_db)):
    member=member_admin(request,db);now=int(time.time())
    row=db.get(ExecutionPolicy,member.org_id)
    if not row:
        if body.expected_revision!=0:
            raise HTTPException(409,"Policy revision changed")
        row=ExecutionPolicy(org_id=member.org_id,enabled=body.enabled,revision=1,
                            daily_limit=body.daily_limit,changed_by=member.id,changed_at=now)
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409,"Policy revision changed") from None
    else:
        changed=db.execute(update(ExecutionPolicy).where(ExecutionPolicy.org_id==member.org_id,
                    ExecutionPolicy.revision==body.expected_revision).values(
                    enabled=body.enabled,revision=ExecutionPolicy.revision+1,daily_limit=body.daily_limit,
                    changed_by=member.id,changed_at=now),execution_options={"synchronize_session":False})
        if changed.rowcount!=1:
            db.rollback();raise HTTPException(409,"Policy revision changed")
        db.commit();db.refresh(row)
    return policy_view(row)


@router.post("/intents",status_code=201)
def preview(body:PreviewInput,request:Request,db:Session=Depends(get_db)):
    member=member_admin(request,db)
    req_digest=digest(body.model_dump())
    existing=db.query(ExecutionIntent).filter_by(org_id=member.org_id,request_key=body.request_key).first()
    if existing:
        if existing.request_digest!=req_digest:
            raise HTTPException(409,"Request key already used for a different preview")
        return intent_view(existing)
    policy=policy_for(db,member.org_id)
    dataset=owned_dataset(db,member.org_id,body.dataset_id)
    age=(date.today()-date.fromisoformat(dataset.end_date)).days
    if dataset.source!="provider_api" or not dataset.connection_id or not 1<=age<=7:
        raise HTTPException(422,"Pause preview requires a native provider dataset ending within the last seven days")
    if body.campaign_id not in {r["campaign_id"] for r in dataset.payload["rows"]}:
        raise HTTPException(404,"Campaign absent from selected dataset")
    connection=active_connection(db,member.org_id,dataset.connection_id)
    if (connection.account_id,connection.provider,connection.currency,connection.attribution)!=(dataset.account_id,dataset.provider,dataset.currency,dataset.attribution):
        raise HTTPException(409,"Dataset no longer matches connected account")
    prior=connection_digest(connection);revision=policy.revision
    try:
        observation=provider_data.campaign_observation(connection,body.campaign_id)
    except provider_data.ProviderError:
        raise HTTPException(502,"Provider ownership or current campaign state unavailable") from None
    if observation["status"] not in ("ACTIVE","ENABLED"):
        raise HTTPException(409,"Only currently active campaigns can be proposed for pause")
    db.refresh(connection);db.refresh(policy)
    if not connection.enabled or connection_digest(connection)!=prior or not policy.enabled or policy.revision!=revision:
        raise HTTPException(409,"Connection or policy changed during preview")
    now=int(time.time())
    detail={"operation":"pause_campaign","before":observation,"after_status":"PAUSED",
            "dataset_fingerprint":dataset.fingerprint,"dataset_period":[dataset.start_date,dataset.end_date],
            "policy_revision":revision,"expires_at":now+PREVIEW_TTL,
            "effect":"Stops future campaign delivery subject to provider processing. No budget increase. Resume is manual."}
    row=ExecutionIntent(org_id=member.org_id,request_key=body.request_key,request_digest=req_digest,
                        connection_id=connection.id,dataset_id=dataset.id,campaign_id=body.campaign_id,
                        requested_by=member.id,policy_revision=revision,connection_digest=prior,
                        preview_fingerprint=digest({"preview":detail,"reason":body.reason,"request":req_digest}),
                        preview=detail,reason=body.reason,created_at=now,expires_at=now+PREVIEW_TTL)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row=db.query(ExecutionIntent).filter_by(org_id=member.org_id,request_key=body.request_key).first()
        if not row or row.request_digest!=req_digest:
            raise HTTPException(409,"Conflicting request key") from None
    return intent_view(row)


@router.get("/intents")
def list_intents(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    member=current_member(request,db)
    return {"items":[intent_view(row) for row in db.query(ExecutionIntent).filter_by(org_id=member.org_id)
            .order_by(ExecutionIntent.created_at.desc()).limit(limit).all()]}


@router.post("/intents/{intent_id}/review")
def review(intent_id:str,body:ReviewInput,request:Request,db:Session=Depends(get_db)):
    member=member_admin(request,db)
    row=owned_intent(db,member.org_id,intent_id)
    if row.requested_by==member.id:
        raise HTTPException(403,"A different administrator must review the preview")
    assert_preview(row,body.preview_fingerprint)
    policy_for(db,member.org_id,row.policy_revision)
    if not active_admin(db,member.org_id,row.requested_by):
        raise HTTPException(409,"Requester no longer has permission")
    state="approved" if body.decision=="approve" else "dismissed"
    if row.status==state and row.reviewed_by==member.id:
        return intent_view(row)
    changed=db.execute(update(ExecutionIntent).where(ExecutionIntent.id==intent_id,
                ExecutionIntent.org_id==member.org_id,ExecutionIntent.status=="pending_review").values(
                status=state,reviewed_by=member.id,reviewed_at=int(time.time())),
                execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Intent already reviewed")
    db.commit();db.refresh(row);return intent_view(row)


def finish(db,row,status,result,release=True):
    changed=db.execute(update(ExecutionIntent).where(ExecutionIntent.id==row.id,
                ExecutionIntent.org_id==row.org_id,ExecutionIntent.status=="executing").values(
                status=status,finished_at=int(time.time()),result=result),
                execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Execution state changed")
    if release:
        db.execute(update(ExecutionPolicy).where(ExecutionPolicy.org_id==row.org_id,
                    ExecutionPolicy.active_intent==row.id).values(active_intent=None),
                    execution_options={"synchronize_session":False})
    db.commit();db.refresh(row)
    return intent_view(row)


@router.post("/intents/{intent_id}/execute")
def execute(intent_id:str,body:ExecuteInput,request:Request,db:Session=Depends(get_db)):
    member=member_admin(request,db)
    row=owned_intent(db,member.org_id,intent_id)
    if row.status in ("verified","reconciliation_required","reconciled_paused","reconciled_not_paused","failed_preflight"):
        return intent_view(row)
    if not settings.allow_campaign_pause:
        raise HTTPException(409,"Global provider mutation gate is disabled")
    assert_preview(row,body.preview_fingerprint)
    if row.status!="approved" or not row.reviewed_by or member.id!=row.reviewed_by or member.id==row.requested_by:
        raise HTTPException(403,"Only the separate approving administrator may explicitly execute")
    if not active_admin(db,row.org_id,row.requested_by):
        raise HTTPException(409,"Requester no longer has permission")
    policy_for(db,row.org_id,row.policy_revision)
    connection=active_connection(db,row.org_id,row.connection_id)
    if connection_digest(connection)!=row.connection_digest:
        raise HTTPException(409,"Provider connection changed; fresh preview required")
    day=datetime.now(timezone.utc).date().isoformat()
    count=case((ExecutionPolicy.dispatch_day==day,ExecutionPolicy.dispatch_count),else_=0)
    claimed=db.execute(update(ExecutionPolicy).where(
        ExecutionPolicy.org_id==row.org_id,ExecutionPolicy.revision==row.policy_revision,
        ExecutionPolicy.enabled.is_(True),ExecutionPolicy.active_intent.is_(None),
        count<ExecutionPolicy.daily_limit).values(active_intent=row.id,dispatch_day=day,
        dispatch_count=count+1),execution_options={"synchronize_session":False})
    changed=db.execute(update(ExecutionIntent).where(ExecutionIntent.id==row.id,
        ExecutionIntent.status=="approved",ExecutionIntent.org_id==row.org_id,
        ExecutionIntent.expires_at>int(time.time())).values(status="executing",executed_by=member.id,
        started_at=int(time.time())),execution_options={"synchronize_session":False})
    if claimed.rowcount!=1 or changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Execution limit, competing operation or expired intent")
    db.commit();db.refresh(row)
    try:
        validation=provider_data.validate_pause(connection,row.campaign_id,row.preview["before"]["status"])
    except Exception:
        db.rollback()
        return finish(db,row,"failed_preflight",{"reason":"Provider state or validation failed; no mutation dispatched"})
    # Recheck revocation and connection rotation immediately before dispatch.
    db.refresh(connection)
    policy=db.get(ExecutionPolicy,row.org_id,populate_existing=True)
    if (not settings.allow_campaign_pause or not policy or not policy.enabled or policy.revision!=row.policy_revision
        or policy.active_intent!=row.id or not connection.enabled or connection_digest(connection)!=row.connection_digest
        or row.expires_at<=int(time.time()) or not active_admin(db,row.org_id,row.requested_by)
        or not active_admin(db,row.org_id,row.reviewed_by)):
        return finish(db,row,"failed_preflight",{"reason":"Policy, approval or connection changed; no mutation dispatched"})
    # Never retry this dispatch. A timeout may mean the provider already applied it.
    try:
        receipt=provider_data.dispatch_pause(connection,row.campaign_id)
        observation=provider_data.campaign_observation(connection,row.campaign_id)
    except Exception:
        db.rollback()
        return finish(db,row,"reconciliation_required",{"validation":validation,"reason":"Mutation outcome uncertain; inspect provider state before any further action"},release=False)
    if observation["status"]!="PAUSED":
        return finish(db,row,"reconciliation_required",{"validation":validation,"receipt":receipt,"observation":observation,
            "reason":"Provider did not confirm paused state"},release=False)
    return finish(db,row,"verified",{"validation":validation,"receipt":receipt,"observation":observation,
                                    "rollback":"Manual provider resume requires a new decision"})


@router.post("/intents/{intent_id}/reconcile")
def reconcile(intent_id:str,request:Request,db:Session=Depends(get_db)):
    member=member_admin(request,db)
    row=owned_intent(db,member.org_id,intent_id)
    if row.status=="executing" and (not row.started_at or int(time.time())-row.started_at<RECONCILE_AFTER):
        raise HTTPException(409,"Execution still within its reconciliation window")
    if row.status not in ("executing","reconciliation_required"):
        raise HTTPException(409,"Intent does not need reconciliation")
    connection=active_connection(db,row.org_id,row.connection_id)
    if connection_digest(connection)!=row.connection_digest:
        raise HTTPException(409,"Connection changed; resolve in provider console")
    try:
        observation=provider_data.campaign_observation(connection,row.campaign_id)
    except provider_data.ProviderError:
        raise HTTPException(502,"Provider state unavailable; no mutation was sent") from None
    state="reconciled_paused" if observation["status"]=="PAUSED" else "reconciled_not_paused"
    changed=db.execute(update(ExecutionIntent).where(ExecutionIntent.id==row.id,
        ExecutionIntent.org_id==row.org_id,ExecutionIntent.status.in_(["executing","reconciliation_required"]))
        .values(status=state,finished_at=int(time.time()),result={"observation":observation,
        "reason":"Observed current provider state; prior mutation outcome cannot be attributed with certainty"}),
        execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Execution state changed")
    db.execute(update(ExecutionPolicy).where(ExecutionPolicy.org_id==row.org_id,
            ExecutionPolicy.active_intent==row.id).values(active_intent=None),
            execution_options={"synchronize_session":False})
    db.commit();db.refresh(row);return intent_view(row)
