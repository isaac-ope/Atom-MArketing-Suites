"""SSO authentication routes."""
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.orm import Session

from app.core.auth import (
    make_pkce_pair, make_state, make_authorize_url,
    exchange_code, make_session_cookie, read_session_cookie,
)
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User, Organization

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login")
async def login(request: Request):
    """Redirect user to Crowther SSO sign-in."""
    if settings.auth_mode != 'crowther_sso':
        raise HTTPException(404, 'Crowther SSO is not enabled')
    verifier, challenge = make_pkce_pair()
    state = make_state()
    nonce = secrets.token_urlsafe(16)

    request.session["pkce_verifier"] = verifier
    request.session["oauth_state"] = state
    request.session["oauth_nonce"] = nonce

    url = make_authorize_url(state, challenge, nonce)
    return RedirectResponse(url)


@router.get("/callback")
async def callback(request: Request, code: str = "", state: str = "", error: str = "",
                   db: Session = Depends(get_db)):
    """Handle SSO callback."""
    if settings.auth_mode != 'crowther_sso':
        raise HTTPException(404, 'Crowther SSO is not enabled')
    if error:
        raise HTTPException(400, f"SSO error: {error}")

    saved_state = request.session.get("oauth_state", "")
    if not saved_state or saved_state != state:
        raise HTTPException(401, "State mismatch — possible CSRF")

    verifier = request.session.pop("pkce_verifier", "")
    nonce = request.session.pop("oauth_nonce", "")
    request.session.pop("oauth_state", None)

    if not verifier or not nonce:
        raise HTTPException(400, "Missing PKCE parameters. Start login again.")

    # Exchange code for tokens
    result = await exchange_code(code, verifier, nonce)
    user_data = result["user"]

    if not user_data.get("id") or not user_data.get("org_id"):
        raise HTTPException(403, "Organisation membership required")
    if not settings.debug and user_data["org_id"] == "org-demo-001":
        raise HTTPException(403, "Demo workspace is disabled")
    org = db.get(Organization, user_data["org_id"])
    if not org:
        db.add(Organization(id=user_data["org_id"], name=user_data.get("org_name") or "My Company"))
    # Upsert user
    existing = db.query(User).filter(User.id == user_data["id"]).first()
    if existing:
        existing.name = user_data["name"]
        existing.email = user_data["email"]
        existing.org_id = user_data["org_id"]
        existing.roles = user_data["roles"] if isinstance(user_data["roles"], list) else []
        existing.last_login = datetime.now(timezone.utc)
    else:
        db.add(User(
            id=user_data["id"], email=user_data["email"], name=user_data["name"],
            org_id=user_data["org_id"], roles=user_data["roles"] if isinstance(user_data["roles"], list) else [],
        ))
    db.commit()

    session_data = {
        "user_id": user_data["id"], "email": user_data["email"],
        "name": user_data["name"], "org_id": user_data["org_id"],
        "org_name": user_data.get("org_name", ""),
        "roles": user_data["roles"],
    }
    cookie_value = make_session_cookie(session_data)
    response = RedirectResponse(url=f"{settings.frontend_url}/?login=success", status_code=303)
    response.set_cookie(
        key="session", value=cookie_value,
        httponly=True, samesite="lax",
        max_age=3600, secure=not settings.debug,
    )
    return response


@router.get("/me")
async def get_me(request: Request):
    cookie = request.cookies.get("session", "")
    if not cookie:
        raise HTTPException(401, "Not authenticated")
    session = read_session_cookie(cookie)
    if not session:
        raise HTTPException(401, "Session expired or invalid")
    from app.api.marketing_intelligence import current_member
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        member = current_member(request, db)
        roles = member.roles
    return {
        "id": session["user_id"], "email": session["email"],
        "name": session["name"], "org_id": session["org_id"],
        "org_name": session.get("org_name", ""),
        "roles": roles, "authenticated": True,
    }


@router.get("/dev-login")
async def dev_login(request: Request, db: Session = Depends(get_db)):
    """Development login — creates a session without SSO. Only in debug mode."""
    if not settings.debug or settings.auth_mode != 'crowther_sso':
        raise HTTPException(404, "Development login is not enabled")
    from app.mock_data.seed import SAMPLE_ORG_ID, SAMPLE_USER_ID
    from app.models.user import User, Organization
    existing = db.query(User).filter(User.id == SAMPLE_USER_ID).first()
    if not existing:
        org = db.query(Organization).filter(Organization.id == SAMPLE_ORG_ID).first()
        if not org:
            org = Organization(id=SAMPLE_ORG_ID, name="BrightWave Marketing", plan="growth")
            db.add(org)
        db.add(User(
            id=SAMPLE_USER_ID, email="damzy@brightwave.com", name="Damzy",
            org_id=SAMPLE_ORG_ID, roles=["app_admin", "user"],
            business_name="BrightWave Marketing", timezone="UTC+01:00",
        ))
        db.commit()
    session_data = {
        "user_id": SAMPLE_USER_ID, "email": "damzy@brightwave.com",
        "name": "Damzy", "org_id": SAMPLE_ORG_ID,
        "org_name": "BrightWave Marketing",
        "roles": ["app_admin", "user"], "refresh_token": "",
    }
    cookie_value = make_session_cookie(session_data)
    response = JSONResponse({"authenticated": True, "user": session_data})
    response.set_cookie(
        key="session", value=cookie_value,
        httponly=True, samesite="lax",
        max_age=3600, secure=not settings.debug,
    )
    return response


@router.post("/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    from app.api.marketing_intelligence import check_write_origin
    from app.core.local_auth import revoke_session
    check_write_origin(request)
    claims = read_session_cookie(request.cookies.get("session", "")) or {}
    if isinstance(claims, dict) and claims.get("local_sid"):
        revoke_session(db, claims["local_sid"])
    response = JSONResponse({"ok": True})
    response.delete_cookie("session", path="/", httponly=True, secure=not settings.debug, samesite="lax")
    return response
