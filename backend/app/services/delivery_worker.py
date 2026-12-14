"""Persistent dispatch with consent re-check, bounded quotas and no blind replay."""
import logging,time
from sqlalchemy import update
from app.core.config import settings,validate_runtime
from app.core.telemetry import configure,worker_span,record_transition,heartbeat
from app.core.database import SessionLocal,init_db
from app.core.local_auth import consume_bucket
from app.models.delivery import DeliveryPlan,DeliveryJob,SocialConnection
from app.models.lifecycle import Contact
from app.models.user import User,Organization
from app.models.growth import BrandProfile,GrowthArtifact
from app.services import delivery as svc
LOG=logging.getLogger("atom.delivery")

def claim(db,now):
    # Leave out-of-order journey steps queued until earlier ones have resolved.
    rows=db.query(DeliveryJob).filter(DeliveryJob.status=="queued",DeliveryJob.due_at<=now).order_by(DeliveryJob.due_at,DeliveryJob.step).limit(100).all()
    for r in rows:
        p=db.get(DeliveryPlan,r.plan_id)
        if r.step and p and p.kind=="email_journey":
            prev=db.query(DeliveryJob).filter_by(plan_id=r.plan_id,recipient_key=r.recipient_key,step=r.step-1).first()
            if prev and prev.status in ("queued","dispatching"):continue
            if not prev or prev.status!="accepted":
                db.execute(update(DeliveryJob).where(DeliveryJob.id==r.id,DeliveryJob.status=="queued").values(status="cancelled",finished_at=now));db.commit();continue
        changed=db.execute(update(DeliveryJob).where(DeliveryJob.id==r.id,DeliveryJob.status=="queued")
                           .values(status="dispatching",started_at=now),execution_options={"synchronize_session":False})
        if changed.rowcount==1:
            record_transition(db,r.org_id,'delivery',r.id,'claimed')
            db.commit();return r.id
        db.rollback()
    return None

def finish(db,id,status,receipt):
    changed=db.execute(update(DeliveryJob).where(DeliveryJob.id==id,DeliveryJob.status=="dispatching")
        .values(status=status,receipt=receipt,finished_at=int(time.time())),execution_options={"synchronize_session":False})
    if changed.rowcount==1:
        row=db.get(DeliveryJob,id)
        record_transition(db,row.org_id,'delivery',id,status)
    db.commit()

def execute(db,id):
    r=db.get(DeliveryJob,id)
    if not r or r.status!="dispatching":return
    p=db.query(DeliveryPlan).filter_by(id=r.plan_id,org_id=r.org_id,status="approved").first()
    def cancel(reason):finish(db,id,"cancelled",{"reason":reason})
    if not p or not svc.gate(r.org_id) or not db.get(Organization,r.org_id):
        return cancel("Plan or external delivery disabled")
    for uid in (p.requested_by,p.reviewed_by):
        u=db.query(User).filter_by(id=uid,org_id=r.org_id).first()
        if not u or "app_admin" not in (u.roles or []):return cancel("Approver permissions changed")
    payload=p.payload;brand=db.get(BrandProfile,r.org_id)
    draft=db.query(GrowthArtifact).filter_by(id=payload["draft_id"],org_id=r.org_id).first()
    if not brand or brand.revision!=payload["brand_revision"] or not draft or draft.status!="approved" or draft.revision!=payload["draft_revision"]:
        return cancel("Approved content or brand changed")
    if p.kind=="email_journey":
        contact=db.query(Contact).filter_by(id=r.recipient_key,org_id=r.org_id,consent="confirmed").first()
        if not contact or not svc.smtp_ready():return cancel("Permission withdrawn or SMTP unavailable")
    else:
        connection=db.query(SocialConnection).filter_by(id=r.recipient_key,org_id=r.org_id,enabled=True).first()
        if not connection or svc.digest({"secret":connection.secret,"endpoint":connection.endpoint})!=payload["connection_digest"]:
            return cancel("Publishing connection changed")
    if not consume_bucket(db,"delivery:"+r.org_id,seconds=86400,limit=250,now=int(time.time())):
        db.rollback();return cancel("Daily delivery quota reached")
    db.commit()
    # Refresh immediately before dispatch; a request already sent cannot be recalled.
    db.refresh(p)
    if p.status!="approved" or not svc.gate(r.org_id):return cancel("Plan cancelled")
    if p.kind=="email_journey":
        db.refresh(contact)
        if contact.consent!="confirmed":return cancel("Permission withdrawn")
    else:
        db.refresh(connection)
        if not connection.enabled or svc.digest({"secret":connection.secret,"endpoint":connection.endpoint})!=payload["connection_digest"]:
            return cancel("Publishing connection changed")
    attachment=None
    if p.kind=="social_post" and payload.get("media_id"):
        try:asset,digest=svc.image_attachment(db,r.org_id,payload["media_id"])
        except ValueError:return cancel("Approved image unavailable")
        if connection.provider!="facebook_page" or digest!=payload.get("media_digest"):return cancel("Approved image changed")
        attachment=(asset.content,asset.mime,payload.get("media_alt",""))
    try:
        if p.kind=="email_journey":receipt=svc.send_email(contact,payload["steps"][r.step],r.id)
        elif attachment:receipt=svc.publish_social(connection,payload["text"],r.id,attachment)
        else:receipt=svc.publish_social(connection,payload["text"],r.id)
    except Exception:
        # Provider may have accepted it. Stop the sequence; never automatically retry.
        return finish(db,id,"uncertain",{"reason":"External acceptance unverified; reconcile manually"})
    finish(db,id,"accepted",receipt)

def tick():
    with SessionLocal() as db:
        now=int(time.time())
        db.execute(update(DeliveryJob).where(DeliveryJob.status=="dispatching",DeliveryJob.started_at<now-900)
            .values(status="uncertain",receipt={"reason":"Interrupted dispatch; do not retry"},finished_at=now))
        db.commit();id=claim(db,now)
    if not id:return False
    with SessionLocal() as db:
        try:
            with worker_span('delivery',id):execute(db,id)
        except Exception:
            db.rollback();finish(db,id,"uncertain",{"reason":"Dispatch interrupted; reconcile manually"})
    return True

def main():
    if not settings.marketing_delivery_enabled:raise RuntimeError("MARKETING_DELIVERY_ENABLED is false")
    configure('atom-marketing-delivery')
    validate_runtime();init_db()
    while True:
        try:
            heartbeat('delivery')
            if not tick():time.sleep(10)
        except Exception:
            LOG.error("Delivery worker unavailable");time.sleep(30)
if __name__=="__main__":main()
