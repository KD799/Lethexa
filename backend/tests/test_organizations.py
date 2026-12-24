from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user
from app.api import organizations as org_api


def test_list_plans_returns_all_tiers_and_rbac_matrix():
    client = TestClient(app)
    resp = client.get("/organizations/plans")
    assert resp.status_code == 200
    body = resp.json()
    codes = [p["plan_code"] for p in body["plans"]]
    assert codes == ["starter", "growth", "enterprise"]
    assert "ADMIN" in body["role_permissions"]
    assert "REVIEWER" in body["role_permissions"]
    assert "OPERATOR" in body["role_permissions"]
    assert "VIEWER" in body["role_permissions"]


def test_subscribe_and_rbac_require_admin():
    client = TestClient(app)
    assert client.post("/organizations/subscribe", json={"plan_code": "growth"}).status_code == 401
    assert client.post("/organizations/members", json={"email": "m@ex.com", "password": "Password123!", "role": "VIEWER"}).status_code == 401

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "u-viewer",
        "email": "viewer@example.com",
        "role": "user",
        "is_active": True,
    }
    try:
        resp = client.post("/organizations/subscribe", json={"plan_code": "growth"})
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_onboard_organization_creates_org_admin_and_token(monkeypatch):
    monkeypatch.setattr(org_api, "record_audit_event", lambda **kwargs: None)
    monkeypatch.setattr(org_api, "has_token_version_column", lambda cur: True)

    class _FakeCursor:
        def __init__(self):
            self._last_row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            if "to_regclass" in sql:
                self._last_row = {"orgs": "organizations", "subs": "subscriptions", "mems": "org_memberships"}
            elif "INSERT INTO organizations" in sql:
                self._last_row = {
                    "org_id": "00000000-0000-0000-0000-000000000010",
                    "name": params[0],
                    "slug": params[1],
                    "domain": params[2],
                    "region": params[3],
                    "plan_code": "starter",
                    "subscription_status": "trial",
                    "credits_allocated": 1000,
                    "credits_used": 0,
                }
            elif "INSERT INTO users" in sql:
                self._last_row = {
                    "user_id": "00000000-0000-0000-0000-000000000020",
                    "email": params[0],
                    "role": "admin",
                    "token_version": 1,
                }
            elif "INSERT INTO subscriptions" in sql:
                self._last_row = {
                    "subscription_id": "00000000-0000-0000-0000-000000000030",
                    "plan_code": "starter",
                    "billing_cycle": "monthly",
                    "price_inr": 0,
                    "status": "trial",
                    "payment_ref": params[1],
                    "renews_at": "2027-01-18T00:00:00+00:00",
                }
            else:
                self._last_row = None

        def fetchone(self):
            return self._last_row

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def cursor(self):
            return _FakeCursor()

        def commit(self):
            pass

    monkeypatch.setattr(org_api, "get_app_connection", lambda: _FakeConn())

    client = TestClient(app)
    resp = client.post(
        "/organizations/onboard",
        json={
            "org_name": "Acme Fintech Pvt Ltd",
            "domain": "acmefintech.in",
            "admin_email": "dpo@acmefintech.in",
            "admin_password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["organization"]["name"] == "Acme Fintech Pvt Ltd"
    assert body["admin"]["role"] == "ADMIN"
    assert body["subscription"]["plan_code"] == "starter"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 10
