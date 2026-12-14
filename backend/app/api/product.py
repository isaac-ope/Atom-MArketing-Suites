"""Record-first campaign planning, evidence reports, CRM and verified connection health."""
import time
from datetime import date,datetime,timezone
from collections import defaultdict
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import Field,model_validator
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.telemetry import record_transition
from app.core.local_auth import consume_bucket
from app.api.marketing_intelligence import current_member
from app.api.lifecycle import admin,owned,contact_view
from app.api.marketing_data import owned_dataset,dataset_view,connection_view
from app.api.growth import owned_artifact
from app.models.product import CampaignPlan
from app.models.lifecycle import Contact,ConsentEvent,Touch,Conversion
from app.models.marketing_data import DataConnection
from app.services import evidence as ev,provider_data as pd
from app.services.growth import Contract,Short,http_url
from app.services.lifecycle import ContactInput,Stage

router=APIRouter(prefix="/api/product",tags=["product-workspaces"])

class Plan(Contract):
    name:Short
    provider:Literal["google_ads","meta_ads","tiktok_ads","linkedin_ads","microsoft_ads","reddit_ads","pinterest_ads","snapchat_ads","youtube_ads","amazon_ads","apple_ads","x_ads"]
    objective:Literal["awareness","traffic","leads","sales"]
    audience:str=Field(min_length=1,max_length=2000)
    destination:str=Field(min_length=8,max_length=2048)
    currency:str=Field(pattern="^[A-Z]{3}$")
    daily_budget:float=Field(gt=0,le=1e9)
    start_date:date
    end_date:date
    ad_copy_id:Short|None=None
    ad_copy_revision:int|None=Field(default=None,ge=1)
    @model_validator(mode="after")
    def valid(self):
        http_url(self.destination)
        if self.start_date>self.end_date or (self.end_date-self.start_date).days>365:raise ValueError("Choose an ordered period of at most 366 days")
        if bool(self.ad_copy_id)!=bool(self.ad_copy_revision):raise ValueError("Select a saved copy revision or no copy")
        return self

class PlanEdit(Contract):
    expected_revision:int=Field(ge=1)
    plan:Plan
    status:Literal["draft","ready_for_manual_setup","archived"]="draft"

def plan_view(r):
    return {"id":r.id,"revision":r.revision,"plan":r.payload,"status":r.status,
            "created_at":r.created_at,"updated_at":r.updated_at,"execution":"not_performed",
            "limitation":"Local campaign plan only; no provider campaign was created."}

def checked_plan(db,member,plan):
    payload=plan.model_dump(mode="json")
    if plan.ad_copy_id:
        draft=owned_artifact(db,member.org_id,plan.ad_copy_id)
        if draft.kind!="ad_copy" or draft.revision!=plan.ad_copy_revision or draft.status!="approved":
            raise HTTPException(409,"Select an approved current ad copy revision")
        from app.api.growth import brand_for
        profile,_=brand_for(db,member.org_id)
        if draft.brand_revision!=profile.revision:raise HTTPException(409,"Ad copy brand revision is outdated")
        payload["copy_snapshot"]=draft.payload
    payload["planned_total_budget"]=round(plan.daily_budget*((plan.end_date-plan.start_date).days+1),2)
    return payload

@router.get("/campaign-plans")
def plans(request:Request,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=100000),db:Session=Depends(get_db)):
    m=current_member(request,db);q=db.query(CampaignPlan).filter_by(org_id=m.org_id)
    return {"items":[plan_view(r) for r in q.order_by(CampaignPlan.updated_at.desc(),CampaignPlan.id).offset(offset).limit(limit).all()],"total":q.count()}

@router.post("/campaign-plans",status_code=201)
def create_plan(body:Plan,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);now=int(time.time())
    r=CampaignPlan(org_id=m.org_id,payload=checked_plan(db,m,body),created_by=m.id,updated_by=m.id,created_at=now,updated_at=now)
    db.add(r);db.flush();record_transition(db,m.org_id,"campaign_plan",r.id,"succeeded",m.id);db.commit()
    return plan_view(r)

@router.put("/campaign-plans/{plan_id}")
def edit_plan(plan_id:str,body:PlanEdit,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,CampaignPlan,m.org_id,plan_id)
    payload=checked_plan(db,m,body.plan)
    n=db.execute(update(CampaignPlan).where(CampaignPlan.org_id==m.org_id,CampaignPlan.id==r.id,CampaignPlan.revision==body.expected_revision)
        .values(payload=payload,status=body.status,revision=CampaignPlan.revision+1,updated_by=m.id,updated_at=int(time.time())),execution_options={"synchronize_session":False})
    if n.rowcount!=1:db.rollback();raise HTTPException(409,"Campaign plan changed; reload")
    record_transition(db,m.org_id,"campaign_plan",r.id,"succeeded",m.id);db.commit();db.refresh(r)
    return plan_view(r)

def summarize(row):
    data=ev.DatasetInput.model_validate(row.payload);report=ev.diagnostics(data,ev.AuditTargets(),source=row.source)
    campaigns={}
    for finding in report["findings"]:
        item=finding["evidence"];campaigns[item["campaign_id"]]=item
    daily=defaultdict(list)
    for item in data.rows:daily[item.day.isoformat()].append(item)
    trend=[{"day":day,**ev.total_metrics(rows)} for day,rows in sorted(daily.items())]
    totals=report["totals"];totals={**totals,"roas":ev.quotient(totals["conversion_value"],totals["spend"]),"cpa":ev.quotient(totals["spend"],totals["conversions"])}
    return data,totals,list(campaigns.values()),trend

@router.get("/datasets/{dataset_id}/report")
def dataset_report(dataset_id:str,request:Request,search:str=Query("",max_length=160),status:Literal["active","paused","other","unknown"]|None=None,
                   offset:int=Query(0,ge=0,le=100000),limit:int=Query(25,ge=1,le=100),sort:Literal["spend","conversion_value","roas","clicks","name"]="spend",
                   compare_id:str|None=Query(None,max_length=100),db:Session=Depends(get_db)):
    m=current_member(request,db);row=owned_dataset(db,m.org_id,dataset_id)
    data,totals,campaigns,trend=summarize(row)
    term=search.strip().casefold()
    matched=[c for c in campaigns if (not term or term in c["campaign_name"].casefold() or term in c["campaign_id"].casefold()) and (not status or c["latest_reported_status"]==status)]
    if sort=="name":matched.sort(key=lambda c:(c["campaign_name"].casefold(),c["campaign_id"]))
    else:matched.sort(key=lambda c:(c["metrics"].get(sort) is None,-(c["metrics"].get(sort) or 0),c["campaign_id"]))
    comparison=None
    if compare_id:
        prior=owned_dataset(db,m.org_id,compare_id)
        if (prior.provider,prior.account_id,prior.currency,prior.attribution)!=(row.provider,row.account_id,row.currency,row.attribution):
            raise HTTPException(422,"Compare periods from the same account, currency and attribution definition")
        if prior.end_date>=row.start_date:raise HTTPException(422,"Select an earlier non-overlapping comparison period")
        old,baseline,_,_=summarize(prior)
        comparison={"dataset":dataset_view(prior),"totals":baseline,"equal_period_length":(data.end_date-data.start_date)==(old.end_date-old.start_date),
                    "change_pct":{k:ev.quotient(v-baseline[k],baseline[k],100) if v is not None and baseline[k] is not None else None for k,v in totals.items()}}
    return {"dataset":dataset_view(row),"totals":totals,"items":matched[offset:offset+limit],"total":len(matched),"campaign_count":len(campaigns),"trend":trend,
            "comparison":comparison,"limitations":["Totals and trend cover the entire selected dataset; filters apply to campaign rows.","Missing days are not zero; values are reported, not causal."]}

class ImportContacts(Contract):
    contacts:list[ContactInput]=Field(min_length=1,max_length=500)
    preview:bool=True

@router.post("/contacts/import")
def import_contacts(body:ImportContacts,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);unique={}
    for c in body.contacts:unique.setdefault(c.email,c)
    existing={x[0] for x in db.query(Contact.email_key).filter(Contact.org_id==m.org_id,Contact.email_key.in_(list(unique))).all()}
    new=[c for key,c in unique.items() if key not in existing]
    result={"preview":body.preview,"received":len(body.contacts),"duplicates_in_file":len(body.contacts)-len(unique),"existing":len(existing),
            "new_contacts":len(new),"inserted":0,"consent":"none"}
    if body.preview:return result
    now=int(time.time())
    for c in new:db.add(Contact(org_id=m.org_id,email_key=c.email,name=c.name,tags=c.tags,created_at=now,updated_at=now))
    try:
        record_transition(db,m.org_id,"crm",None,"succeeded",m.id);db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,"Contacts changed during import; preview again") from None
    result["inserted"]=len(new);return result

class ContactRef(Contract):
    id:Short
    revision:int=Field(ge=1)
class BulkStage(Contract):
    contacts:list[ContactRef]=Field(min_length=1,max_length=200)
    stage:Stage
    @model_validator(mode="after")
    def unique(self):
        if len({c.id for c in self.contacts})!=len(self.contacts):raise ValueError("Duplicate contacts")
        return self

@router.post("/contacts/stage")
def bulk_stage(body:BulkStage,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    for ref in body.contacts:
        n=db.execute(update(Contact).where(Contact.org_id==m.org_id,Contact.id==ref.id,Contact.revision==ref.revision)
                     .values(stage=body.stage,revision=Contact.revision+1,updated_at=int(time.time())),execution_options={"synchronize_session":False})
        if n.rowcount!=1:db.rollback();raise HTTPException(409,"One or more contacts changed or are unavailable; no changes saved")
    record_transition(db,m.org_id,"crm",None,"succeeded",m.id);db.commit();return {"updated":len(body.contacts),"stage":body.stage}

@router.get("/contacts/{contact_id}/timeline")
def timeline(contact_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);c=owned(db,Contact,m.org_id,contact_id)
    events=[]
    for r in db.query(ConsentEvent).filter_by(org_id=m.org_id,contact_id=c.id).order_by(ConsentEvent.created_at.desc()).limit(100).all():
        events.append({"kind":"permission","at":r.created_at,"status":r.status,"evidence":r.evidence})
    for r in db.query(Touch).filter_by(org_id=m.org_id,contact_id=c.id).order_by(Touch.occurred_at.desc()).limit(100).all():
        events.append({"kind":"touch","at":r.occurred_at,"source":r.source,"medium":r.medium,"campaign":r.campaign,"provenance":r.provenance})
    for r in db.query(Conversion).filter_by(org_id=m.org_id,contact_id=c.id).order_by(Conversion.occurred_at.desc()).limit(100).all():
        events.append({"kind":"conversion","at":r.occurred_at,"value_minor":r.value_minor,"currency":r.currency})
    events.sort(key=lambda r:r["at"],reverse=True)
    return {"contact":contact_view(c),"items":events[:100],"limited":len(events)>=100}

@router.post("/connections/{connection_id}/verify")
def verify_connection(connection_id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,DataConnection,m.org_id,connection_id)
    if not r.enabled or m.org_id=="org-demo-001":raise HTTPException(409,"Active production connection required")
    if not consume_bucket(db,"connection-verify:"+m.org_id,seconds=86400,limit=30,now=int(time.time())):
        db.rollback();raise HTTPException(429,"Verification limit reached")
    secret,config,provider,account=r.secret,r.configuration,r.provider,r.account_id;db.commit()
    try:name,currency=pd.verify(provider,account,pd.decrypt(secret),config)
    except pd.ProviderError:
        record_transition(db,m.org_id,"connection",r.id,"failed",m.id);db.commit()
        raise HTTPException(502,"Provider verification failed; check permissions or reconnect") from None
    if currency!=r.currency:raise HTTPException(409,"Provider currency changed; reconnect")
    n=db.execute(update(DataConnection).where(DataConnection.id==r.id,DataConnection.org_id==m.org_id,DataConnection.enabled==True,DataConnection.secret==secret)
                 .values(account_name=str(name)[:300],verified_at=datetime.now(timezone.utc)),execution_options={"synchronize_session":False})
    if n.rowcount!=1:db.rollback();raise HTTPException(409,"Connection changed during verification")
    record_transition(db,m.org_id,"connection",r.id,"verified",m.id);db.commit();db.refresh(r)
    return connection_view(r)
