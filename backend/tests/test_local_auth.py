import unittest
from unittest.mock import patch
from fastapi import FastAPI, Request, Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from app.core.database import Base,get_db
from app.core.config import settings
from app.core.local_auth import hash_password,allow_login,valid_session
from app.core.auth import make_session_cookie,read_session_cookie
from app.models.user import User,Organization
from app.models.local_auth import LocalCredential
from app.api.local_auth import router
from app.api.auth import router as auth_router
from app.api.marketing_intelligence import current_member

class LocalAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password="test-only-long-passphrase-2026"
        cls.hashed=hash_password(cls.password)

    def setUp(self):
        self.mode=patch.object(settings,"auth_mode","local")
        self.debug=patch.object(settings,"debug",True)
        self.mode.start();self.debug.start()
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session=sessionmaker(bind=self.engine,expire_on_commit=False)
        with self.Session() as db:
            db.add(Organization(id="org-local",name="Local"))
            db.add(User(id="user-local",email="admin@example.com",name="Admin",org_id="org-local",roles=["app_admin"]))
            db.commit()
            db.add(LocalCredential(user_id="user-local",email_key="admin@example.com",password_hash=self.hashed,enabled=True,updated_at=1))
            db.commit()
        app=FastAPI()
        app.include_router(router)
        app.include_router(auth_router)
        def session():
            with self.Session() as db:yield db
        app.dependency_overrides[get_db]=session
        @app.get("/protected")
        def protected(request:Request,db:Session=Depends(get_db)):
            return {"id":current_member(request,db).id}
        self.client=TestClient(app)

    def tearDown(self):
        self.client.close();self.engine.dispose();self.mode.stop();self.debug.stop()

    def login(self):
        return self.client.post("/auth/local-login",json={"email":"ADMIN@example.com","password":self.password})

    def test_login_and_logout_revokes_copied_session(self):
        self.assertEqual(self.login().status_code,200)
        cookie=self.client.cookies.get("session")
        self.assertEqual(self.client.get("/protected").status_code,200)
        self.assertEqual(self.client.post("/auth/logout",json={}).status_code,200)
        self.client.cookies.set("session",cookie)
        self.assertEqual(self.client.get("/protected").status_code,401)

    def test_reset_invalidates_existing_session(self):
        self.assertEqual(self.login().status_code,200)
        with self.Session() as db:
            c=db.get(LocalCredential,"user-local")
            c.password_hash=hash_password("another-test-only-long-password");db.commit()
        self.assertEqual(self.client.get("/protected").status_code,401)

    def test_sso_claim_without_local_session_rejected(self):
        self.client.cookies.set("session",make_session_cookie({"user_id":"user-local","org_id":"org-local"}))
        self.assertEqual(self.client.get("/protected").status_code,401)

    def test_rate_limit(self):
        with self.Session() as db:
            for i in range(5): self.assertTrue(allow_login(db,"admin@example.com",1000))
            self.assertFalse(allow_login(db,"admin@example.com",1000))
            self.assertTrue(allow_login(db,"another@example.com",1000))

    def test_untrusted_origin(self):
        response=self.client.post("/auth/local-login",headers={"Origin":"https://untrusted.example"},json={"email":"admin@example.com","password":self.password})
        self.assertEqual(response.status_code,403)
