import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.auth import make_session_cookie
from app.core.database import Base, get_db
from app.models.user import Organization, User
from app.models.campaign import Campaign
from app.api.marketing_intelligence import router


class TestIntelligenceAPI(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        with self.Session() as db:
            db.add_all([Organization(id="tenant-a", name="A"), Organization(id="tenant-b", name="B"),
                        User(id="admin-a", org_id="tenant-a", email="a@example.com", roles=["app_admin"]),
                        User(id="viewer-a", org_id="tenant-a", email="v@example.com", roles=["user"]),
                        User(id="admin-b", org_id="tenant-b", email="b@example.com", roles=["app_admin"]),
                        Campaign(id="campaign-a", org_id="tenant-a", name="A campaign", platform="google",
                                 status="active", budget_currency="USD", impressions=1000, clicks=50, conversions=25, spend=100, revenue=50),
                        Campaign(id="campaign-b", org_id="tenant-b", name="B campaign", platform="google",
                                 status="active", budget_currency="USD", impressions=1000, clicks=40, conversions=25, spend=200, revenue=100)])
            db.commit()
        app = FastAPI()
        app.include_router(router)
        def override():
            with self.Session() as db:
                yield db
        app.dependency_overrides[get_db] = override
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def login(self, user="admin-a", org="tenant-a"):
        self.client.cookies.set("session", make_session_cookie({"user_id": user, "org_id": org}))

    def audit(self):
        return self.client.post("/api/intelligence/audits", json={"target_roas": 2})

    def test_tenant_audit_and_persistent_review(self):
        self.login()
        response = self.audit()
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        self.assertEqual([r["campaign_id"] for r in data["report"]["campaigns"]], ["campaign-a"])
        rec = data["recommendations"][0]
        self.assertEqual(rec["status"], "pending")
        url = "/api/intelligence/recommendations/" + rec["id"] + "/decision"
        approved = self.client.post(url, json={"decision": "approved"})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["execution"], "not_supported")
        self.assertEqual(approved.json()["decided_by"], "admin-a")
        self.assertEqual(self.client.post(url, json={"decision": "approved"}).status_code, 200)
        self.assertEqual(self.client.post(url, json={"decision": "dismissed"}).status_code, 409)
        items = self.client.get("/api/intelligence/recommendations").json()["items"]
        self.assertEqual(items[0]["status"], "approved")
        self.login("admin-b", "tenant-b")
        self.assertEqual(self.client.get("/api/intelligence/audits/" + data["audit_id"]).status_code, 404)
        self.assertEqual(self.client.post(url, json={"decision": "approved"}).status_code, 404)
        self.assertEqual(self.client.get("/api/intelligence/recommendations").json()["items"], [])

    def test_authentication_and_permission(self):
        self.assertEqual(self.audit().status_code, 401)
        self.login("viewer-a")
        self.assertEqual(self.audit().status_code, 403)
        self.login("admin-a", "tenant-b")
        self.assertEqual(self.audit().status_code, 403)

    def test_request_validation(self):
        self.login()
        self.assertEqual(self.client.post("/api/intelligence/audits", json={"target_cpa": 10}).status_code, 422)
        self.assertEqual(self.client.post("/api/intelligence/audits", json={"target_roas": -1}).status_code, 422)
        self.assertEqual(self.client.post("/api/intelligence/audits", json={}, headers={"Origin":"https://untrusted.example"}).status_code, 403)
