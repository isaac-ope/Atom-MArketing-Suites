"""Database engine and session management — synchronous SQLite."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker, DeclarativeBase

from app.core.config import settings

db_url = settings.database_url

engine = create_engine(db_url, echo=False)
SessionLocal = sessionmaker(engine, class_=Session, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Dependency: yields a db session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables."""
    from app.models import user, campaign, post, analytics, marketing_intelligence, marketing_data, monitoring, execution, growth, local_auth, lifecycle, delivery, research, media  # noqa: F401
    Base.metadata.create_all(bind=engine)
