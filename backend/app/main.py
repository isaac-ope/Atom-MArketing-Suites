"""Atom Marketing Suite — FastAPI Application."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.database import init_db, SessionLocal
from app.mock_data.seed import seed_database
from app.api.auth import router as auth_router
from app.api.routes import router as api_router

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

# CORS — allow frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Session middleware for PKCE state storage
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    session_cookie="atom_session",
    max_age=3600,
)

# Routers
app.include_router(auth_router)
app.include_router(api_router)


@app.on_event("startup")
async def startup():
    """Initialize database and seed on startup."""
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "version": "0.1.0"}


@app.get("/auth/dev-login")
async def dev_login(request: Request):
    """Development login — creates a session without SSO. Only in debug mode."""
    if not settings.debug:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "Not available"}, status_code=404)
    from app.core.auth import make_session_cookie
    from app.mock_data.seed import SAMPLE_ORG_ID, SAMPLE_USER_ID
    from app.core.database import SessionLocal
    db = SessionLocal()
    try:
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
    finally:
        db.close()
    session_data = {
        "user_id": SAMPLE_USER_ID, "email": "damzy@brightwave.com",
        "name": "Damzy", "org_id": SAMPLE_ORG_ID,
        "org_name": "BrightWave Marketing",
        "roles": ["app_admin", "user"], "refresh_token": "",
    }
    cookie_value = make_session_cookie(session_data)
    from fastapi.responses import JSONResponse
    response = JSONResponse({"authenticated": True, "user": session_data, "cookie": cookie_value})
    response.set_cookie(
        key="session", value=cookie_value,
        httponly=True, samesite="lax",
        max_age=86400 * 7, secure=False,
    )
    return response
