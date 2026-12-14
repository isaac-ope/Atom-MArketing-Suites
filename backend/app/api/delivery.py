"""Review and queue consent-aware journeys and social posts."""
import time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from sqlalchemy import update
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.database import get_db
from app.api.lifecycle import admin,owned
from app.api.marketing_intelligence import current_member
from app.api.growth import owned_artifact,brand_for
from app.models.lifecycle import Contact
from app.models.delivery import SocialConnection,DeliveryPlan,DeliveryJob
from app.models.user import User
from app.services import delivery as svc
from app.services.growth import DraftContent,validate_claims
from app.services.provider_data import ProviderError

router=APIRouter(prefix="/api/delivery",tags=["delivery"])

def plan_view(r):
    return {"id":r.id,"kind":r.kind,"title":r.title,"payload":r.payload,"fingerprint":r.fingerprint,
            "status":r.status,"requested_by":r.requested_by,"reviewed_by":r.reviewed_by,"created_at":r.created_at}
def job_view(r):
    return {"id":r.id,"plan_id":r.plan_id,"recipient_key":r.recipient_key,"step":r.step,"status":r.status,
            "due_at":r.due_at,"receipt":r.receipt}
def connection_view(r):
    return {"id":r.id,"provider":r.provider,"account_id":r.account_id,"name":r.name,"enabled":r.enabled}

@router.get("/capabilities")
def capabilities(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"dispatch_enabled":svc.gate(m.org_id),"smtp_configured":svc.smtp_ready(),"providers":svc.available_providers(),"media_providers":["facebook_page"],"performance_providers":["facebook_page","mastodon","x"],"text_limit_by_provider":{"x":280,"linkedin_page":3000,"mastodon":500,"facebook_page":3000}}

@router.get("/connections")
def connections(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[connection_view(r) for r in db.query(SocialConnection).filter_by(org_id=m.org_id).limit(100).all()]}

@router.post("/connections",status_code=201)
def connect(body:svc.SocialConnect,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if m.org_id=="org-demo-001":raise HTTPException(403,"Provider credentials unavailable in demo")
    try:name,endpoint,secret=svc.verify_connection(body)
    except (ProviderError,ValueError,KeyError,TypeError):raise HTTPException(422,"Could not verify publishing account") from None
    r=db.query(SocialConnection).filter_by(org_id=m.org_id,provider=body.provider,account_id=body.account_id).first()
    if r and r.enabled:raise HTTPException(409,"Disconnect existing account first")
    if r:r.name,r.endpoint,r.secret,r.enabled=name,endpoint,secret,True
    else:
        r=SocialConnection(org_id=m.org_id,provider=body.provider,account_id=body.account_id,
            name=name,endpoint=endpoint,secret=secret,created_at=int(time.time()));db.add(r)
    try:db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Connection changed") from None
    return connection_view(r)

@router.post("/connections/{id}/disconnect")
def disconnect(id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,SocialConnection,m.org_id,id)
    r.enabled=False;r.secret="";db.commit();return connection_view(r)

def checked_draft(db,m,id,revision,kind,extra):
    profile,brand=brand_for(db,m.org_id);r=owned_artifact(db,m.org_id,id)
    if r.kind!=kind or r.status!="approved" or r.revision!=revision or r.brand_revision!=profile.revision:
        raise HTTPException(409,"Select a current approved content revision")
    combined=" ".join(extra).casefold()
    if any(p.casefold() in combined for p in brand.prohibited_claims):raise HTTPException(422,"Prohibited brand claim")
    return r,profile.revision

def create_plan(db,m,kind,title,payload):
    r=DeliveryPlan(org_id=m.org_id,kind=kind,title=title,payload=payload,fingerprint=svc.digest(payload),
        requested_by=m.id,created_at=int(time.time()))
    db.add(r);db.commit();return plan_view(r)

@router.post("/journeys",status_code=201)
def journey(body:svc.Journey,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    draft,revision=checked_draft(db,m,body.draft_id,body.draft_revision,"email_sequence",
        [s.subject+" "+s.body for s in body.steps])
    contacts=db.query(Contact).filter(Contact.org_id==m.org_id,Contact.id.in_(body.contact_ids),Contact.consent=="confirmed").all()
    if len(contacts)!=len(body.contact_ids):raise HTTPException(422,"Every selected contact must have confirmed marketing permission")
    return create_plan(db,m,"email_journey",body.title,{**body.model_dump(),"brand_revision":revision})

@router.post("/social",status_code=201)
def social(body:svc.SocialPost,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);d,revision=checked_draft(db,m,body.draft_id,body.draft_revision,"social_post",[body.text])
    c=owned(db,SocialConnection,m.org_id,body.connection_id)
    if not c.enabled:raise HTTPException(409,"Publishing connection disabled")
    maxlen={"x":280,"mastodon":500,"linkedin_page":3000,"facebook_page":3000}.get(c.provider,0)
    if not maxlen or len(body.text)>maxlen:raise HTTPException(422,"Post exceeds the supported provider text length")
    attachment_digest=None
    if body.media_id:
        if c.provider!="facebook_page":raise HTTPException(422,"Only Facebook Page image attachment is implemented")
        try:_,attachment_digest=svc.image_attachment(db,m.org_id,body.media_id)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
    return create_plan(db,m,"social_post",d.title,{**body.model_dump(),"brand_revision":revision,"media_digest":attachment_digest,
        "connection_digest":svc.digest({"secret":c.secret,"endpoint":c.endpoint})})

@router.get("/plans")
def plans(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[plan_view(r) for r in db.query(DeliveryPlan).filter_by(org_id=m.org_id).order_by(DeliveryPlan.created_at.desc()).limit(100).all()]}

@router.post("/plans/{id}/review")
def review(id:str,body:svc.Approval,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,DeliveryPlan,m.org_id,id);now=int(time.time())
    if r.fingerprint!=body.fingerprint:raise HTTPException(409,"Preview changed")
    if body.decision=="cancel":
        db.execute(update(DeliveryPlan).where(DeliveryPlan.id==id,DeliveryPlan.org_id==m.org_id,
             DeliveryPlan.status.in_(["pending_review","approved"])).values(status="cancelled"))
        db.execute(update(DeliveryJob).where(DeliveryJob.plan_id==id,DeliveryJob.org_id==m.org_id,DeliveryJob.status=="queued")
            .values(status="cancelled",finished_at=now));db.commit();db.refresh(r);return plan_view(r)
    if r.status=="approved" and r.reviewed_by==m.id:return plan_view(r)
    if r.requested_by==m.id:raise HTTPException(403,"A separate administrator must approve external delivery")
    if not svc.gate(m.org_id):raise HTTPException(409,"Delivery is disabled for this organisation")
    if r.kind=="email_journey" and not svc.smtp_ready():raise HTTPException(409,"SMTP is not configured")
    p=r.payload
    _,rev=checked_draft(db,m,p["draft_id"],p["draft_revision"],"email_sequence" if r.kind=="email_journey" else "social_post",
                        [s["subject"]+" "+s["body"] for s in p["steps"]] if r.kind=="email_journey" else [p["text"]])
    if rev!=p["brand_revision"]:raise HTTPException(409,"Brand revision changed")
    if r.kind=="social_post" and p.get("media_id"):
        try:_,digest=svc.image_attachment(db,m.org_id,p["media_id"])
        except ValueError:raise HTTPException(409,"Approved image unavailable") from None
        if digest!=p.get("media_digest"):raise HTTPException(409,"Image changed; prepare another plan")
    changed=db.execute(update(DeliveryPlan).where(DeliveryPlan.id==id,DeliveryPlan.org_id==m.org_id,
        DeliveryPlan.status=="pending_review").values(status="approved",reviewed_by=m.id,approved_at=now),
        execution_options={"synchronize_session":False})
    if changed.rowcount!=1:db.rollback();raise HTTPException(409,"Plan already reviewed")
    if r.kind=="email_journey":
        for cid in p["contact_ids"]:
            for i,step in enumerate(p["steps"]):
                db.add(DeliveryJob(org_id=m.org_id,plan_id=id,recipient_key=cid,step=i,due_at=now+step["delay_hours"]*3600))
    else:db.add(DeliveryJob(org_id=m.org_id,plan_id=id,recipient_key=p["connection_id"],step=0,due_at=now+p["delay_hours"]*3600))
    db.commit();db.refresh(r);return plan_view(r)

@router.get("/jobs")
def jobs(request:Request,limit:int=Query(100,ge=1,le=200),db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[job_view(r) for r in db.query(DeliveryJob).filter_by(org_id=m.org_id).order_by(DeliveryJob.due_at.desc()).limit(limit).all()]}


@router.get("/performance")
def performance_history(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    from app.models.research import ResearchRecord
    from app.api.research import view
    m=current_member(request,db)
    return {"items":[view(r,True) for r in db.query(ResearchRecord).filter_by(org_id=m.org_id,kind="social_performance").order_by(ResearchRecord.created_at.desc(),ResearchRecord.id).limit(limit).all()]}

@router.post("/jobs/{id}/performance",status_code=201)
def capture_performance(id:str,request:Request,db:Session=Depends(get_db)):
    from app.core.local_auth import consume_bucket
    from app.api.research import record
    m=admin(request,db);j=owned(db,DeliveryJob,m.org_id,id)
    if m.org_id=="org-demo-001":raise HTTPException(403,"Live metrics are unavailable in demo")
    p=owned(db,DeliveryPlan,m.org_id,j.plan_id)
    if p.kind!="social_post" or j.status!="accepted" or (j.receipt or {}).get("state")!="published_verified":
        raise HTTPException(409,"A verified published post is required")
    c=owned(db,SocialConnection,m.org_id,j.recipient_key)
    if not c.enabled or c.id!=p.payload.get("connection_id") or c.provider not in ("facebook_page","mastodon","x"):
        raise HTTPException(409,"An active supported publishing account is required")
    if not consume_bucket(db,"social-performance:"+m.org_id,seconds=86400,limit=40,now=int(time.time())):
        db.rollback();raise HTTPException(429,"Daily social metrics limit reached")
    post_id=str(j.receipt.get("provider_post_id") or "");db.commit()
    try:data=svc.social_metrics(c,post_id)
    except (ProviderError,ValueError,KeyError,TypeError,AttributeError):raise HTTPException(502,"Provider could not confirm post metrics") from None
    return record(db,m,"social_performance",p.title,{"job_id":j.id,"observed_at":int(time.time()),**data})
