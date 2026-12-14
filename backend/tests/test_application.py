import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings


class TestApp(unittest.TestCase):
    def test_routes_and_no_duplicate_dev_login(self):
        paths = app.openapi()["paths"]
        from app.api.auth import router
        self.assertEqual(sum(getattr(route, "path", "") == "/auth/dev-login" for route in router.routes), 1)
        for path in ("/auth/dev-login", "/api/agent/chat", "/api/intelligence/audits", "/api/data/datasets", "/api/data/connections", "/api/measurement/budget-scenario"):
            self.assertIn(path, paths)

    def test_unauthenticated_and_health(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/api/data/datasets").status_code, 401)
            self.assertEqual(client.get("/api/intelligence/recommendations").status_code, 401)
            self.assertEqual(client.post("/api/agent/chat", json={"prompt":"report"}).status_code, 401)

    def test_invalid_secret_is_not_echoed(self):
        with TestClient(app) as client:
            response = client.post("/api/data/connections", json={
                "provider":"unknown", "account_id":"123", "access_token":{"raw":"secret-test-not-for-output"},
                "attribution":"test"})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("secret-test-not-for-output", response.text)
