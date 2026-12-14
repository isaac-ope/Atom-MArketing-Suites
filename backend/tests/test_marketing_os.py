"""No external requests in CI; verify persistence, permission gates, and provider contracts."""
import json,re,time,unittest
from datetime import date,timedelta
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from pydantic import ValidationError
import app.main
from app.core.config import settings
from app.core.database import Base,get_db
from app.core.auth import make_session_cookie
from app.api import growth,lifecycle,delivery,media,research,ecosystem,routes,product,conversations,marketing_data,measurement
from app.models.user import User,Organization
from app.models.lifecycle import Contact,Exposure,Touch,Conversion
from app.models.delivery import DeliveryJob
from app.models.media import MediaJob
from app.services import delivery_worker,bayesian_mmm,provider_data,media as media_svc,research as research_svc,lifecycle as lifecycle_svc
from app.api.execution import target_matches

BRAND={"name":"Example","product":"Workspace","audience":"Small teams","positioning":"Own your data.",
       "benefits":["Export your work"],"tone":"Plain English","website":"https://example.com",
       "prohibited_claims":["guaranteed returns"]}
DRAFT={"objective":"Campaign","channel":"Website","offer":"Try the workspace","cta":"Learn more","destination":"https://example.com"}

class OSFixture(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        with self.Session() as db:
            db.add_all([Organization(id="a",name="A"),Organization(id="b",name="B"),
                User(id="owner",org_id="a",email="owner@example.com",roles=["app_admin"]),
                User(id="reviewer",org_id="a",email="reviewer@example.com",roles=["app_admin"]),
                User(id="viewer",org_id="a",email="viewer@example.com",roles=["user"]),
                User(id="other",org_id="b",email="other@example.com",roles=["app_admin"])])
            db.commit()
        api=FastAPI()
        for r in (growth.router,lifecycle.router,lifecycle.public_router,delivery.router,media.router,research.router,ecosystem.router,routes.router,product.router,conversations.router,marketing_data.router,measurement.router):api.include_router(r)
        def dep():
            with self.Session() as db:yield db
        api.dependency_overrides[get_db]=dep
        self.client=TestClient(api)
        self.login()
        r=self.client.put("/api/growth/brand",json={"expected_revision":0,"brand":BRAND});self.assertEqual(r.status_code,200,r.text)

    def tearDown(self):
        self.client.close();self.engine.dispose()
    def login(self,user="owner",org="a"):
        self.client.cookies.set("session",make_session_cookie({"user_id":user,"org_id":org}))
    def draft(self,kind):
        r=self.client.post("/api/growth/drafts",json={**DRAFT,"kind":kind});self.assertEqual(r.status_code,201,r.text)
        d=r.json();r=self.client.post("/api/growth/drafts/"+d["id"]+"/review",json={"expected_revision":d["revision"],"decision":"approve"});self.assertEqual(r.status_code,200,r.text);return r.json()
    def contact(self):
        r=self.client.post("/api/lifecycle/contacts",json={"email":"lead@example.com","name":"Lead"});self.assertEqual(r.status_code,201,r.text);return r.json()
    def confirm(self,c):
        r=self.client.post("/api/lifecycle/contacts/"+c["id"]+"/consent",json={"expected_revision":c["revision"],"decision":"confirmed","evidence":"Documented permission for test email"});self.assertEqual(r.status_code,200,r.text);return r.json()

class AssistantResearchTests(OSFixture):
    def test_research_answer_permission_and_saved_evidence(self):
        with patch('app.services.crowther_search.configured',return_value=True),patch('app.services.crowther_search.call',return_value={'query':'Question','results':[{'id':'S1','url':'https://example.com','title':'Example'}],'answer':{'status':'insufficient_evidence','text':None},'meta':{'partial':True}}) as call:
            self.login('viewer','a');self.assertEqual(self.client.post('/api/research/answer',json={'query':'Question','confirm_search':True}).status_code,403)
            self.assertEqual(call.call_count,0);self.login()
            self.assertEqual(self.client.post('/api/research/answer',json={'query':'Question','confirm_search':False}).status_code,422)
            response=self.client.post('/api/research/answer',json={'query':'Question','confirm_search':True});self.assertEqual(response.status_code,201,response.text)
            record=response.json();self.assertEqual(record['report']['answer_status'],'insufficient_evidence');self.assertTrue(record['report']['partial']);self.assertEqual(call.call_args.args[1],'/v1/search')
            self.login('other','b');self.assertEqual(self.client.get('/api/research/records/'+record['id']).status_code,404)
    def test_model_commentary_requires_explicit_opt_in(self):
        from unittest.mock import AsyncMock
        with patch('app.services.assistant.endpoint',return_value=('https://model.example/v1/chat/completions','test-model','','configured_model')),patch('app.services.assistant.commentary',new_callable=AsyncMock,return_value=('Advisory','configured_model')) as model:
            r=self.client.post('/api/agent/chat',json={'prompt':'Report'});self.assertEqual(r.status_code,200,r.text);self.assertIsNone(r.json()['model_commentary']);model.assert_not_awaited()
            r=self.client.post('/api/agent/chat',json={'prompt':'Report','use_model':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['model_commentary'],'Advisory');self.assertEqual(r.json()['execution'],'not_performed');model.assert_awaited_once()

class LifecycleTests(OSFixture):
    def test_contact_table_search_counts_and_tenant_scope(self):
        first=self.confirm(self.contact())
        other=self.client.post("/api/lifecycle/contacts",json={"email":"someone@example.com","name":"Someone"}).json()
        edit={"expected_revision":first["revision"],"name":"Lead","stage":"qualified","tags":["test"]}
        self.assertEqual(self.client.put("/api/lifecycle/contacts/"+first["id"],json=edit).status_code,200)
        q=self.client.get("/api/lifecycle/contacts",params={"search":"LEAD","stage":"qualified","permission":"confirmed","limit":1}).json()
        self.assertEqual(q["total"],1);self.assertEqual(q["workspace_total"],2)
        self.assertEqual(q["counts"],{"lead":1,"qualified":1});self.assertEqual(q["items"][0]["id"],first["id"])
        self.assertEqual(self.client.get("/api/lifecycle/contacts",params={"search":"%"}).json()["total"],0)
        self.assertEqual(self.client.get("/api/lifecycle/contacts",params={"offset":1,"limit":1}).json()["total"],2)
        self.login("other","b")
        self.assertEqual(self.client.get("/api/lifecycle/contacts").json()["workspace_total"],0)
        self.assertEqual(self.client.get("/api/lifecycle/contacts/"+other["id"]).status_code,404)

    def test_publish_lead_dedupe_and_unsubscribe(self):
        draft=self.draft("landing_page")
        body={"draft_id":draft["id"],"expected_revision":draft["revision"],"privacy_url":"https://example.com/privacy"}
        with patch.object(settings,"marketing_public_pages_enabled",False):
            self.assertEqual(self.client.post("/api/lifecycle/pages",json=body).status_code,409)
        with patch.object(settings,"marketing_public_pages_enabled",True):
            r=self.client.post("/api/lifecycle/pages",json=body);self.assertEqual(r.status_code,201,r.text);p=r.json()
            with TestClient(self.client.app) as anonymous:
                response=anonymous.get(p["path"]+"?utm_source=email&utm_medium=newsletter");self.assertEqual(response.status_code,200)
                token=re.search(r'name="token" value="([^"]+)"',response.text).group(1)
                form={"token":token,"email":"lead@example.com","marketing":"yes"}
                self.assertEqual(anonymous.post(p["path"]+"/lead",data=form).status_code,200)
                self.assertEqual(anonymous.post(p["path"]+"/lead",data=form).status_code,200)
                self.assertEqual(anonymous.post(p["path"]+"/lead",data={**form,"token":"invalid"}).status_code,422)
            contacts=self.client.get("/api/lifecycle/contacts").json()["items"]
            self.assertEqual(len(contacts),1);self.assertEqual(contacts[0]["consent"],"pending")
            report=self.client.get("/api/lifecycle/pages/"+p["id"]+"/report").json()
            self.assertEqual((report["variants"][0]["renders"],report["variants"][0]["submissions"]),(1,1))
            c=self.confirm(contacts[0]);token=lifecycle_svc.unsubscribe_token("a",c["id"])
            self.client.get("/unsubscribe/"+token)
            self.assertEqual(self.client.get("/api/lifecycle/contacts").json()["items"][0]["consent"],"confirmed")
            self.client.post("/unsubscribe/"+token)
            self.assertEqual(self.client.get("/api/lifecycle/contacts").json()["items"][0]["consent"],"withdrawn")
            self.login("other","b")
            self.assertEqual(self.client.get("/api/lifecycle/pages/"+p["id"]+"/report").status_code,404)
            self.assertEqual(self.client.get("/api/lifecycle/contacts").json()["items"],[])
            self.login();self.assertEqual(self.client.post("/api/lifecycle/pages/"+p["id"]+"/state",json={"expected_revision":1,"active":False}).status_code,200)
            self.assertEqual(self.client.get(p["path"]).status_code,404)

    def test_revision_permissions_and_attribution(self):
        c=self.contact()
        self.assertEqual(self.client.post("/api/lifecycle/contacts",json={"email":"LEAD@example.com"}).status_code,409)
        edit={"expected_revision":c["revision"],"name":"Lead","stage":"qualified","tags":["demo"]}
        self.assertEqual(self.client.put("/api/lifecycle/contacts/"+c["id"],json=edit).status_code,200)
        self.assertEqual(self.client.put("/api/lifecycle/contacts/"+c["id"],json=edit).status_code,409)
        self.login("viewer")
        self.assertEqual(self.client.post("/api/lifecycle/contacts",json={"email":"x@example.com"}).status_code,403)
        self.login();now=int(time.time())
        for i,src in enumerate(("search","social")):
            payload={"contact_id":c["id"],"event_key":"event"+str(i),"source":src,"medium":"test","campaign":"launch","occurred_at":now-10+i}
            a=self.client.post("/api/lifecycle/touches",json=payload);b=self.client.post("/api/lifecycle/touches",json=payload)
            self.assertEqual(a.status_code,201,a.text);self.assertEqual(a.json(),b.json())
        self.assertEqual(self.client.post("/api/lifecycle/conversions",json={"contact_id":c["id"],"event_key":"conversion1","value_minor":101,"currency":"USD","occurred_at":now}).status_code,201)
        report=self.client.get("/api/lifecycle/attribution").json()
        self.assertEqual(report["total_by_currency"],{"USD":101})
        self.assertEqual(report["models"]["first_touch"][0]["source"],"search")
        self.assertEqual(report["models"]["last_touch"][0]["source"],"social")
        self.assertEqual(sum(r["value_minor"] for r in report["models"]["linear"]),101)

class DeliveryTests(OSFixture):
    def test_journey_dual_approval_and_revocation(self):
        draft=self.draft("email_sequence");contact=self.confirm(self.contact())
        body={"title":"Journey","draft_id":draft["id"],"draft_revision":draft["revision"],"contact_ids":[contact["id"]],
            "steps":[{"subject":"Hello","body":"Welcome","delay_hours":0},{"subject":"Follow up","body":"Thank you","delay_hours":24}]}
        r=self.client.post("/api/delivery/journeys",json=body);self.assertEqual(r.status_code,201,r.text);p=r.json()
        path="/api/delivery/plans/"+p["id"]+"/review";approval={"decision":"approve","fingerprint":p["fingerprint"]}
        with patch("app.services.delivery.gate",return_value=True),patch("app.services.delivery.smtp_ready",return_value=True):
            self.assertEqual(self.client.post(path,json=approval).status_code,403)
            self.login("reviewer");self.assertEqual(self.client.post(path,json=approval).status_code,200)
            self.assertEqual(self.client.post(path,json=approval).status_code,200)
            with self.Session() as db:
                self.assertEqual(db.query(DeliveryJob).count(),2)
                claimed=delivery_worker.claim(db,int(time.time())+1)
                self.assertIsNotNone(claimed)
                with patch("app.services.delivery.send_email",return_value={"state":"smtp_accepted"}) as send:
                    delivery_worker.execute(db,claimed);send.assert_called_once()
                    second=delivery_worker.claim(db,int(time.time())+86401)
                    c=db.get(Contact,contact["id"]);c.consent="withdrawn";db.commit()
                    delivery_worker.execute(db,second);send.assert_called_once()
                    db.expire_all();self.assertEqual(db.get(DeliveryJob,second).status,"cancelled")

    def test_missing_permission_rejected(self):
        d=self.draft("email_sequence");c=self.contact()
        r=self.client.post("/api/delivery/journeys",json={"title":"Journey","draft_id":d["id"],"draft_revision":d["revision"],"contact_ids":[c["id"]],"steps":[{"subject":"Hello","body":"Hi","delay_hours":0}]})
        self.assertEqual(r.status_code,422)

class MediaTests(OSFixture):
    def test_media_job_replay_and_tenant_scope(self):
        body={"kind":"image","prompt":"A product image","request_key":"test-media-request-123","confirm_generation":True}
        graph={"graph":{"1":{"inputs":{"text":"default"}},"2":{}},"prompt_node":"1","output_node":"2"}
        with patch("app.services.media.config",return_value=("http://model",graph)),patch("app.services.media.submit",return_value="prompt-1") as submit:
            r=self.client.post("/api/media/jobs",json=body);self.assertEqual(r.status_code,201,r.text);item=r.json()
            self.assertEqual(self.client.post("/api/media/jobs",json=body).json()["id"],item["id"]);submit.assert_called_once()
            path="/api/media/jobs/"+item["id"]
            png=b"\x89PNG\r\n\x1a\n"+b"test"
            with patch("app.services.media.result",return_value=(png,"image/png")):
                r=self.client.post(path+"/refresh",json={});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["status"],"ready")
            self.assertEqual(self.client.get(path+"/content").content,png)
            self.login("other","b");self.assertEqual(self.client.get(path+"/content").status_code,404)
            self.login();self.assertEqual(self.client.delete(path,headers={"Content-Type":"application/json"}).status_code,200)
            self.assertEqual(self.client.get(path+"/content").status_code,409)

class ResearchTests(unittest.TestCase):
    def test_crowther_answer_retains_sources_and_rejects_invalid_citations(self):
        from app.services.crowther_search import parse_answer
        data={"query":"example","results":[{"id":"S1","url":"https://example.com","title":"Example"}],"answer":{"status":"generated","text":"Example [S1].","citations":[{"id":"S1","url":"https://example.com"}],"claims":[{"citation_ids":["S1"]}]},"meta":{"partial":True}}
        result=parse_answer(data);self.assertEqual(result["answer_status"],"generated");self.assertTrue(result["partial"])
        data["answer"]["citations"][0]["url"]="https://other.example.com"
        result=parse_answer(data);self.assertIsNone(result["answer"]);self.assertEqual(result["answer_status"],"citation_validation_failed");self.assertEqual(len(result["results"]),1)

    def sample(self):
        start=date.today()-timedelta(weeks=61)
        weeks=[]
        for i in range(60):
            search=20+(i*7%31);social=15+(i*11%23)
            weeks.append({"week":(start+timedelta(weeks=i)).isoformat(),"outcome":100+2*search+3*social+(i%3),"spend":{"search":search,"social":social},"controls":{}})
        return {"title":"Test","currency":"USD","outcome_name":"Revenue","evidence_reference":"test synthetic fixture",
                "channels":[{"name":"search","adstock":0,"half_saturation":100},{"name":"social","adstock":0,"half_saturation":100}],
                "weeks":weeks,"holdout_weeks":8}

    def test_bayesian_holdout_no_leakage(self):
        data=self.sample();a=bayesian_mmm.fit(bayesian_mmm.MMMInput.model_validate(data))
        self.assertEqual((a["training_weeks"],a["holdout_weeks"]),(52,8))
        self.assertLess(a["holdout_rmse"],a["holdout_baseline_rmse"])
        for r in data["weeks"][-8:]:r["outcome"]*=2
        b=bayesian_mmm.fit(bayesian_mmm.MMMInput.model_validate(data))
        self.assertEqual(a["coefficients"],b["coefficients"]);self.assertNotEqual(a["holdout_rmse"],b["holdout_rmse"])
        self.assertTrue(all(r["predictive_95"][0]<r["predictive_95"][1] for r in a["predictions"]))

    def test_mmm_rejects_inconsistent_weeks(self):
        p=self.sample();p["weeks"][1]["week"]=p["weeks"][0]["week"]
        with self.assertRaises(ValidationError):bayesian_mmm.MMMInput.model_validate(p)

    def test_search_console_contract(self):
        now=date.today()-timedelta(days=5)
        body=research_svc.GoogleReport(source="search_console",property_id="sc-domain:example.com",access_token="test-token",start_date=now,end_date=now)
        with patch("app.services.research.pd.call",side_effect=[{"rows":[{"clicks":12}]},{"rows":[{"keys":["test","https://example.com"],"clicks":10}]}]) as call:
            report=research_svc.google_report(body)
            self.assertEqual(report["property_totals"][0]["clicks"],12)
            self.assertEqual(call.call_args_list[1].kwargs["payload"]["dimensions"],["query","page"])
        with self.assertRaises(ValidationError):
            research_svc.GoogleReport(source="ga4",property_id="bad",access_token="token",start_date=now,end_date=now)

    def test_competitor_snapshot_and_media_mime(self):
        with patch("app.services.research.ws.fetch",return_value=("https://example.com",200,25,"<title>Example</title><h1>Product</h1>")):
            r=research_svc.snapshot("https://example.com")
        self.assertEqual(r["observed"]["headings"],["Product"])
        self.assertEqual(media_svc.verified_mime(b"\x89PNG\r\n\x1a\n","image"),"image/png")
        with self.assertRaises(provider_data.ProviderError):media_svc.verified_mime(b"<html>bad</html>","image")

    def test_budget_ceilings_and_reconciliation(self):
        c=SimpleNamespace(org_id="a",provider="google_ads",currency="USD")
        before={"budget_amount":1000,"status":"PAUSED","budget_resource":"customers/1/campaignBudgets/2","currency":"USD"}
        with patch.object(settings,"marketing_ad_budget_caps",json.dumps({"a":{"google_ads":{"USD":1500}}})),patch.object(settings,"marketing_allow_campaign_resume",True):
            self.assertEqual(provider_data.validate_budget_limit(c,"resume_campaign",before),1500)
            self.assertEqual(provider_data.validate_budget_limit(c,"set_daily_budget",before,1250),1500)
            for value in (1251,1501,0):
                with self.assertRaises(provider_data.ProviderError):provider_data.validate_budget_limit(c,"set_daily_budget",before,value)
        preview={"operation":"set_daily_budget","before":before,"after_status":"PAUSED","after_budget_amount":900}
        self.assertTrue(target_matches(preview,{**before,"budget_amount":900}))
        self.assertFalse(target_matches(preview,{**before,"budget_amount":899}))

class EcosystemTests(OSFixture):
    def test_writes_not_forwarded_and_tenant_mismatch(self):
        body={"lease":"test-lease-not-real","provider_id":"google_ads","action_id":"mutate_campaigns","input":{}}
        with patch("app.api.ecosystem.pd.call") as call:
            self.assertEqual(self.client.post("/api/ecosystem/read",json=body).status_code,403);call.assert_not_called()
        with patch.object(settings,"marketing_atom_connect_url","https://connect.example.com"),patch.object(settings,"marketing_atom_connect_introspection_url","https://sso.example.com/introspect"),patch.object(settings,"marketing_atom_connect_tenancies",'{"a":"tenant-a"}'):
            with patch("app.api.ecosystem.pd.call",return_value={"user_id":"owner","organization_id":"b","tenancy_id":"tenant-b","lease_id":"1"}):
                self.assertEqual(self.client.post("/api/ecosystem/connections",json={"lease":"test-lease-not-real"}).status_code,403)
            with patch("app.api.ecosystem.pd.call",side_effect=[{"user_id":"owner","organization_id":"a","tenancy_id":"tenant-a","lease_id":"1"},{"result":{"ok":True}}]) as call:
                r=self.client.post("/api/ecosystem/read",json={**body,"action_id":"list_accessible_customers"});self.assertEqual(r.status_code,200,r.text)
                self.assertEqual(call.call_count,2)
