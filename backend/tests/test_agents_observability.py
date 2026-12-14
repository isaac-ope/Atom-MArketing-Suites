"""Agent lifecycle, privacy and real PostgreSQL concurrency regression tests."""
import json,logging,os,time,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import app.main
from app.api import agents,operations
from app.core.auth import make_session_cookie
from app.core.config import settings
from app.core.database import Base,get_db
from app.core.local_auth import consume_bucket
from app.core.telemetry import SafeJSON,TelemetryMiddleware,record_transition
from app.models.agents import AgentDefinition,AgentRun
from app.models.operations import OperationEvent
from app.models.user import Organization,User
from app.services import agent_worker,crowther_search,visibility

DEFINITION={"name":"Evidence review","steps":[{"kind":"attribution"},{"kind":"summary"}]}
PROBE={"title":"Brand study","brand":{"name":"Example","domains":["example.com"]},
       "prompt":{"id":"p1","text":"Compare marketing tools","intent":"comparison"},
       "locale":"en-NG","request_key":"visibility-test-01","confirm_model_call":True}

def seed(db):
    db.add_all([Organization(id="a",name="A"),Organization(id="b",name="B"),
        User(id="owner",org_id="a",email="owner@example.com",roles=["app_admin"]),
        User(id="viewer",org_id="a",email="viewer@example.com",roles=["user"]),
        User(id="other",org_id="b",email="other@example.com",roles=["app_admin"])])
    db.commit()

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        with self.Session() as db:seed(db)
        api=FastAPI();api.add_middleware(TelemetryMiddleware)
        api.include_router(agents.router);api.include_router(operations.router)
        def dep():
            with self.Session() as db:yield db
        api.dependency_overrides[get_db]=dep
        self.patch=patch("app.core.database.SessionLocal",self.Session);self.patch.start()
        self.client=TestClient(api);self.login()
    def tearDown(self):
        self.client.close();self.patch.stop();self.engine.dispose()
    def login(self,user="owner",org="a"):
        self.client.cookies.set("session",make_session_cookie({"user_id":user,"org_id":org}))
    def queue(self):
        r=self.client.post("/api/agents",json=DEFINITION)
        self.assertEqual(r.status_code,201,r.text);agent=r.json()
        first=self.client.post("/api/agents/"+agent["id"]+"/run",json={"request_key":"manual-test-001"})
        self.assertEqual(first.status_code,201,first.text)
        second=self.client.post("/api/agents/"+agent["id"]+"/run",json={"request_key":"manual-test-001"})
        self.assertEqual(first.json()["id"],second.json()["id"])
        return agent,first
    def test_agent_receipts_and_request_trace(self):
        agent,response=self.queue();run=response.json()
        self.assertEqual(run["origin"]["request_id"],response.headers["x-request-id"])
        self.assertEqual(run["origin"]["trace_id"],response.headers["x-trace-id"])
        with self.Session() as db:
            self.assertEqual(agent_worker.claim(db,int(time.time())),run["id"])
        with self.Session() as db,patch.object(settings,"marketing_agents_enabled",True):
            agent_worker.run(db,run["id"])
        receipt=self.client.get("/api/agents/runs/"+run["id"]).json()
        self.assertEqual(receipt["run"]["status"],"succeeded")
        self.assertEqual([s["status"] for s in receipt["steps"]],["succeeded","succeeded"])
        self.assertEqual(receipt["steps"][1]["result"]["external_actions"],"none")
        events=self.client.get("/api/operations/events",params={"request_id":response.headers["x-request-id"]}).json()["items"]
        self.assertTrue(any(e["route"]=="/api/agents/{id}/run" for e in events))
        self.assertTrue(any(e["outcome"]=="queued" for e in events))
        self.login("other","b")
        self.assertEqual(self.client.get("/api/agents/runs/"+run["id"]).status_code,404)
        self.assertEqual(self.client.get("/api/operations/events").json()["items"],[])
        self.login("viewer","a")
        self.assertEqual(self.client.get("/api/operations/events").status_code,403)
        self.assertEqual(self.client.post("/api/agents",json=DEFINITION).status_code,403)
    def test_expired_claim_not_replayed(self):
        agent,response=self.queue();id=response.json()["id"]
        with self.Session() as db:
            self.assertEqual(agent_worker.claim(db,int(time.time())),id)
            r=db.get(AgentRun,id);r.lease_until=int(time.time())-1;db.commit()
            agent_worker.sweep(db,int(time.time()));db.expire_all()
            self.assertEqual(db.get(AgentRun,id).status,"interrupted")
            self.assertIsNone(db.get(AgentDefinition,agent["id"]).active_run)
            self.assertIsNone(agent_worker.claim(db,int(time.time())))
    def test_stop_cancels_pending_work(self):
        a,r=self.queue();id=r.json()["id"]
        self.assertEqual(self.client.post("/api/agents/"+a["id"]+"/stop",json={}).status_code,200)
        data=self.client.get("/api/agents/runs/"+id).json()
        self.assertEqual(data["run"]["status"],"cancelled")
        self.assertEqual([s["status"] for s in data["steps"]],["skipped","skipped"])
    def test_transaction_rollback_does_not_emit_committed_event(self):
        with self.Session() as db,patch("app.core.telemetry.emit") as emit:
            record_transition(db,"a","agent","test","queued");db.flush();db.rollback()
            self.assertEqual(db.query(OperationEvent).filter_by(entity_id="test").count(),0)
            self.assertFalse(any(c.args[0]=="workflow.transition_committed" for c in emit.call_args_list))
            record_transition(db,"a","agent","test","queued");db.commit()
            self.assertEqual(db.query(OperationEvent).filter_by(entity_id="test").count(),1)
            self.assertTrue(any(c.args[0]=="workflow.transition_committed" for c in emit.call_args_list))
    def test_write_tools_and_unconsented_transfer_rejected(self):
        for steps in [[{"kind":"send_email"}],[{"kind":"attribution"},{"kind":"summary","use_model":True}]]:
            self.assertEqual(self.client.post("/api/agents",json={"name":"invalid","steps":steps}).status_code,422)

class TraceTests(unittest.TestCase):
    def test_route_template_not_raw_url_and_safe_error(self):
        api=FastAPI();api.add_middleware(TelemetryMiddleware)
        @api.get("/private/{token}")
        def route(token:str):raise RuntimeError("secret="+token)
        with TestClient(api) as client,patch("app.core.telemetry.emit") as emit:
            a=client.get("/private/sensitive-value?password=do-not-log",headers={"X-Request-ID":"forged"})
            b=client.get("/private/another-secret")
            self.assertEqual(a.status_code,500)
            self.assertRegex(a.headers["x-request-id"],r"^[a-f0-9]{32}$")
            self.assertRegex(a.headers["x-trace-id"],r"^[a-f0-9]{32}$")
            self.assertNotEqual(a.headers["x-request-id"],b.headers["x-request-id"])
            self.assertNotIn("sensitive-value",a.text)
            self.assertNotIn("sensitive-value",str(emit.call_args_list))
            self.assertNotIn("do-not-log",str(emit.call_args_list))
            self.assertTrue(any(c.kwargs.get("route")=="/private/{token}" for c in emit.call_args_list))
    def test_third_party_log_args_are_never_rendered(self):
        record=logging.LogRecord("httpx",logging.INFO,"client.py",12,"Bearer %s",("private-secret",),None)
        result=json.loads(SafeJSON().format(record))
        self.assertEqual(result["event"],"library.log")
        self.assertNotIn("private-secret",str(result))

class ProviderTests(unittest.TestCase):
    def test_openai_search_requires_completed_search_and_structured_sources(self):
        req=visibility.ProbeRequest.model_validate({**PROBE,"provider":"openai_search"})
        output=[{"type":"web_search_call","status":"completed"},{"type":"message","role":"assistant","status":"completed",
                 "content":[{"type":"output_text","text":"Example is a marketing platform.",
                 "annotations":[{"type":"url_citation","url":"https://example.com/docs"}]}]}]
        result=visibility.parse_openai_search(req,{"status":"completed","model":"test-model","output":output})
        self.assertEqual(result.observations[0].surface,"search_api")
        self.assertEqual(visibility.analyze(result)["groups"][0]["entities"][0]["citation_rate"],1)
        with self.assertRaises(ValueError):
            visibility.parse_openai_search(req,{"status":"completed","model":"test-model","output":output[1:]})
    def test_crowther_search_tenant_keys_and_citations(self):
        req=visibility.ProbeRequest.model_validate({**PROBE,"provider":"crowther_search"})
        with patch.object(settings,"marketing_crowther_search_url","https://search.example.com"),patch.object(settings,"marketing_crowther_search_org_keys",'{"a":"key-a","b":"key-b"}'):
            self.assertTrue(crowther_search.configured("a"))
            self.assertFalse(crowther_search.configured("other"))
            data={"answer":{"status":"generated","text":"Example is a workspace.","citations":[{"id":"source1","url":"https://example.com"}]},
                  "results":[{"id":"source1","url":"https://example.com"}]}
            with patch.object(crowther_search,"call",return_value=data):
                self.assertEqual(crowther_search.answer_observation(req,"a").observations[0].status,"answered")
                data["answer"]["citations"][0]["id"]="not-present"
                self.assertEqual(crowther_search.answer_observation(req,"a").observations[0].status,"failed")
        with patch.object(settings,"marketing_crowther_search_url","https://search.example.com"),patch.object(settings,"marketing_crowther_search_org_keys",'{"a":"same","b":"same"}'):
            self.assertFalse(crowther_search.configured("a"))

@unittest.skipUnless(os.environ.get("MARKETING_TEST_PG_URL"),"PostgreSQL integration service not configured")
class PostgresConcurrencyTests(unittest.TestCase):
    def setUp(self):
        url=os.environ["MARKETING_TEST_PG_URL"]
        self.schema="test_atom_"+uuid.uuid4().hex
        self.admin=create_engine(url)
        with self.admin.begin() as c:c.execute(text("CREATE SCHEMA "+self.schema))
        self.engine=create_engine(url,connect_args={"options":"-csearch_path="+self.schema})
        Base.metadata.create_all(self.engine)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        with self.Session() as db:seed(db)
    def tearDown(self):
        self.engine.dispose()
        with self.admin.begin() as c:c.execute(text("DROP SCHEMA "+self.schema+" CASCADE"))
        self.admin.dispose()
    def test_one_claim_under_concurrent_workers(self):
        now=int(time.time())
        with self.Session() as db:
            a=AgentDefinition(org_id="a",name="Concurrency",configuration=DEFINITION,created_by="owner",created_at=now)
            db.add(a);db.flush();r=agents.queue(db,a,"owner","manual:concurrent-test");db.commit();id=r.id
        barrier=Barrier(4,timeout=20)
        def worker(_):
            with self.Session() as db:
                barrier.wait();return agent_worker.claim(db,now)
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(worker,range(4)))
        self.assertEqual(results.count(id),1)
        with self.Session() as db:
            self.assertEqual(db.query(OperationEvent).filter_by(entity_id=id,outcome="claimed").count(),1)
    def test_concurrent_quota_is_atomic(self):
        now=int(time.time());barrier=Barrier(8,timeout=20)
        def consume(_):
            with self.Session() as db:
                barrier.wait();ok=consume_bucket(db,"test:quota",seconds=86400,limit=3,now=now);db.commit();return ok
        with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(consume,range(8)))
        self.assertEqual(sum(results),3)
