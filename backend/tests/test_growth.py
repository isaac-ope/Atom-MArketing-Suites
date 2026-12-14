import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from pydantic import ValidationError
from app.core.auth import make_session_cookie
from app.core.database import Base,get_db
from app.core.config import settings
from app.models.user import User,Organization
from app.api.growth import router
from app.services import growth,visibility


BRAND={"name":"Example","product":"Example workspace","audience":"Small organisations",
       "positioning":"Manage campaigns in one place.","benefits":["Own your data","Export your work"],
       "tone":"Plain English","website":"https://example.com/","prohibited_claims":["guaranteed returns"]}
DRAFT={"kind":"landing_page","objective":"Introduce workspace","channel":"Website",
       "offer":"Download a demo.","cta":"Learn more","destination":"https://example.com/"}


def study_data():
    base={"engine":"Example engine","model":"example-v1","locale":"en-NG","surface":"consumer",
          "observed_at":(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()}
    return {"title":"Discovery study","brand":{"name":"Atom","domains":["example.com"]},
            "competitors":[{"name":"Ryze","domains":["example.net"]}],
            "prompts":[{"id":"p1","text":"Which marketing tools exist?","intent":"discovery"},
                       {"id":"p2","text":"What is Atom?","intent":"brand"}],
            "observations":[{**base,"prompt_id":"p1","sample":1,"status":"answered","answer":"Atom and Ryze. Atomic is a different word.","citations":["https://sub.example.com/a","https://notexample.com","https://sub.example.com/b"]},
                            {**base,"prompt_id":"p1","sample":2,"status":"answered","answer":"Atomic ideas.","citations":None},
                            {**base,"prompt_id":"p1","sample":3,"status":"failed"},
                            {**base,"prompt_id":"p2","sample":1,"status":"answered","answer":"Atom.","citations":[]},
                            {**base,"prompt_id":"p1","sample":1,"surface":"model_api","status":"answered","answer":"Ryze.","citations":None}]}


class GrowthUnitTests(unittest.TestCase):
    def test_templates_are_grounded(self):
        brand=growth.Brand.model_validate(BRAND)
        for kind in ("ad_copy","social_post","email_sequence","landing_page","seo_brief","launch_plan"):
            content=growth.template_draft(brand,growth.DraftRequest.model_validate({**DRAFT,"kind":kind}))
            self.assertIn("Example workspace",content.headline)
            self.assertEqual(content.destination,DRAFT["destination"])
            self.assertTrue(content.sections)
        with self.assertRaises(ValueError):
            growth.template_draft(brand,growth.DraftRequest.model_validate({**DRAFT,"offer":"guaranteed returns"}))

    def test_utm_preserves_query_and_replaces_old_tags(self):
        req=growth.LinkRequest(destination="https://example.com/path?ref=42&utm_source=old#section",
            source="newsletter",medium="email",campaign="growth & test")
        link=urlsplit(growth.tracking_url(req))
        self.assertEqual(link.fragment,"section")
        self.assertEqual(parse_qs(link.query),{"ref":["42"],"utm_source":["newsletter"],"utm_medium":["email"],"utm_campaign":["growth & test"]})
        for url in ("javascript:alert(1)","https://user:password@example.com","https://example.com\\@evil.test"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                growth.http_url(url)

    def test_export_escapes_untrusted_html(self):
        content=growth.DraftContent(title="<script>alert(1)</script>",headline="<img src=x onerror=alert(1)>",
            summary="Test",sections=[{"label":"<b>","text":"<iframe></iframe>"}],
            cta="Click",destination="https://example.com/?x=1&y=2")
        html=growth.render_landing(content)
        self.assertNotIn("<script>alert",html)
        self.assertNotIn("<img src=",html)
        self.assertIn("&lt;script&gt;",html)
        self.assertIn("x=1&amp;y=2",html)
        self.assertIn("Content-Security-Policy",html)

    def test_visibility_counts_are_separated_and_missing_is_unknown(self):
        report=visibility.analyze(visibility.Study.model_validate(study_data()))
        self.assertEqual(len(report["groups"]),3)
        g=next(x for x in report["groups"] if x["surface"]=="consumer" and x["intent"]=="discovery")
        self.assertEqual((g["attempted"],g["answered"],g["citation_observed"]),(3,2,1))
        a=g["entities"][0]
        self.assertEqual((a["mentioned_responses"],a["mention_rate"],a["citation_rate"]),(1,.5,1))
        self.assertEqual(a["tracked_mention_share"],.5)
        model=next(x for x in report["groups"] if x["surface"]=="model_api")
        self.assertIsNone(model["entities"][0]["citation_rate"])
        self.assertEqual(len(g["citation_domains"]),2)

    def test_visibility_rejects_duplicate_and_conflicting_entities(self):
        data=study_data();data["observations"].append(data["observations"][0])
        with self.assertRaises(ValidationError):visibility.Study.model_validate(data)
        data=study_data();data["competitors"][0]["domains"]=["sub.example.com"]
        with self.assertRaises(ValidationError):visibility.Study.model_validate(data)
        data=study_data();data["observations"][0]["citations"]=["javascript:alert(1)"]
        with self.assertRaises(ValidationError):visibility.Study.model_validate(data)

    def test_model_disabled_fails_closed(self):
        with patch.object(settings,"marketing_model_brand_context",False):
            with self.assertRaises(growth.ModelUnavailable):
                growth.model_draft(growth.Brand.model_validate(BRAND),growth.DraftRequest.model_validate(DRAFT))


class GrowthAPITests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        with self.Session() as db:
            db.add_all([Organization(id="a",name="A"),Organization(id="b",name="B"),
                        User(id="admin-a",org_id="a",email="a@example.com",roles=["app_admin"]),
                        User(id="viewer-a",org_id="a",email="viewer@example.com",roles=["user"]),
                        User(id="admin-b",org_id="b",email="b@example.com",roles=["app_admin"])])
            db.commit()
        app=FastAPI();app.include_router(router)
        def dep():
            with self.Session() as db:yield db
        app.dependency_overrides[get_db]=dep
        self.client=TestClient(app)

    def tearDown(self):
        self.client.close();self.engine.dispose()

    def login(self,user="admin-a",org="a"):
        self.client.cookies.set("session",make_session_cookie({"user_id":user,"org_id":org}))

    def test_brand_and_draft_revision_and_isolation(self):
        self.login()
        brand=self.client.put("/api/growth/brand",json={"expected_revision":0,"brand":BRAND})
        self.assertEqual(brand.status_code,200,brand.text)
        self.assertEqual(self.client.put("/api/growth/brand",json={"expected_revision":0,"brand":BRAND}).status_code,409)
        res=self.client.post("/api/growth/drafts",json=DRAFT)
        self.assertEqual(res.status_code,201,res.text)
        item=res.json()
        path="/api/growth/drafts/"+item["id"]
        export=self.client.get(path+"/landing")
        self.assertEqual(export.status_code,200)
        self.assertIn("attachment",export.headers["content-disposition"])
        review=self.client.post(path+"/review",json={"expected_revision":1,"decision":"approve"})
        self.assertEqual(review.status_code,200,review.text)
        self.assertEqual(review.json()["status"],"approved")
        edit=self.client.put(path,json={"expected_revision":2,"content":item["content"]})
        self.assertEqual(edit.status_code,200,edit.text)
        self.assertEqual(edit.json()["status"],"draft")
        self.assertEqual(self.client.put(path,json={"expected_revision":2,"content":item["content"]}).status_code,409)
        self.assertEqual(len(self.client.get(path+"/revisions").json()["items"]),3)
        self.login("admin-b","b")
        self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.get(path+"/landing").status_code,404)
        self.assertIsNone(self.client.get("/api/growth/brand").json()["brand"])
        self.login("viewer-a")
        self.assertEqual(self.client.post("/api/growth/drafts",json=DRAFT).status_code,403)

    def test_observations_deduplicate_and_tenant_scope(self):
        self.login()
        payload=study_data()
        a=self.client.post("/api/growth/visibility/studies",json=payload)
        self.assertEqual(a.status_code,201,a.text)
        b=self.client.post("/api/growth/visibility/studies",json=payload)
        self.assertEqual(a.json()["id"],b.json()["id"])
        path="/api/growth/visibility/studies/"+a.json()["id"]
        self.assertEqual(self.client.get(path+"?include_evidence=true").json()["evidence"]["title"],payload["title"])
        self.login("admin-b","b")
        self.assertEqual(self.client.get(path).status_code,404)


class ModelProbeTests(GrowthAPITests):
    def test_explicit_probe_records_answer_and_replay_is_idempotent(self):
        from app.services.visibility import ProbeRequest
        self.login()
        body={"title":"Configured model check","brand":{"name":"Atom"},"competitors":[{"name":"Ryze"}],
              "prompt":{"id":"p1","text":"Which marketing tools are available?","intent":"discovery"},
              "locale":"en-NG","request_key":"test-probe-123456","confirm_model_call":True}
        with patch.object(settings,"marketing_visibility_probes_enabled",False):
            self.assertEqual(self.client.post("/api/growth/visibility/probes",json=body).status_code,503)
        with patch.object(settings,"marketing_visibility_probes_enabled",True),patch.object(settings,"marketing_model_base_url","http://model:8000/v1"),patch.object(settings,"marketing_model_name","test-model"):
            study=ProbeRequest.model_validate(body).study("test-model","answered","Atom and Ryze.")
            with patch("app.services.visibility.collect_model_answer",return_value=study) as call:
                first=self.client.post("/api/growth/visibility/probes",json=body)
                self.assertEqual(first.status_code,201,first.text)
                second=self.client.post("/api/growth/visibility/probes",json=body)
                self.assertEqual(first.json(),second.json())
                self.assertEqual(call.call_count,1)
            report=self.client.get("/api/growth/visibility/studies/"+first.json()["study_id"]).json()
            self.assertEqual(report["study"]["source"],"server_model_observation")
            self.assertEqual(report["report"]["groups"][0]["surface"],"model_api")
            self.assertIsNone(report["report"]["groups"][0]["entities"][0]["citation_rate"])
            self.login("admin-b","b")
            self.assertEqual(self.client.get("/api/growth/visibility/studies/"+first.json()["study_id"]).status_code,404)
