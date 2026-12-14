"""Explicit image/video generation with durable receipts; private assets."""
import hashlib,time
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from fastapi.responses import Response
from sqlalchemy.orm import Session,defer
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from app.core.database import get_db
from app.core.local_auth import consume_bucket
from app.core.telemetry import record_transition
from app.api.lifecycle import admin,owned
from app.api.marketing_intelligence import current_member
from app.models.media import MediaJob
from app.services import media as svc
from app.services.provider_data import ProviderError

router=APIRouter(prefix="/api/media",tags=["media"])
def view(r):
    return {"id":r.id,"kind":r.kind,"prompt":r.prompt,"status":r.status,"receipt":r.receipt,
        "mime":r.mime,"size":r.size,"created_at":r.created_at}

@router.get("/capabilities")
def capabilities(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"configured_kinds":svc.capabilities() if m.org_id!="org-demo-001" else [],"backend":"ComfyUI","limit_bytes":svc.MAX_ASSET}
@router.get("/jobs")
def jobs(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    rows=db.query(MediaJob).options(defer(MediaJob.content)).filter_by(org_id=m.org_id).order_by(MediaJob.created_at.desc()).limit(100).all()
    return {"items":[view(r) for r in rows]}
@router.post("/jobs",status_code=201)
def generate(body:svc.Generate,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db)
    if m.org_id=="org-demo-001":raise HTTPException(403,"Generation unavailable in demo")
    digest=hashlib.sha256((body.kind+"\0"+body.prompt).encode()).hexdigest()
    r=db.query(MediaJob).options(defer(MediaJob.content)).filter_by(org_id=m.org_id,request_key=body.request_key).first()
    if r:
        if r.fingerprint!=digest:raise HTTPException(409,"Request key already used")
        return view(r)
    try:base,obj=svc.config(body.kind)
    except ProviderError as exc:raise HTTPException(503,str(exc)) from None
    now=int(time.time())
    if db.query(MediaJob).filter(MediaJob.org_id==m.org_id,MediaJob.status!="deleted").count()>=100:raise HTTPException(409,"Media history limit reached; delete old assets")
    if not consume_bucket(db,"media:"+m.org_id,seconds=86400,limit=10,now=now):
        db.rollback();raise HTTPException(429,"Daily generation quota reached")
    r=MediaJob(org_id=m.org_id,kind=body.kind,prompt=body.prompt,request_key=body.request_key,
        fingerprint=digest,configuration_digest=svc.digest_config(base,obj),status="submitting",created_by=m.id,created_at=now)
    db.add(r)
    try:
        db.flush();record_transition(db,m.org_id,'media',r.id,'submitting',m.id);db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Duplicate generation request") from None
    try:
        r.provider_id=svc.submit(base,obj,body.prompt,r.id)
        r.status="queued";r.receipt={"provider":"ComfyUI","prompt_id":r.provider_id}
    except Exception:
        r.status="uncertain";r.receipt={"reason":"Submission not confirmed; do not replay automatically"}
    record_transition(db,m.org_id,'media',r.id,r.status,m.id)
    db.commit();return view(r)
@router.post("/jobs/{id}/refresh")
def refresh(id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,MediaJob,m.org_id,id)
    if r.status=='submitting' and r.created_at<int(time.time())-900:
        changed=db.execute(update(MediaJob).where(MediaJob.id==id,MediaJob.org_id==m.org_id,MediaJob.status=='submitting').values(status='uncertain',receipt={'reason':'Submission interrupted; no automatic replay'}))
        if changed.rowcount==1:record_transition(db,m.org_id,'media',r.id,'uncertain',m.id)
        db.commit();db.refresh(r);return view(r)
    if r.status!="queued":return view(r)
    try:base,obj=svc.config(r.kind)
    except ProviderError as exc:raise HTTPException(503,str(exc)) from None
    if r.configuration_digest!=svc.digest_config(base,obj):raise HTTPException(409,"Model workflow changed; original result unavailable")
    try:result=svc.result(base,obj,r.provider_id,r.kind)
    except (ProviderError,ValueError,TypeError,KeyError):
        # Do not turn a temporarily unavailable model into a fabricated success.
        raise HTTPException(502,"Could not confirm the generated asset") from None
    if result is None:return view(r)
    raw,mime=result
    changed=db.execute(update(MediaJob).where(MediaJob.id==id,MediaJob.org_id==m.org_id,MediaJob.status=="queued")
        .values(status="ready",content=raw,mime=mime,size=len(raw),receipt={"provider":"ComfyUI","prompt_id":r.provider_id,"sha256":hashlib.sha256(raw).hexdigest()}),
        execution_options={"synchronize_session":False})
    if changed.rowcount==1:record_transition(db,m.org_id,'media',r.id,'ready',m.id)
    db.commit();db.refresh(r);return view(r)
@router.get("/jobs/{id}/content")
def content(id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);r=owned(db,MediaJob,m.org_id,id)
    if r.status!="ready" or not r.content:raise HTTPException(409,"Asset unavailable")
    extension={"image/png":"png","image/jpeg":"jpg","image/webp":"webp","image/gif":"gif","video/mp4":"mp4","video/webm":"webm"}[r.mime]
    return Response(r.content,media_type=r.mime,headers={"Content-Disposition":f'inline; filename="generated.{extension}"',
        "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff","Content-Security-Policy":"default-src 'none'; sandbox"})
@router.delete("/jobs/{id}")
def delete(id:str,request:Request,db:Session=Depends(get_db)):
    m=admin(request,db);r=owned(db,MediaJob,m.org_id,id)
    if r.status in ("submitting","queued"):raise HTTPException(409,"Generation is still running")
    # Keep the unique request receipt; deleting the bytes must not allow duplicate generation.
    r.content=None;r.size=None;r.status="deleted";record_transition(db,m.org_id,'media',r.id,'deleted',m.id);db.commit();return view(r)


@router.get("/jobs/{id}/thumbnail")
def thumbnail(id:str,request:Request,db:Session=Depends(get_db)):
    """Small bounded previews; never serve an untrusted image format as HTML."""
    from io import BytesIO
    from PIL import Image,ImageOps,UnidentifiedImageError
    m=current_member(request,db);r=owned(db,MediaJob,m.org_id,id)
    if r.status!="ready" or r.kind!="image" or not r.content or len(r.content)>16*1024*1024:
        raise HTTPException(404,"Image preview unavailable")
    try:
        with Image.open(BytesIO(r.content),formats=["JPEG","PNG","WEBP","GIF"]) as img:
            if img.width*img.height>20000000:raise ValueError("Image dimensions exceed preview bounds")
            img.thumbnail((480,320),Image.Resampling.LANCZOS)
            out=BytesIO();ImageOps.exif_transpose(img).convert("RGB").save(out,format="JPEG",quality=82)
    except (ValueError,OSError,UnidentifiedImageError,Image.DecompressionBombError):
        raise HTTPException(422,"Image preview could not be decoded safely") from None
    return Response(out.getvalue(),media_type="image/jpeg",headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
