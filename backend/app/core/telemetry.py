"""Bounded, structured telemetry with zero payload logging.

HTTP requests receive new correlation IDs. The route template is resolved after
routing. Business mutations retain their own durable receipts; the HTTP history
is operational evidence and is intentionally not a transactional business audit.
"""
import contextvars,datetime,json,logging,os,re,sys,time,uuid,threading
from contextlib import contextmanager
from urllib.parse import urlsplit
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ParentBased,TraceIdRatioBased
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.trace import Status,StatusCode,SpanKind,SpanContext,TraceFlags,Link
from app.core.config import settings

LOG=logging.getLogger("atom.telemetry")
REQUEST=contextvars.ContextVar("atom_request_id",default=None)
INSTANCE=str(uuid.uuid4())
_SERVICE="atom-marketing"
_TRACER=None
_METER=None
_PROVIDERS=[]
_LOCK=threading.Lock()
_LAST_HEARTBEAT={}
_LAST_PRUNE=0
METRICS={}
METHODS={"GET","POST","PUT","PATCH","DELETE","HEAD","OPTIONS"}
OUTCOMES={"claimed","executing","succeeded","failed","cancelled","interrupted","stale","uncertain",
          "accepted","verified","reconciliation_required","failed_preflight","reconciled_paused",
          "reconciled_not_paused","reconciled_target","reconciled_other","completed","running","ready","queued","partial","skipped",
          "success","client_error","server_error","denied","blocked","submitting","deleted"}
KINDS={"monitoring","delivery","competitor","advertising","visibility","media","agent","http","conversation","crm","connection","campaign_plan"}
WORKERS={"monitoring","delivery","agent"}

def ids():
    sc=trace.get_current_span().get_span_context()
    return {"request_id":REQUEST.get(),"trace_id":format(sc.trace_id,"032x") if sc.is_valid else None,
            "span_id":format(sc.span_id,"016x") if sc.is_valid else None}

class SafeJSON(logging.Formatter):
    """Do not render third-party log messages, exception values, query strings or args."""
    def format(self,record):
        data={"timestamp":datetime.datetime.fromtimestamp(record.created,datetime.timezone.utc).isoformat(),
              "service":_SERVICE,"severity":record.levelname,"logger":record.name,**ids()}
        if record.name=="atom.telemetry":
            data.update(getattr(record,"safe_fields",{}))
        else:
            data["event"]="library.log"
            if record.exc_info:data["error_type"]=record.exc_info[0].__name__
            # Source and line identify code without recording exception text or locals.
            data["source"]=record.filename;data["line"]=record.lineno
        return json.dumps({k:v for k,v in data.items() if v is not None},separators=(",",":"),ensure_ascii=True)

def configure(service="atom-marketing-api"):
    global _TRACER,_METER,_SERVICE
    with _LOCK:
        if _TRACER is not None:return
        _SERVICE=service
        handler=logging.StreamHandler(sys.stdout);handler.setFormatter(SafeJSON())
        root=logging.getLogger();root.handlers[:]=[handler];root.setLevel(settings.marketing_log_level)
        for name in ("uvicorn","uvicorn.error","uvicorn.access","httpx","httpcore","sqlalchemy.engine"):
            logger=logging.getLogger(name);logger.handlers.clear();logger.propagate=True
            logger.setLevel(logging.WARNING)
        resource=Resource.create({"service.name":service,"service.instance.id":INSTANCE,
            "deployment.environment.name":"development" if settings.debug else "production"})
        rate=max(0.,min(1.,settings.marketing_trace_sample_rate))
        provider=TracerProvider(resource=resource,sampler=ParentBased(TraceIdRatioBased(rate)))
        readers=[]
        if settings.marketing_telemetry_enabled and os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
            # Bounded in-memory export; collector outage must not block marketing requests.
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=3),max_queue_size=2048,
                max_export_batch_size=256,schedule_delay_millis=3000,export_timeout_millis=5000))
            readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(timeout=3),
                export_interval_millis=30000,export_timeout_millis=5000))
        meter_provider=MeterProvider(resource=resource,metric_readers=readers)
        _PROVIDERS.extend([provider,meter_provider])
        _TRACER=provider.get_tracer("atom.marketing")
        _METER=meter_provider.get_meter("atom.marketing")
        METRICS.update(
            http_count=_METER.create_counter("atom.http.requests"),
            http_latency=_METER.create_histogram("atom.http.duration",unit="ms"),
            provider_count=_METER.create_counter("atom.provider.requests"),
            provider_latency=_METER.create_histogram("atom.provider.duration",unit="ms"),
            transitions=_METER.create_counter("atom.workflow.transitions"),
            db_count=_METER.create_counter("atom.db.operations"),
            db_latency=_METER.create_histogram("atom.db.duration",unit="ms"),
            audit_failures=_METER.create_counter("atom.operations.write_failures"))
        emit("telemetry.initialized",export_enabled=bool(readers))

# Only static event names and explicitly allowed primitive values are logged.
def emit(event,level=logging.INFO,**fields):
    allowed={"route","method","status_code","elapsed_ms","provider","outcome","kind","entity_id","worker","error_type","export_enabled"}
    data={"event":event}
    for k,v in fields.items():
        if k in allowed and isinstance(v,(str,int,float,bool)):
            data[k]=v[:180] if isinstance(v,str) else v
    LOG.log(level,"telemetry",extra={"safe_fields":data})

def _tracer():
    if _TRACER is None:configure()
    return _TRACER

def metric(name,value,attrs):
    if not settings.marketing_telemetry_enabled:return
    m=METRICS.get(name)
    if not m:return
    if name.endswith("latency"):m.record(value,attrs)
    else:m.add(value,attrs)

def provider_name(url):
    # No raw hostname or endpoint as a label; even operator hostnames can contain secrets.
    host=urlsplit(url).hostname or ""
    if host=="oauth2.googleapis.com":return "google_oauth"
    if host=="googleads.googleapis.com":return "google_ads"
    if host=="graph.facebook.com":return "meta"
    if host=="www.googleapis.com":return "google_search_console"
    if host=="analyticsdata.googleapis.com":return "ga4"
    if host=="api.openai.com":return "openai_search"
    return "configured_service"

@contextmanager
def dependency_span(provider,method):
    tracer=_tracer()
    method=method if method in METHODS else "OTHER"
    started=time.monotonic()
    outcome="success"
    with tracer.start_as_current_span("provider.request",kind=SpanKind.CLIENT,record_exception=False,set_status_on_exception=False) as span:
        span.set_attribute("atom.provider",provider)
        span.set_attribute("http.request.method",method)
        try:yield span
        except BaseException as exc:
            outcome="failed";span.set_status(Status(StatusCode.ERROR));span.set_attribute("error.type",type(exc).__name__)
            raise
        finally:
            ms=round((time.monotonic()-started)*1000,2)
            attrs={"provider":provider,"method":method,"outcome":outcome}
            metric("provider_count",1,attrs);metric("provider_latency",ms,attrs)
            emit("provider.finished",level=logging.WARNING if outcome=="failed" else logging.INFO,
                 provider=provider,method=method,outcome=outcome,elapsed_ms=ms)

@contextmanager
def worker_span(kind,entity_id=None,origin=None):
    tracer=_tracer();token=REQUEST.set(uuid.uuid4().hex)
    links=[]
    if origin and origin.get("trace_id") and origin.get("span_id"):
        try:
            sc=SpanContext(int(origin["trace_id"],16),int(origin["span_id"],16),True,TraceFlags(1))
            if sc.is_valid:links.append(Link(sc))
        except (ValueError,TypeError):pass
    with tracer.start_as_current_span("workflow."+kind,links=links,record_exception=False,set_status_on_exception=False) as span:
        span.set_attribute("atom.workflow.kind",kind)
        if entity_id:span.set_attribute("atom.workflow.id",entity_id)
        emit("workflow.started",kind=kind,entity_id=entity_id)
        try:yield
        except BaseException as exc:
            span.set_status(Status(StatusCode.ERROR))
            emit("workflow.exception",level=logging.ERROR,kind=kind,entity_id=entity_id,error_type=type(exc).__name__)
            raise
        finally:REQUEST.reset(token)

def record_transition(db,org_id,kind,entity_id,outcome,actor_id=None):
    """Called inside the same transaction as a critical state transition."""
    from app.models.operations import OperationEvent
    if kind not in KINDS or outcome not in OUTCOMES:raise ValueError("Invalid operation event")
    current=ids()
    db.add(OperationEvent(org_id=org_id,actor_id=actor_id,entity_kind=kind,
            entity_id=str(entity_id)[:100] if entity_id else None,outcome=outcome,
            request_id=current["request_id"],trace_id=current["trace_id"],created_at=int(time.time())))
    # This is an attempted transition until the transaction commits. Durable event is authoritative.
    db.info.setdefault('atom_committed_transitions',[]).append((kind,entity_id,outcome))

def store_http_event(member,route,method,status,ms,correlation):
    from app.models.operations import OperationEvent
    from app.core.database import SessionLocal
    try:
        with SessionLocal() as db:
            db.add(OperationEvent(org_id=member[0],actor_id=member[1],entity_kind="http",
                route=route,method=method,status_code=status,elapsed_ms=round(ms),
                outcome="server_error" if status>=500 else "client_error" if status>=400 else "success",
                request_id=correlation["request_id"],trace_id=correlation["trace_id"],created_at=int(time.time())))
            db.commit()
    except Exception as exc:
        metric("audit_failures",1,{"kind":"http"})
        emit("operations.history_unavailable",level=logging.ERROR,error_type=type(exc).__name__)

class TelemetryMiddleware:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.app(scope,receive,send)
        from starlette.concurrency import run_in_threadpool
        request_id=uuid.uuid4().hex;token=REQUEST.set(request_id)
        method=scope.get("method","OTHER")
        if method not in METHODS:method="OTHER"
        started=time.monotonic();status=500;response_started=False
        with _tracer().start_as_current_span("http.request",kind=SpanKind.SERVER,record_exception=False,set_status_on_exception=False) as span:
            correlation=ids()
            async def wrapped(message):
                nonlocal status,response_started
                if message["type"]=="http.response.start":
                    response_started=True;status=message["status"]
                    extra=[(b"x-request-id",request_id.encode())]
                    if correlation["trace_id"]:extra.append((b"x-trace-id",correlation["trace_id"].encode()))
                    message={**message,"headers":[(k,v) for k,v in message.get("headers",[]) if k.lower() not in (b"x-request-id",b"x-trace-id")]+extra}
                await send(message)
            try:await self.app(scope,receive,wrapped)
            except Exception as exc:
                span.set_status(Status(StatusCode.ERROR))
                emit("http.exception",level=logging.ERROR,error_type=type(exc).__name__)
                if response_started:raise
                from starlette.responses import JSONResponse
                await JSONResponse({'detail':'Internal service error','request_id':request_id},status_code=500)(scope,receive,wrapped)
            finally:
                route=getattr(scope.get("route"),"path",None) or "unmatched"
                route=route[:180]
                ms=round((time.monotonic()-started)*1000,2)
                span.update_name(method+" "+route)
                span.set_attribute("http.route",route);span.set_attribute("http.request.method",method);span.set_attribute("http.response.status_code",status)
                if status>=500:span.set_status(Status(StatusCode.ERROR))
                attrs={"route":route,"method":method,"status_class":str(status//100)+"xx"}
                metric("http_count",1,attrs);metric("http_latency",ms,attrs)
                emit("http.finished",level=logging.ERROR if status>=500 else logging.INFO,route=route,method=method,status_code=status,elapsed_ms=ms)
                member=scope.get("state",{}).get("telemetry_member")
                try:
                    if settings.marketing_telemetry_enabled and member and method in {"POST","PUT","PATCH","DELETE"} and route.startswith("/api/"):
                        await run_in_threadpool(store_http_event,member,route,method,status,ms,correlation)
                finally:REQUEST.reset(token)

def heartbeat(service):
    if service not in WORKERS:raise ValueError("Unknown worker")
    now=int(time.time())
    if now-_LAST_HEARTBEAT.get(service,0)<20:return
    from app.core.database import SessionLocal
    from app.models.operations import WorkerHeartbeat
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    with SessionLocal() as db:
        insert=pg_insert if db.get_bind().dialect.name=="postgresql" else sqlite_insert
        stmt=insert(WorkerHeartbeat).values(service=service,instance=INSTANCE,seen_at=now)
        db.execute(stmt.on_conflict_do_update(index_elements=["service","instance"],set_={"seen_at":now}))
        db.commit()
    _LAST_HEARTBEAT[service]=now

def prune_operations():
    global _LAST_PRUNE
    now=int(time.time())
    if now-_LAST_PRUNE<3600:return
    from app.models.operations import OperationEvent,WorkerHeartbeat
    from app.core.database import SessionLocal
    from sqlalchemy import delete,select
    keep=max(7,min(365,settings.marketing_operations_retention_days))
    with SessionLocal() as db:
        from app.models.local_auth import LoginBucket,LocalSession
        db.execute(delete(LoginBucket).where(LoginBucket.expires_at<now-86400))
        db.execute(delete(LocalSession).where(LocalSession.expires_at<now-86400))
        ids=select(OperationEvent.id).where(OperationEvent.created_at<now-keep*86400).limit(5000)
        db.execute(delete(OperationEvent).where(OperationEvent.id.in_(ids)),execution_options={"synchronize_session":False})
        db.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.seen_at<now-86400))
        db.commit()
    _LAST_PRUNE=now


# Emit committed transition metrics only after the transaction succeeds.
from sqlalchemy import event as _event
from sqlalchemy.orm import Session as _Session
@_event.listens_for(_Session,"after_commit")
def committed(db):
    for kind,entity_id,outcome in db.info.pop("atom_committed_transitions",[]):
        metric("transitions",1,{"kind":kind,"outcome":outcome})
        emit("workflow.transition_committed",kind=kind,entity_id=entity_id,outcome=outcome)
@_event.listens_for(_Session,"after_rollback")
def rolled_back(db):
    db.info.pop("atom_committed_transitions",None)
