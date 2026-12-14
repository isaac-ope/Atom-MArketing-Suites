"""Database engine and session management — synchronous SQLite."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker, DeclarativeBase

from app.core.config import settings

db_url = settings.database_url

engine = create_engine(db_url, echo=False, pool_pre_ping=True, hide_parameters=True,
                       **({"pool_size":5,"max_overflow":5,"pool_timeout":10,"pool_recycle":1800}
                          if not db_url.startswith("sqlite") else {"connect_args":{"timeout":10}}))

if db_url.startswith("sqlite"):
    @event.listens_for(engine,"connect")
    def sqlite_defaults(conn, _):
        cursor=conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=10000")
        if ":memory:" not in db_url:cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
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
    from app.models import user, campaign, post, analytics, marketing_intelligence, marketing_data, monitoring, execution, growth, local_auth, lifecycle, delivery, research, media, operations, agents  # noqa: F401
    Base.metadata.create_all(bind=engine)
