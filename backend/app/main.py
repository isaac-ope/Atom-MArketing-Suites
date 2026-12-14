"""Atom Marketing Suite — FastAPI Application."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.database import init_db, SessionLocal
from app.mock_data.seed import seed_database
from app.api.auth import router as auth_router
from app.api.routes import router as api_router
from app.api.marketing_intelligence import router as intelligence_router
from app.core.config import validate_runtime

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
)

# CORS — allow frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        * (["http://localhost:3000", "http://127.0.0.1:3000"] if settings.debug else []),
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
    https_only=not settings.debug,
)

# Routers
app.include_router(auth_router)
app.include_router(api_router)
app.include_router(intelligence_router)


@app.on_event("startup")
async def startup():
    """Initialize database and seed on startup."""
    validate_runtime()
    init_db()
    if settings.debug:
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "version": "0.2.0", "demo_login_enabled": settings.debug}

