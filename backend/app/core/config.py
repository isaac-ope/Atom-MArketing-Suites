"""Application configuration."""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Atom Marketing Suite"
    debug: bool = True

    # Crowther SSO — set these in environment or .env
    sso_issuer: str = "https://sso-provider-17v8gc.cloud.crowtherlabs.com"
    sso_client_id: str = ""
    sso_client_secret: str = ""
    sso_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Database
    database_url: str = "sqlite:///./atom_marketing.db"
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

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
