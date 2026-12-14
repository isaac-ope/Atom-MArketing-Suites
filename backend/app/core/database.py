"""Database engine and session management — SQLite development and PostgreSQL deployment."""
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import URL
import time
from sqlalchemy.orm import Session, sessionmaker, DeclarativeBase

from app.core.config import settings

db_url = URL.create('postgresql+psycopg2',username=settings.marketing_db_user,password=settings.marketing_db_password,
                    host=settings.marketing_db_host,port=settings.marketing_db_port,database=settings.marketing_db_name) if settings.marketing_db_host else settings.database_url
if isinstance(db_url,str) and db_url.startswith('postgresql://'):
    db_url='postgresql+psycopg2://'+db_url[len('postgresql://'):]
is_sqlite = str(db_url).startswith('sqlite')

engine = create_engine(db_url, echo=False, pool_pre_ping=True, hide_parameters=True,
                       **({"pool_size":5,"max_overflow":5,"pool_timeout":10,"pool_recycle":1800}
                          if not is_sqlite else {"connect_args":{"timeout":10}}))

if is_sqlite:
    @event.listens_for(engine,"connect")
    def sqlite_defaults(conn, _):
        cursor=conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=10000")
        if ":memory:" not in str(db_url):cursor.execute("PRAGMA journal_mode=WAL")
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
    from app.models import user, campaign, post, analytics, marketing_intelligence, marketing_data, monitoring, execution, growth, local_auth, lifecycle, delivery, research, media, operations, agents, product  # noqa: F401
    # Serialise additive bootstrapping across Postgres replicas. create_all never
    # silently repairs existing incompatible tables or destroys data.
    with engine.begin() as connection:
        if connection.dialect.name=="postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(438129760142)"))
        Base.metadata.create_all(bind=connection)
        schema=inspect(connection)
        for table in Base.metadata.sorted_tables:
            existing={c["name"] for c in schema.get_columns(table.name)}
            missing=set(table.columns.keys())-existing
            if missing:raise RuntimeError("Database schema requires an explicit migration: "+table.name)

@event.listens_for(engine,"before_cursor_execute")
def _query_start(conn,cursor,statement,parameters,context,executemany):
    context._atom_start=time.monotonic()
    prefix=statement.lstrip().split(None,1)[0].upper() if statement.strip() else "OTHER"
    context._atom_operation=prefix if prefix in ("SELECT","INSERT","UPDATE","DELETE","CREATE","ALTER","PRAGMA") else "OTHER"

@event.listens_for(engine,"after_cursor_execute")
def _query_end(conn,cursor,statement,parameters,context,executemany):
    from app.core.telemetry import metric
    attrs={"operation":context._atom_operation,"outcome":"success"}
    metric("db_count",1,attrs);metric("db_latency",(time.monotonic()-context._atom_start)*1000,attrs)

@event.listens_for(engine,"handle_error")
def _query_failure(exception_context):
    from app.core.telemetry import metric,emit
    ctx=exception_context.execution_context
    if ctx and hasattr(ctx,"_atom_start"):
        attrs={"operation":ctx._atom_operation,"outcome":"failed"}
        metric("db_count",1,attrs);metric("db_latency",(time.monotonic()-ctx._atom_start)*1000,attrs)
    emit("database.operation_failed",level=40,error_type=type(exception_context.original_exception).__name__)

