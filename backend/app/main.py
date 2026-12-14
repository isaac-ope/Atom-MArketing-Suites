"""Atom Marketing Suite — FastAPI Application."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.database import init_db, SessionLocal
from app.mock_data.seed import seed_database
from app.api.auth import router as auth_router
from app.api.routes import router as api_router
from app.api.marketing_intelligence import router as intelligence_router
from app.core.config import validate_runtime
from app.api.marketing_data import router as data_router
from app.api.measurement import router as measurement_router
from app.api.monitoring import router as monitoring_router
from app.api.execution import router as execution_router
from app.api.growth import router as growth_router
from app.api.local_auth import router as local_auth_router
from app.api.lifecycle import router as lifecycle_router, public_router
from app.api.delivery import router as delivery_router
from app.api.research import router as research_router
from app.api.media import router as media_router
from app.api.ecosystem import router as ecosystem_router
from app.api.operations import router as operations_router
from app.api.agents import router as agents_router
from app.api.product import router as product_router
from app.api.conversations import router as conversation_router
from app.core.telemetry import TelemetryMiddleware, configure, emit

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Do not echo invalid inputs (including access tokens) or raw request bodies.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(e["loc"]), "type": e["type"], "msg": e["msg"]} for e in exc.errors()
    ]})


# CORS — allow frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        * (["http://localhost:3000", "http://127.0.0.1:3000"] if settings.debug else []),
    ],
    allow_credentials=True,
    expose_headers=['X-Request-ID','X-Trace-ID'],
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

app.add_middleware(TelemetryMiddleware)

# Routers
app.include_router(auth_router)
app.include_router(api_router)
app.include_router(intelligence_router)
app.include_router(data_router)
app.include_router(measurement_router)
app.include_router(monitoring_router)
app.include_router(execution_router)
app.include_router(growth_router)
app.include_router(local_auth_router)
app.include_router(lifecycle_router)
app.include_router(delivery_router)
app.include_router(research_router)
app.include_router(media_router)
app.include_router(ecosystem_router)
app.include_router(operations_router)
app.include_router(agents_router)
app.include_router(product_router)
app.include_router(conversation_router)
app.include_router(public_router)


@app.on_event("startup")
async def startup():
    """Initialize database and seed on startup."""
    configure('atom-marketing-api')
    validate_runtime()
    init_db()
    emit('service.ready')
    if settings.debug and settings.auth_mode == 'crowther_sso':
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "version": "0.2.0", "demo_login_enabled": settings.debug and settings.auth_mode == "crowther_sso", "auth_mode": settings.auth_mode}

