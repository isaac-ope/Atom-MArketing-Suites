"""Tenant CRM and approved landing-page hosting. Public writes are bounded and token-scoped."""
import html,secrets,time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from fastapi.responses import HTMLResponse
from sqlalchemy import update,func,or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.local_auth import consume_bucket
from app.api.marketing_intelligence import current_member,review_permission,check_write_origin
from app.api.growth import owned_artifact,brand_for
from app.models.lifecycle import Contact,ConsentEvent,LandingRelease,Exposure,Touch,Conversion
from app.services import lifecycle as svc
from app.services.growth import DraftContent,validate_claims

router=APIRouter(prefix="/api/lifecycle",tags=["lifecycle"])
public_router=APIRouter(tags=["public-pages"])
HEADERS={"Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
         "Referrer-Policy":"no-referrer","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}

def admin(request,db):
    check_write_origin(request);m=current_member(request,db);review_permission(m);return m

def owned(db,cls,org,id):
    item=db.query(cls).filter_by(org_id=org,id=id).first()
    if not item:raise HTTPException(404,"Record not found")
    return item

def contact_view(row):
    return {"id":row.id,"email":row.email_key,"name":row.name,"stage":row.stage,"consent":row.consent,
            "revision":row.revision,"tags":row.tags,"created_at":row.created_at}

def consent_event(db,contact,decision,evidence,actor,now):
    db.add(ConsentEvent(org_id=contact.org_id,contact_id=contact.id,status=decision,
                        evidence=evidence,actor=actor,created_at=now))

@router.get("/contacts")
def contacts(request:Request,limit:int=Query(100,ge=1,le=200),offset:int=Query(0,ge=0),
             search:str=Query("",max_length=160),stage:svc.Stage|None=None,
             permission:str|None=Query(None,pattern="^(none|pending|confirmed|withdrawn)$"),db:Session=Depends(get_db)):
    m=current_member(request,db)
    base=db.query(Contact).filter_by(org_id=m.org_id)
    counts={name:int(count) for name,count in base.with_entities(Contact.stage,func.count()).group_by(Contact.stage).all()}
    permissions={name:int(count) for name,count in base.with_entities(Contact.consent,func.count()).group_by(Contact.consent).all()}
    q=base
    term=search.strip()
    if term:q=q.filter(or_(Contact.name.icontains(term,autoescape=True),Contact.email_key.icontains(term,autoescape=True)))
    if stage:q=q.filter(Contact.stage==stage)
    if permission:q=q.filter(Contact.consent==permission)
    total=q.count()
    return {"items":[contact_view(r) for r in q.order_by(Contact.created_at.desc(),Contact.id.desc()).offset(offset).limit(limit).all()],
            "total":total,"offset":offset,"limit":limit,"counts":counts,"permissions":permissions,"workspace_total":sum(counts.values())}

@router.get("/contacts/{contact_id}")
def get_contact(contact_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return contact_view(owned(db,Contact,m.org_id,contact_id))

@router.post("/contacts",status_code=201)
def create_contact(body:svc.ContactInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);now=int(time.time())
    row=Contact(org_id=m.org_id,email_key=body.email,name=body.name,tags=body.tags,created_at=now,updated_at=now)
    db.add(row)
    try:db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,"Contact already exists") from None
    return contact_view(row)

@router.put("/contacts/{contact_id}")
def edit_contact(contact_id:str,body:svc.ContactEdit,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,Contact,m.org_id,contact_id)
    changed=db.execute(update(Contact).where(Contact.id==r.id,Contact.org_id==m.org_id,Contact.revision==body.expected_revision)
        .values(name=body.name,stage=body.stage,tags=body.tags,revision=Contact.revision+1,updated_at=int(time.time())),
        execution_options={"synchronize_session":False})
    if changed.rowcount!=1:db.rollback();raise HTTPException(409,"Contact changed; reload")
    db.commit();db.refresh(r);return contact_view(r)

@router.post("/contacts/{contact_id}/consent")
def consent(contact_id:str,body:svc.ConsentInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,Contact,m.org_id,contact_id);now=int(time.time())
    changed=db.execute(update(Contact).where(Contact.id==r.id,Contact.org_id==m.org_id,Contact.revision==body.expected_revision)
        .values(consent=body.decision,revision=Contact.revision+1,updated_at=now),execution_options={"synchronize_session":False})
    if changed.rowcount!=1:db.rollback();raise HTTPException(409,"Contact changed; reload")
    consent_event(db,r,body.decision,body.evidence,m.id,now);db.commit();db.refresh(r);return contact_view(r)

@router.get("/contacts/{contact_id}/consent")
def consent_history(contact_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);owned(db,Contact,m.org_id,contact_id)
    return {"items":[{"status":r.status,"evidence":r.evidence,"actor":r.actor,"created_at":r.created_at}
        for r in db.query(ConsentEvent).filter_by(org_id=m.org_id,contact_id=contact_id).order_by(ConsentEvent.created_at.desc()).limit(100).all()]}

def release_view(row):
    return {"id":row.id,"title":row.title,"path":"/p/"+row.slug,"revision":row.revision,
            "active":row.active,"variants":len(row.variants),"created_at":row.created_at}

@router.get("/pages")
def pages(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"enabled":settings.marketing_public_pages_enabled,"items":[release_view(r) for r in db.query(LandingRelease).filter_by(org_id=m.org_id).order_by(LandingRelease.created_at.desc()).limit(100).all()]}

@router.post("/pages",status_code=201)
def publish(body:svc.PublishInput,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if not settings.marketing_public_pages_enabled:raise HTTPException(409,"Public pages are disabled by the instance administrator")
    profile,brand=brand_for(db,m.org_id)
    variants=[]
    for id,revision in [(body.draft_id,body.expected_revision)]+([(body.variant_draft_id,body.variant_revision)] if body.variant_draft_id else []):
        d=owned_artifact(db,m.org_id,id)
        if d.kind!="landing_page" or d.status!="approved" or d.revision!=revision or d.brand_revision!=profile.revision:
            raise HTTPException(409,"Only current approved landing revisions may be published")
        content=DraftContent.model_validate(d.payload)
        try:validate_claims(content,brand)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        variants.append({"draft_id":d.id,"revision":d.revision,"content":content.model_dump()})
    if db.query(LandingRelease).filter_by(org_id=m.org_id,active=True).count()>=50:
        raise HTTPException(409,"Active page limit reached")
    row=LandingRelease(org_id=m.org_id,slug=secrets.token_urlsafe(18),title=variants[0]["content"]["title"],
        variants=variants,privacy_url=body.privacy_url,created_by=m.id,created_at=int(time.time()))
    db.add(row);db.commit();return release_view(row)

@router.post("/pages/{page_id}/state")
def page_state(page_id:str,body:svc.ReleaseState,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,LandingRelease,m.org_id,page_id)
    if body.active and not settings.marketing_public_pages_enabled:raise HTTPException(409,"Public pages are disabled")
    if body.active and not r.active:raise HTTPException(409,"Publish a fresh approved revision instead of reactivating an archived release")
    change=db.execute(update(LandingRelease).where(LandingRelease.id==r.id,LandingRelease.org_id==m.org_id,LandingRelease.revision==body.expected_revision)
        .values(active=body.active,revision=LandingRelease.revision+1),execution_options={"synchronize_session":False})
    if change.rowcount!=1:db.rollback();raise HTTPException(409,"Release changed")
    db.commit();db.refresh(r);return release_view(r)

@router.get("/pages/{page_id}/report")
def page_report(page_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);r=owned(db,LandingRelease,m.org_id,page_id)
    rows=db.query(Exposure.variant,func.count(Exposure.id),func.count(Exposure.converted_at)).filter_by(org_id=m.org_id,release_id=r.id).group_by(Exposure.variant).all()
    data={v:(n,c) for v,n,c in rows}
    return {"page":release_view(r),"variants":[{"variant":i,"renders":data.get(i,(0,0))[0],"submissions":data.get(i,(0,0))[1],
        "submission_rate":data[i][1]/data[i][0] if i in data and data[i][0] else None} for i in range(len(r.variants))],
        "limitations":["Random allocation per page render; not unique people or sessions. Bots, repeat views and submissions can bias rates. No confirmatory inference."]}

def public_page(db,slug):
    if not settings.marketing_public_pages_enabled:raise HTTPException(404,"Page unavailable")
    r=db.query(LandingRelease).filter_by(slug=slug,active=True).first()
    if not r:raise HTTPException(404,"Page unavailable")
    return r

def limit(db,label,limit_count,now):
    # Rate limits use a database-backed counter. No IP or visitor fingerprint is stored.
    if not consume_bucket(db,label,seconds=3600,limit=limit_count,now=now):
        db.rollback();raise HTTPException(429,"Temporarily unavailable")

@public_router.get("/p/{slug}",response_class=HTMLResponse)
def render(slug:str,request:Request,db:Session=Depends(get_db)):
    r=public_page(db,slug);now=int(time.time())
    limit(db,"public-render-instance",100000,now);limit(db,"page-render:"+r.id,10000,now)
    tags={k:request.query_params.get("utm_"+k,"")[:160] for k in ("source","medium","campaign")}
    variant=secrets.randbelow(len(r.variants))
    e=Exposure(org_id=r.org_id,release_id=r.id,variant=variant,tags=tags,created_at=now)
    db.add(e);db.commit()
    return HTMLResponse(svc.page_html(r.variants[variant]["content"],r.slug,svc.form_token(e.id),r.privacy_url),headers=HEADERS)

@public_router.post("/p/{slug}/lead",response_class=HTMLResponse)
async def lead(slug:str,request:Request,db:Session=Depends(get_db)):
    r=public_page(db,slug);now=int(time.time())
    if request.headers.get("content-type","").split(";")[0]!="application/x-www-form-urlencoded":
        raise HTTPException(415,"Form required")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8192:raise HTTPException(413,"Form too large")
        raw.extend(chunk)
    from urllib.parse import parse_qs
    try:
        fields=parse_qs(raw.decode("utf-8"),max_num_fields=10,keep_blank_values=True)
        if any(len(v)!=1 for v in fields.values()):raise ValueError()
        token=fields["token"][0];email=svc.ContactInput(email=fields["email"][0],name=fields.get("name",[""])[0])
    except (ValueError,KeyError,UnicodeError):raise HTTPException(422,"Invalid form") from None
    e=db.query(Exposure).filter_by(id=svc.read_form_token(token),release_id=r.id,org_id=r.org_id).first()
    if not e:raise HTTPException(422,"Expired or invalid form; reload the page")
    # Claim the exposure once; duplicates never create additional lead records.
    changed=db.execute(update(Exposure).where(Exposure.id==e.id,Exposure.converted_at.is_(None)).values(converted_at=now),
        execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();return HTMLResponse("<p>Request received.</p>",headers=HEADERS)
    limit(db,"public-lead-instance",5000,now);limit(db,"page-lead:"+r.id,200,now)
    contact=db.query(Contact).filter_by(org_id=r.org_id,email_key=email.email).first()
    opted=fields.get("marketing",[""])[0]=="yes"
    if not contact:
        contact=Contact(org_id=r.org_id,email_key=email.email,name=email.name,stage="lead",
            consent="pending" if opted else "none",created_at=now,updated_at=now)
        db.add(contact)
        try:db.flush()
        except IntegrityError:
            db.rollback();raise HTTPException(409,"Please reload and submit again") from None
        if opted:consent_event(db,contact,"pending","Optional form checkbox; separate permission confirmation required","public_form",now)
    # Existing withdrawn contacts are never resubscribed by a public form.
    tags=e.tags
    db.add(Touch(org_id=r.org_id,contact_id=contact.id,event_key="landing:"+e.id,source=tags.get("source") or "direct",
        medium=tags.get("medium") or "landing",campaign=tags.get("campaign") or r.id,occurred_at=now,provenance="public_form"))
    db.commit()
    return HTMLResponse("<!doctype html><html lang='en'><title>Request received</title><p>Thank you. Your request has been received.</p></html>",headers=HEADERS)

@public_router.get("/unsubscribe/{token}",response_class=HTMLResponse)
def unsubscribe_form(token:str):
    if not svc.read_unsubscribe_token(token):raise HTTPException(404,"Link unavailable")
    return HTMLResponse('<!doctype html><html lang="en"><title>Unsubscribe</title><form method="post"><p>Stop receiving marketing emails?</p><button>Unsubscribe</button></form></html>',headers=HEADERS)

@public_router.post("/unsubscribe/{token}",response_class=HTMLResponse)
def unsubscribe(token:str,db:Session=Depends(get_db)):
    keys=svc.read_unsubscribe_token(token)
    if not keys:raise HTTPException(404,"Link unavailable")
    now=int(time.time());r=db.query(Contact).filter_by(org_id=keys[0],id=keys[1]).first()
    if r and r.consent!="withdrawn":
        db.execute(update(Contact).where(Contact.id==r.id,Contact.org_id==r.org_id,Contact.consent!="withdrawn")
            .values(consent="withdrawn",revision=Contact.revision+1,updated_at=now))
        consent_event(db,r,"withdrawn","Recipient unsubscribe link","recipient",now);db.commit()
    return HTMLResponse("<p>You have been unsubscribed.</p>",headers=HEADERS)

def record(db,cls,m,body,extra):
    owned(db,Contact,m.org_id,body.contact_id)
    if body.occurred_at>int(time.time()):raise HTTPException(422,"Event cannot be in the future")
    values=body.model_dump()
    old=db.query(cls).filter_by(org_id=m.org_id,event_key=body.event_key).first()
    if old:
        if any(getattr(old,k)!=v for k,v in values.items()):raise HTTPException(409,"Event key already used")
        return {"id":old.id}
    r=cls(org_id=m.org_id,**values,**extra);db.add(r)
    try:db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Event key conflict") from None
    return {"id":r.id}

@router.post("/touches",status_code=201)
def touch(body:svc.TouchInput,request:Request,db:Session=Depends(get_db)):
    return record(db,Touch,admin(request,db),body,{"provenance":"operator_import"})

@router.post("/conversions",status_code=201)
def conversion(body:svc.ConversionInput,request:Request,db:Session=Depends(get_db)):
    return record(db,Conversion,admin(request,db),body,{})

@router.get("/attribution")
def attribution(request:Request,days:int=Query(30,ge=1,le=365),lookback:int=Query(30,ge=1,le=90),db:Session=Depends(get_db)):
    m=current_member(request,db);now=int(time.time());start=now-days*86400
    conversions=db.query(Conversion).filter(Conversion.org_id==m.org_id,Conversion.occurred_at>=start,Conversion.occurred_at<=now).limit(10001).all()
    touches=db.query(Touch).filter(Touch.org_id==m.org_id,Touch.occurred_at>=start-lookback*86400,Touch.occurred_at<=now).limit(50001).all()
    if len(conversions)>10000 or len(touches)>50000:raise HTTPException(422,"Use a shorter attribution period")
    return svc.attribution(conversions,touches,lookback)
