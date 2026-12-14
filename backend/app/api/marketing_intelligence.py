"""Tenant-scoped campaign audits and review workflow. All operations are local."""
from typing import Literal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.core.auth import read_session_cookie
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User, Organization
from app.models.campaign import Campaign
from app.models.marketing_intelligence import MarketingAudit, MarketingRecommendation
from app.services.marketing_intelligence import evaluate

router = APIRouter(prefix="/api/intelligence", tags=["marketing-intelligence"])


class AuditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    target_roas: float | None = Field(default=None, gt=0, le=1000)
    target_cpa: float | None = Field(default=None, gt=0, le=1e9)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    min_conversions: int = Field(default=20, ge=1, le=10000)
    platform: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def validate_currency(self):
        if self.target_cpa is not None and self.currency is None:
            raise ValueError("Currency is required for a CPA target")
        return self


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "dismissed"]


def current_member(request: Request, db: Session):
    cookie = request.cookies.get("session", "")
    claims = read_session_cookie(cookie) if cookie else None
    if not isinstance(claims, dict) or not claims.get("user_id") or not claims.get("org_id"):
        raise HTTPException(401, "Valid organisation session required")
    org_id = claims["org_id"]
    if settings.auth_mode == "local":
        from app.core.local_auth import valid_session
        if not valid_session(db, claims):
            raise HTTPException(401, "Local session expired or revoked")
    elif claims.get("local_sid"):
        raise HTTPException(401, "Local authentication is not enabled")
    if (not settings.debug or settings.auth_mode == "local") and org_id == "org-demo-001":
        raise HTTPException(403, "Demo workspace is disabled")
    user = db.query(User).filter(User.id == claims["user_id"], User.org_id == org_id).first()
    if not user or not db.get(Organization, org_id):
        raise HTTPException(403, "Organisation membership required")
    request.state.telemetry_member = (user.org_id, user.id)
    return user


def review_permission(user):
    if not isinstance(user.roles, list) or "app_admin" not in user.roles:
        raise HTTPException(403, "App administrator permission required")


def check_write_origin(request: Request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "JSON required")
    origin = request.headers.get("origin")
    allowed = {settings.frontend_url.rstrip("/")}
    if settings.debug:
        allowed.update({"http://localhost:3000", "http://127.0.0.1:3000"})
    if origin and origin not in allowed:
        raise HTTPException(403, "Untrusted origin")


def source_for(org_id):
    return "demo" if org_id == "org-demo-001" else "workspace_unverified"


def build_report(db, org_id, params):
    q = db.query(Campaign).filter(Campaign.org_id == org_id)
    if params.platform:
        q = q.filter(Campaign.platform == params.platform)
    campaigns = q.order_by(Campaign.id).limit(501).all()
    if len(campaigns) > 500:
        raise HTTPException(422, "Scope the audit to a platform with at most 500 campaigns")
    return evaluate(campaigns, target_roas=params.target_roas, target_cpa=params.target_cpa,
                    currency=params.currency, min_conversions=params.min_conversions,
                    source=source_for(org_id))


def serialize(rec):
    return {"id": rec.id, "audit_id": rec.audit_id, "campaign_id": rec.campaign_id,
            "kind": rec.kind, "reason": rec.reason, "evidence": rec.evidence,
            "status": rec.status, "created_at": rec.created_at.isoformat(),
            "decided_at": rec.decided_at.isoformat() if rec.decided_at else None,
            "decided_by": rec.decided_by, "execution": "not_supported"}


@router.post("/audits", status_code=201)
def create_audit(params: AuditRequest, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    user = current_member(request, db)
    review_permission(user)
    report = build_report(db, user.org_id, params)
    audit = MarketingAudit(org_id=user.org_id, created_by=user.id,
                           parameters=params.model_dump(), report=report)
    db.add(audit)
    db.flush()
    recommendations = []
    for finding in report["findings"]:
        rec = MarketingRecommendation(audit_id=audit.id, org_id=user.org_id,
                                      campaign_id=finding["campaign_id"], kind=finding["kind"],
                                      reason=finding["reason"], evidence=finding["evidence"])
        db.add(rec)
        recommendations.append(rec)
    db.commit()
    return {"audit_id": audit.id, "report": report,
            "recommendations": [serialize(rec) for rec in recommendations]}


@router.get("/audits/{audit_id}")
def get_audit(audit_id: str, request: Request, db: Session = Depends(get_db)):
    user = current_member(request, db)
    audit = db.query(MarketingAudit).filter(MarketingAudit.id == audit_id,
                                           MarketingAudit.org_id == user.org_id).first()
    if not audit:
        raise HTTPException(404, "Audit not found")
    return {"audit_id": audit.id, "parameters": audit.parameters, "report": audit.report}


@router.get("/recommendations")
def list_recommendations(request: Request, status: Literal["pending", "approved", "dismissed"] | None = None,
                         limit: int = Query(default=50, ge=1, le=100),
                         offset: int = Query(default=0, ge=0, le=100000), db: Session = Depends(get_db)):
    user = current_member(request, db)
    q = db.query(MarketingRecommendation).filter(MarketingRecommendation.org_id == user.org_id)
    if status:
        q = q.filter(MarketingRecommendation.status == status)
    rows = q.order_by(MarketingRecommendation.created_at.desc(), MarketingRecommendation.id).offset(offset).limit(limit).all()
    return {"items": [serialize(rec) for rec in rows]}


@router.post("/recommendations/{recommendation_id}/decision")
def decide(recommendation_id: str, body: DecisionRequest, request: Request,
           db: Session = Depends(get_db)):
    check_write_origin(request)
    user = current_member(request, db)
    review_permission(user)
    rec = db.query(MarketingRecommendation).filter(MarketingRecommendation.id == recommendation_id,
                                                    MarketingRecommendation.org_id == user.org_id).first()
    if not rec:
        raise HTTPException(404, "Recommendation not found")
    if rec.status == body.decision:
        return serialize(rec)
    if rec.status != "pending":
        raise HTTPException(409, "Recommendation already decided")
    changed = db.execute(update(MarketingRecommendation).where(
        MarketingRecommendation.id == recommendation_id,
        MarketingRecommendation.org_id == user.org_id,
        MarketingRecommendation.status == "pending").values(
            status=body.decision, decided_by=user.id, decided_at=datetime.now(timezone.utc)),
        execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Recommendation already decided")
    db.commit()
    db.refresh(rec)
    return serialize(rec)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=8000)
    dataset_id: str | None = Field(default=None, max_length=100)
    use_model: bool = False
