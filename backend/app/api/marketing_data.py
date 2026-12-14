"""Read-only provider connections and immutable evidence API."""
from datetime import date, datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.marketing_intelligence import current_member, review_permission, check_write_origin
from app.core.database import get_db
from app.models.marketing_data import DataConnection, MarketingDataset
from app.services.evidence import DatasetInput, AuditTargets, canonical_payload, fingerprint, diagnostics
from app.services import provider_data

router = APIRouter(prefix="/api/data", tags=["marketing-data"])


class ConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: Literal["google_ads", "meta_ads"]
    account_id: str = Field(pattern=r"^[0-9]{1,30}$")
    access_token: SecretStr | None = None
    refresh_token: SecretStr | None = None
    manager_account: str | None = Field(default=None, pattern=r"^[0-9]{1,30}$")
    conversion_action: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,100}$")
    attribution: str = Field(min_length=3, max_length=300)

    @model_validator(mode="after")
    def validate_credentials(self):
        for token in (self.access_token, self.refresh_token):
            if token and not 1 <= len(token.get_secret_value()) <= 8192:
                raise ValueError("Invalid credential length")
        if self.provider == "meta_ads" and (not self.access_token or not self.conversion_action or self.refresh_token):
            raise ValueError("Meta requires an access token and explicit conversion action")
        if self.provider == "google_ads" and not (self.access_token or self.refresh_token):
            raise ValueError("Google requires an OAuth access or refresh token")
        return self


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def valid(self):
        if self.end_date >= date.today() or self.start_date > self.end_date or (self.end_date-self.start_date).days > 30:
            raise ValueError("Native sync requires a completed period of at most 31 days")
        return self


def connection_view(row):
    return {"id": row.id, "provider": row.provider, "account_id": row.account_id,
            "account_name": row.account_name, "currency": row.currency, "attribution": row.attribution,
            "enabled": row.enabled, "verified_at": row.verified_at.isoformat()}


def dataset_view(row):
    return {"id": row.id, "provider": row.provider, "account_id": row.account_id,
            "currency": row.currency, "attribution": row.attribution, "source": row.source,
            "start_date": row.start_date, "end_date": row.end_date, "fingerprint": row.fingerprint,
            "row_count": len(row.payload["rows"]), "created_at": row.created_at.isoformat()}


def owned_dataset(db, org_id, dataset_id):
    row = db.query(MarketingDataset).filter_by(id=dataset_id, org_id=org_id).first()
    if not row:
        raise HTTPException(404, "Dataset not found")
    return row


def store(db, member, data, source, connection_id=None):
    digest = fingerprint(data, source)
    old = db.query(MarketingDataset).filter_by(org_id=member.org_id, fingerprint=digest).first()
    if old:
        return old
    row = MarketingDataset(org_id=member.org_id, provider=data.provider, account_id=data.account_id,
                           currency=data.currency, attribution=data.attribution,
                           start_date=data.start_date.isoformat(), end_date=data.end_date.isoformat(),
                           source=source, fingerprint=digest, payload=canonical_payload(data),
                           created_by=member.id, connection_id=connection_id)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.query(MarketingDataset).filter_by(org_id=member.org_id, fingerprint=digest).first()
        if not row:
            raise
    return row


@router.get("/capabilities")
def capabilities(request: Request, db: Session = Depends(get_db)):
    current_member(request, db)
    from app.services.evidence import PLATFORMS
    from app.core.config import settings
    return {"native_read_only": sorted(provider_data.NATIVE), "structured_import": list(PLATFORMS),
            "implemented_write_adapters": ["google_ads.pause_campaign", "meta_ads.pause_campaign", "google_ads.resume_campaign", "meta_ads.resume_campaign", "google_ads.set_daily_budget", "meta_ads.set_daily_budget"],
            "global_pause_gate_enabled": settings.allow_campaign_pause,
            "live_provider_verification": "required_before_production_enablement", "notes": ["Native adapters require provider authorization and live verification.",
                                        "Structured imports are not verified provider connections."]}


@router.get("/connections")
def connections(request: Request, db: Session = Depends(get_db)):
    member = current_member(request, db)
    return {"items": [connection_view(row) for row in db.query(DataConnection).filter_by(org_id=member.org_id).order_by(DataConnection.id).limit(100).all()]}


@router.post("/connections", status_code=201)
def connect(body: ConnectRequest, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    member = current_member(request, db)
    review_permission(member)
    credentials = {k: v.get_secret_value() for k, v in (("access_token", body.access_token), ("refresh_token", body.refresh_token)) if v}
    config = {"manager_account": body.manager_account, "conversion_action": body.conversion_action}
    try:
        encrypted = provider_data.encrypt(credentials)
        name, currency = provider_data.verify(body.provider, body.account_id, credentials, config)
    except provider_data.ProviderError as exc:
        raise HTTPException(422, str(exc)) from None
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha() or currency != currency.upper():
        raise HTTPException(422, "Invalid provider currency")
    row = db.query(DataConnection).filter_by(org_id=member.org_id, provider=body.provider, account_id=body.account_id).first()
    if row and row.enabled:
        raise HTTPException(409, "Account already exists; disconnect it before reconnecting")
    if row:
        row.account_name, row.currency, row.secret = name, currency, encrypted
        row.configuration, row.attribution, row.enabled = config, body.attribution, True
        row.verified_at = datetime.now(timezone.utc)
    else:
        row = DataConnection(org_id=member.org_id, provider=body.provider, account_id=body.account_id,
                             account_name=name, currency=currency, secret=encrypted, configuration=config,
                             attribution=body.attribution, created_by=member.id)
        db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already exists") from None
    return connection_view(row)


@router.post("/connections/{connection_id}/disconnect")
def disconnect(connection_id: str, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    member = current_member(request, db)
    review_permission(member)
    row = db.query(DataConnection).filter_by(org_id=member.org_id, id=connection_id).first()
    if not row:
        raise HTTPException(404, "Connection not found")
    row.enabled, row.secret = False, ""
    db.commit()
    return connection_view(row)


@router.post("/connections/{connection_id}/sync", status_code=201)
def sync(connection_id: str, body: Period, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    member = current_member(request, db)
    review_permission(member)
    row = db.query(DataConnection).filter_by(org_id=member.org_id, id=connection_id, enabled=True).first()
    if not row:
        raise HTTPException(404, "Active connection not found")
    previous_secret = row.secret
    try:
        data = provider_data.fetch_dataset(row, body.start_date, body.end_date)
    except provider_data.ProviderError as exc:
        raise HTTPException(502, str(exc)) from None
    db.refresh(row)
    if not row.enabled or row.secret != previous_secret:
        raise HTTPException(409, "Connection changed during sync; rerun")
    return dataset_view(store(db, member, data, "provider_api", row.id))


@router.post("/datasets", status_code=201)
def upload(body: DatasetInput, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    member = current_member(request, db)
    review_permission(member)
    return dataset_view(store(db, member, body, "user_import"))


@router.get("/datasets")
def datasets(request: Request, limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    member = current_member(request, db)
    rows = db.query(MarketingDataset).filter_by(org_id=member.org_id).order_by(MarketingDataset.created_at.desc()).limit(limit).all()
    return {"items": [dataset_view(row) for row in rows]}


@router.post("/datasets/{dataset_id}/audit")
def audit(dataset_id: str, targets: AuditTargets, request: Request, db: Session = Depends(get_db)):
    check_write_origin(request)
    member = current_member(request, db)
    row = owned_dataset(db, member.org_id, dataset_id)
    try:
        return diagnostics(DatasetInput.model_validate(row.payload), targets, source=row.source)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
