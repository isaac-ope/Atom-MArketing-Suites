import unittest
from datetime import date,timedelta
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.auth import make_session_cookie
from app.core.config import settings
from app.core.database import Base,get_db
from app.models.user import Organization,User
from app.models.marketing_data import DataConnection,MarketingDataset
from app.api.execution import router
from app.services.provider_data import ProviderError


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        self.prior=settings.allow_campaign_pause
        settings.allow_campaign_pause=False
        with self.Session() as db:
            db.add_all([Organization(id="org-a",name="A"),Organization(id="org-b",name="B"),
                User(id="owner",org_id="org-a",email="o@example.com",roles=["app_admin"]),
                User(id="reviewer",org_id="org-a",email="r@example.com",roles=["app_admin"]),
                User(id="viewer",org_id="org-a",email="v@example.com",roles=["user"]),
                User(id="other",org_id="org-b",email="b@example.com",roles=["app_admin"]),
                DataConnection(id="conn",org_id="org-a",provider="google_ads",account_id="123",
                    account_name="A",currency="USD",attribution="reported",secret="mock-ciphertext",
                    configuration={},enabled=True,created_by="owner"),
                MarketingDataset(id="dataset",org_id="org-a",connection_id="conn",provider="google_ads",account_id="123",
                    currency="USD",attribution="reported",start_date=(date.today()-timedelta(days=10)).isoformat(),
                    end_date=(date.today()-timedelta(days=2)).isoformat(),source="provider_api",fingerprint="a"*64,
                    payload={"rows":[{"campaign_id":"999"}]},created_by="owner")])
            db.commit()
        app=FastAPI();app.include_router(router)
        def dependency():
            with self.Session() as db:
                yield db
        app.dependency_overrides[get_db]=dependency
        self.client=TestClient(app)

    def tearDown(self):
        settings.allow_campaign_pause=self.prior
        self.client.close();self.engine.dispose()

    def login(self,user="owner",org="org-a"):
        self.client.cookies.set("session",make_session_cookie({"user_id":user,"org_id":org}))

    def set_policy(self,revision=0,enabled=True):
        return self.client.post("/api/execution/policy",json={"enabled":enabled,"expected_revision":revision})

    def proposal(self,key="request-001"):
        self.login()
        if self.client.get("/api/execution/policy").json()["revision"]==0:
            self.assertEqual(self.set_policy().status_code,200)
        with patch("app.api.execution.provider_data.campaign_observation",return_value={
            "campaign_id":"999","name":"Campaign","status":"ENABLED","account_id":"123","provider":"google_ads"}):
            response=self.client.post("/api/execution/intents",json={"dataset_id":"dataset",
                "campaign_id":"999","request_key":key,"reason":"Review campaign delivery"})
        self.assertEqual(response.status_code,201,response.text)
        return response.json()

    def approve(self,item,user="reviewer"):
        self.login(user)
        return self.client.post("/api/execution/intents/"+item["id"]+"/review",json={
            "decision":"approve","preview_fingerprint":item["preview_fingerprint"]})

    def execute(self,item):
        return self.client.post("/api/execution/intents/"+item["id"]+"/execute",json={
            "confirm":"pause_campaign","preview_fingerprint":item["preview_fingerprint"]})

    def test_permission_tenant_and_global_gate(self):
        item=self.proposal()
        self.assertEqual(self.approve(item,"owner").status_code,403)
        self.assertEqual(self.approve(item,"viewer").status_code,403)
        self.login("other","org-b")
        self.assertEqual(self.client.get("/api/execution/intents").json()["items"],[])
        self.assertEqual(self.approve(item).status_code,200)
        with patch("app.api.execution.provider_data.dispatch_pause") as dispatch:
            self.assertEqual(self.execute(item).status_code,409)
            dispatch.assert_not_called()

    def test_preview_idempotency_and_policy_change(self):
        a=self.proposal();b=self.proposal()
        self.assertEqual(a["id"],b["id"])
        self.assertEqual(self.approve(a).status_code,200)
        self.login()
        self.assertEqual(self.set_policy(1,False).status_code,200)
        self.login("reviewer")
        settings.allow_campaign_pause=True
        with patch("app.api.execution.provider_data.dispatch_pause") as dispatch:
            self.assertEqual(self.execute(a).status_code,409)
            dispatch.assert_not_called()

    def test_exactly_one_dispatch_and_verification(self):
        item=self.proposal()
        self.assertEqual(self.approve(item).status_code,200)
        settings.allow_campaign_pause=True
        with patch("app.api.execution.provider_data.validate_pause",return_value="validated"),patch(
            "app.api.execution.provider_data.dispatch_pause",return_value={"request_id":"mock"}) as dispatch,patch(
            "app.api.execution.provider_data.campaign_observation",return_value={"status":"PAUSED"}):
            first=self.execute(item)
            self.assertEqual(first.status_code,200,first.text)
            self.assertEqual(first.json()["status"],"verified")
            second=self.execute(item)
            self.assertEqual(second.json()["status"],"verified")
            dispatch.assert_called_once()
        self.assertIsNone(self.client.get("/api/execution/policy").json()["active_intent"])

    def test_uncertain_execution_no_retry_and_reconcile(self):
        item=self.proposal()
        self.assertEqual(self.approve(item).status_code,200)
        settings.allow_campaign_pause=True
        with patch("app.api.execution.provider_data.validate_pause",return_value="validated"),patch(
            "app.api.execution.provider_data.dispatch_pause",side_effect=ProviderError("ambiguous")) as dispatch:
            first=self.execute(item)
            self.assertEqual(first.status_code,200,first.text)
            self.assertEqual(first.json()["status"],"reconciliation_required")
            self.assertEqual(self.execute(item).json()["status"],"reconciliation_required")
            dispatch.assert_called_once()
        self.assertEqual(self.client.get("/api/execution/policy").json()["active_intent"],item["id"])
        with patch("app.api.execution.provider_data.campaign_observation",return_value={"status":"PAUSED"}):
            response=self.client.post("/api/execution/intents/"+item["id"]+"/reconcile",json={})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["status"],"reconciled_paused")
        self.assertIsNone(self.client.get("/api/execution/policy").json()["active_intent"])
