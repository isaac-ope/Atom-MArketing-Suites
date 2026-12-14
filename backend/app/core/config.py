"""Application configuration."""
from typing import Literal
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Atom Marketing Suite"
    debug: bool = False
    auth_mode: Literal['crowther_sso','local'] = 'crowther_sso'

    # Crowther SSO — set these in environment or .env
    sso_issuer: str = "https://sso-provider-17v8gc.cloud.crowtherlabs.com"
    sso_client_id: str = ""
    sso_client_secret: str = ""
    sso_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Database
    database_url: str = "sqlite:///./atom_marketing.db"
    marketing_db_host: str = ""
    marketing_db_port: int = 5432
    marketing_db_user: str = "atom"
    marketing_db_password: str = ""
    marketing_db_name: str = "atom_marketing"
    # Override with env DATABASE_URL for PostgreSQL:
    # "postgresql://user:pass@localhost:5432/atom_marketing"
    # For PostgreSQL switch: "postgresql://user:pass@localhost:5432/atom_marketing"

    # Session
    session_secret_key: str = "dev-secret-change-in-production-abc123"

    # Frontend URL (for CORS)
    frontend_url: str = "http://localhost:3000"

    # OpenSEO service URL (e.g. http://open-seo:3001 in Docker)
    openseo_url: str = ""

    # Optional LLM settings for AI Marketing Agent
    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4o-mini"

    # Optional provider credentials. Never put these into prompts or responses.
    marketing_vault_key: str = ""
    marketing_external_model_context: bool = False
    google_marketing_client_id: str = ""
    google_marketing_client_secret: str = ""
    google_ads_developer_token: str = ""
    google_ads_api_version: str = "v26"
    meta_ads_api_version: str = ""
    marketing_worker_enabled: bool = False
    marketing_model_base_url: str = ""
    marketing_model_name: str = ""
    marketing_model_api_key: str = ""
    marketing_model_brand_context: bool = False
    marketing_visibility_probes_enabled: bool = False
    marketing_openai_search_key: str = ""
    marketing_openai_search_model: str = ""
    marketing_search_orgs: str = ""
    marketing_search_daily_limit: int = 20
    marketing_crowther_search_url: str = ""
    marketing_crowther_search_org_keys: str = ""
    allow_campaign_pause: bool = False
    marketing_ad_budget_caps: str = ""
    marketing_allow_campaign_resume: bool = False
    marketing_public_pages_enabled: bool = False
    marketing_delivery_enabled: bool = False
    marketing_delivery_orgs: str = ""
    marketing_smtp_host: str = ""
    marketing_smtp_port: int = 465
    marketing_smtp_username: str = ""
    marketing_smtp_password: str = ""
    marketing_smtp_from: str = ""
    marketing_sender_address: str = ""
    marketing_mastodon_base_url: str = ""
    marketing_linkedin_api_version: str = ""
    marketing_x_publishing_enabled: bool = False
    marketing_comfy_base_url: str = ""
    marketing_comfy_api_key: str = ""
    marketing_comfy_workflows: str = ""
    marketing_atom_connect_url: str = ""
    marketing_atom_connect_introspection_url: str = ""
    marketing_atom_connect_introspection_token: str = ""
    marketing_atom_connect_tenancies: str = ""
    marketing_agents_enabled: bool = False
    marketing_agent_model_summary: bool = False
    marketing_telemetry_enabled: bool = True
    marketing_trace_sample_rate: float = 1.0
    marketing_operations_retention_days: int = 90
    marketing_log_level: Literal["DEBUG","INFO","WARNING","ERROR"] = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

def validate_runtime():
    if settings.debug:
        return
    secret = settings.session_secret_key
    if len(secret) < 32 or secret.startswith(("dev-", "change-", "change_")):
        raise RuntimeError("Production requires a unique random SESSION_SECRET_KEY of at least 32 characters")
    if settings.marketing_db_host and (len(settings.marketing_db_password)<16 or settings.marketing_db_password in ("atom","password")):
        raise RuntimeError("Production database password must be unique and strong")
    if not settings.frontend_url.startswith("https://"):
        raise RuntimeError("Production requires an HTTPS FRONTEND_URL")
    if settings.auth_mode == 'crowther_sso' and (not settings.sso_client_id or not settings.sso_client_secret):
        raise RuntimeError("Production requires Crowther SSO credentials")
