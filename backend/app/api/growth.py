"""Growth workspace: brand, revisioned creative, safe export and observed GEO."""
import time,hashlib,json
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from fastapi.responses import Response
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.api.marketing_intelligence import current_member,review_permission,check_write_origin
from app.models.growth import BrandProfile,GrowthArtifact,GrowthRevision,VisibilityStudy,VisibilityProbe
from app.services import growth,visibility

router=APIRouter(prefix="/api/growth",tags=["growth-workspace"])


def admin(request,db):
    check_write_origin(request)
    member=current_member(request,db);review_permission(member)
    return member


def brand_view(row):
    return {"revision":row.revision,"brand":row.payload,"updated_at":row.updated_at} if row else {"revision":0,"brand":None}


def artifact_view(row,detail=True):
    result={"id":row.id,"title":row.title,"kind":row.kind,"status":row.status,"revision":row.revision,
            "brand_revision":row.brand_revision,"source":row.source,"updated_at":row.updated_at}
    if detail:
        result["content"]=row.payload
    return result


def owned_artifact(db,org_id,item_id):
    row=db.query(GrowthArtifact).filter_by(id=item_id,org_id=org_id).first()
    if not row:
        raise HTTPException(404,"Draft not found")
    return row


def brand_for(db,org_id):
    row=db.get(BrandProfile,org_id)
    if not row:
        raise HTTPException(409,"Save brand context before creating a draft")
    return row,growth.Brand.model_validate(row.payload)


def snapshot(db,row,member):
    db.add(GrowthRevision(artifact_id=row.id,org_id=row.org_id,revision=row.revision,payload=row.payload,
                          status=row.status,actor=member.id,created_at=row.updated_at))


@router.get("/capabilities")
def capabilities(request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    return {"template_drafts":True,"model_drafts":bool(settings.marketing_model_brand_context and settings.marketing_model_base_url and settings.marketing_model_name),
            "html_export":True,"visibility_import":True,"live_visibility_probes":bool(visibility.available_providers(member.org_id)),"visibility_providers":visibility.available_providers(member.org_id),"publication":settings.marketing_public_pages_enabled}


@router.get("/brand")
def brand(request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    return brand_view(db.get(BrandProfile,member.org_id))


@router.put("/brand")
def save_brand(body:growth.BrandUpdate,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db);now=int(time.time())
    row=db.get(BrandProfile,member.org_id)
    if not row:
        if body.expected_revision!=0:
            raise HTTPException(409,"Brand context changed; reload")
        row=BrandProfile(org_id=member.org_id,revision=1,payload=body.brand.model_dump(),
                         updated_by=member.id,updated_at=now)
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback();raise HTTPException(409,"Brand context changed; reload") from None
    else:
        changed=db.execute(update(BrandProfile).where(BrandProfile.org_id==member.org_id,
            BrandProfile.revision==body.expected_revision).values(revision=BrandProfile.revision+1,
            payload=body.brand.model_dump(),updated_by=member.id,updated_at=now),
            execution_options={"synchronize_session":False})
        if changed.rowcount!=1:
            db.rollback();raise HTTPException(409,"Brand context changed; reload")
        db.commit();db.refresh(row)
    return brand_view(row)


@router.post("/drafts",status_code=201)
def draft(body:growth.DraftRequest,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db)
    row,brand=brand_for(db,member.org_id)
    revision=row.revision
    try:
        content=growth.model_draft(brand,body) if body.use_model else growth.template_draft(brand,body)
    except growth.ModelUnavailable as exc:
        raise HTTPException(503,str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    db.refresh(row)
    if row.revision!=revision:
        raise HTTPException(409,"Brand context changed during draft creation; retry")
    now=int(time.time())
    item=GrowthArtifact(org_id=member.org_id,kind=body.kind,title=content.title,revision=1,brand_revision=revision,
        source="configured_model_draft" if body.use_model else "brand_template",payload=content.model_dump(),
        status="draft",created_by=member.id,updated_by=member.id,created_at=now,updated_at=now)
    db.add(item);db.flush();snapshot(db,item,member);db.commit()
    return artifact_view(item)


@router.get("/drafts")
def drafts(request:Request,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=100000),db:Session=Depends(get_db)):
    member=current_member(request,db)
    rows=db.query(GrowthArtifact).filter_by(org_id=member.org_id).order_by(GrowthArtifact.updated_at.desc(),GrowthArtifact.id).offset(offset).limit(limit).all()
    return {"items":[artifact_view(r,False) for r in rows]}


@router.get("/drafts/{item_id}")
def get_draft(item_id:str,request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db)
    return artifact_view(owned_artifact(db,member.org_id,item_id))


@router.put("/drafts/{item_id}")
def edit(item_id:str,body:growth.DraftEdit,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db);item=owned_artifact(db,member.org_id,item_id);profile,brand=brand_for(db,member.org_id)
    try:
        growth.validate_claims(body.content,brand)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    changed=db.execute(update(GrowthArtifact).where(GrowthArtifact.id==item.id,GrowthArtifact.org_id==member.org_id,
        GrowthArtifact.revision==body.expected_revision).values(revision=GrowthArtifact.revision+1,
        brand_revision=profile.revision,title=body.content.title,payload=body.content.model_dump(),
        status="draft",updated_by=member.id,updated_at=int(time.time())),execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Draft changed; reload before editing")
    db.refresh(item);snapshot(db,item,member);db.commit()
    return artifact_view(item)


@router.post("/drafts/{item_id}/review")
def review(item_id:str,body:growth.DraftReview,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db);item=owned_artifact(db,member.org_id,item_id);profile,brand=brand_for(db,member.org_id)
    if body.decision=="approve":
        if item.brand_revision!=profile.revision:
            raise HTTPException(409,"Brand context changed; re-save the draft before approval")
        try:
            growth.validate_claims(growth.DraftContent.model_validate(item.payload),brand)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from None
    state="approved" if body.decision=="approve" else "draft"
    changed=db.execute(update(GrowthArtifact).where(GrowthArtifact.id==item.id,GrowthArtifact.org_id==member.org_id,
        GrowthArtifact.revision==body.expected_revision).values(revision=GrowthArtifact.revision+1,status=state,
        updated_by=member.id,updated_at=int(time.time())),execution_options={"synchronize_session":False})
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,"Draft changed; reload")
    db.refresh(item);snapshot(db,item,member);db.commit()
    return artifact_view(item)


@router.get("/drafts/{item_id}/revisions")
def history(item_id:str,request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db);owned_artifact(db,member.org_id,item_id)
    rows=db.query(GrowthRevision).filter_by(artifact_id=item_id,org_id=member.org_id).order_by(GrowthRevision.revision.desc()).limit(100).all()
    return {"items":[{"revision":r.revision,"status":r.status,"content":r.payload,"actor":r.actor,"created_at":r.created_at} for r in rows]}


@router.get("/drafts/{item_id}/landing")
def landing(item_id:str,request:Request,db:Session=Depends(get_db)):
    member=current_member(request,db);item=owned_artifact(db,member.org_id,item_id)
    if item.kind!="landing_page":
        raise HTTPException(422,"This draft is not a landing page")
    content=growth.DraftContent.model_validate(item.payload)
    return Response(growth.render_landing(content),media_type="text/html",
        headers={"Content-Disposition":'attachment; filename="landing-page.html"',
                 "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; sandbox; base-uri 'none'; form-action 'none'",
                 "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})


@router.post("/tracking-link")
def link(body:growth.LinkRequest,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);current_member(request,db)
    try:
        return {"url":growth.tracking_url(body),"publication":"not_performed"}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


def study_view(row,source="user_supplied_observations"):
    return {"id":row.id,"title":row.title,"fingerprint":row.fingerprint,"created_at":row.created_at,
            "observation_count":len(row.payload["observations"]),"source":source}


@router.post("/visibility/studies",status_code=201)
def import_study(body:visibility.Study,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db);digest=visibility.fingerprint(body)
    existing=db.query(VisibilityStudy).filter_by(org_id=member.org_id,fingerprint=digest).first()
    if existing:
        return study_view(existing)
    item=VisibilityStudy(org_id=member.org_id,title=body.title,fingerprint=digest,payload=visibility.canonical(body),
                         created_by=member.id,created_at=int(time.time()))
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        item=db.query(VisibilityStudy).filter_by(org_id=member.org_id,fingerprint=digest).first()
        if not item:
            raise
    return study_view(item)


@router.get("/visibility/studies")
def studies(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    member=current_member(request,db)
    rows=db.query(VisibilityStudy).filter_by(org_id=member.org_id).order_by(VisibilityStudy.created_at.desc()).limit(limit).all()
    ids=[row.id for row in rows]
    probes={p.study_id for p in db.query(VisibilityProbe).filter(VisibilityProbe.org_id==member.org_id,
             VisibilityProbe.study_id.in_(ids)).all()} if ids else set()
    return {"items":[study_view(row,"server_model_observation" if row.id in probes else "user_supplied_observations") for row in rows]}


@router.get("/visibility/studies/{study_id}")
def visibility_report(study_id:str,request:Request,include_evidence:bool=False,db:Session=Depends(get_db)):
    member=current_member(request,db)
    item=db.query(VisibilityStudy).filter_by(org_id=member.org_id,id=study_id).first()
    if not item:
        raise HTTPException(404,"Study not found")
    study=visibility.Study.model_validate(item.payload)
    probe=db.query(VisibilityProbe).filter_by(org_id=member.org_id,study_id=item.id).first()
    source="server_model_observation" if probe else "user_supplied_observations"
    report=visibility.analyze(study)
    report["source"]=source
    if probe:
        report["limitations"][0]="Atom captured the response directly from the indicated model/search API; it is not a consumer product observation."
        report["probe_status"]=probe.status
    return {"study":study_view(item,source),"report":report,
            **({"evidence":item.payload} if include_evidence else {})}


@router.post("/visibility/probes",status_code=201)
def model_probe(body:visibility.ProbeRequest,request:Request,db:Session=Depends(get_db)):
    member=admin(request,db)
    if body.provider not in visibility.available_providers(member.org_id):
        raise HTTPException(503,"Model visibility checks are not enabled by the instance administrator")
    try:
        body.study(visibility.model_for(body.provider),"failed")
    except ValueError:
        raise HTTPException(422,"Invalid tracked entities or model configuration") from None
    digest=hashlib.sha256(json.dumps(body.model_dump(mode="json",exclude={"request_key"}),sort_keys=True).encode()).hexdigest()
    old=db.query(VisibilityProbe).filter_by(org_id=member.org_id,request_key=body.request_key).first()
    if old:
        if old.input_fingerprint!=digest:
            raise HTTPException(409,"Request key belongs to a different check")
        return {"id":old.id,"status":old.status,"study_id":old.study_id}
    from app.core.local_auth import consume_bucket
    now=int(time.time())
    if not consume_bucket(db,"visibility:"+member.org_id,seconds=86400,limit=30,now=now) or (body.provider!="model_api" and not consume_bucket(db,"visibility-search:"+member.org_id,seconds=86400,limit=max(1,min(30,settings.marketing_search_daily_limit)),now=now)):
        db.rollback()
        raise HTTPException(429,"Daily model visibility check limit reached")
    probe=VisibilityProbe(org_id=member.org_id,request_key=body.request_key,input_fingerprint=digest,
        status="running",created_by=member.id,created_at=now)
    db.add(probe)
    try:
        from app.core.telemetry import record_transition
        db.flush();record_transition(db,member.org_id,'visibility',probe.id,'running',member.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        old=db.query(VisibilityProbe).filter_by(org_id=member.org_id,request_key=body.request_key).first()
        if not old or old.input_fingerprint!=digest:
            raise HTTPException(409,"Request key conflict") from None
        return {"id":old.id,"status":old.status,"study_id":old.study_id}
    study=visibility.collect_model_answer(body,member.org_id) if body.provider=='crowther_search' else visibility.collect_model_answer(body)
    item=VisibilityStudy(org_id=member.org_id,title=study.title,
        fingerprint=hashlib.sha256(("probe:"+probe.id+":"+visibility.fingerprint(study)).encode()).hexdigest(),
        payload=visibility.canonical(study),created_by=member.id,created_at=int(time.time()))
    db.add(item);db.flush()
    probe.study_id=item.id
    probe.status="completed" if study.observations[0].status=="answered" else "failed"
    record_transition(db,member.org_id,"visibility",probe.id,probe.status,member.id)
    db.commit()
    return {"id":probe.id,"status":probe.status,"study_id":item.id}
