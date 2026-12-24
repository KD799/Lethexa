from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user, require_roles, require_admin, hash_password
from app.api import auth as auth_api, organizations as org_api


def test_require_roles_enforces_matrix():
    mini = FastAPI()

    @mini.get("/approve")
    def approve(user=Depends(require_roles("ADMIN", "REVIEWER"))):
        return {"ok": True, "role": user["org_role"]}

    @mini.get("/billing")
    def billing(user=Depends(require_roles("ADMIN"))):
        return {"ok": True}

    client = TestClient(mini)

    for role, expected_approve, expected_billing in [
        ("ADMIN", 200, 200),
        ("REVIEWER", 200, 403),
        ("OPERATOR", 403, 403),
        ("VIEWER", 403, 403),
    ]:
        mini.dependency_overrides[get_current_user] = lambda r=role: {
            "user_id": f"u-{r}",
            "email": f"{r.lower()}@org.in",
            "role": "admin" if r == "ADMIN" else "user",
            "org_role": r,
            "is_active": True,
        }
        assert client.get("/approve").status_code == expected_approve
        assert client.get("/billing").status_code == expected_billing
    mini.dependency_overrides.clear()


def test_change_password_revokes_old_token_version(monkeypatch):
    stored = {
        "password_hash": hash_password("OldPassword123!"),
        "token_version": 1,
    }
    monkeypatch.setattr(auth_api, "has_token_version_column", lambda cur: True)
    monkeypatch.setattr(auth_api, "record_audit_event", lambda **kwargs: None)

    class _FakeCursor:
        def __init__(self):
            self._row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            if "SELECT password_hash" in sql:
                self._row = {"password_hash": stored["password_hash"]}
            elif "UPDATE users" in sql:
                stored["password_hash"] = params[0]
                stored["token_version"] += 1
                self._row = {"token_version": stored["token_version"]}

        def fetchone(self):
            return self._row

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def cursor(self):
            return _FakeCursor()

        def commit(self):
            pass

    monkeypatch.setattr(auth_api, "get_app_connection", lambda: _FakeConn())
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "00000000-0000-0000-0000-000000000050",
        "email": "admin@org.in",
        "role": "admin",
        "org_role": "ADMIN",
        "is_active": True,
    }
    client = TestClient(app)
    try:
        bad = client.post(
            "/auth/change-password",
            json={"current_password": "WrongPassword", "new_password": "NewPassword123!"},
        )
        assert bad.status_code == 400

        ok = client.post(
            "/auth/change-password",
            json={"current_password": "OldPassword123!", "new_password": "NewPassword123!"},
        )
        assert ok.status_code == 200
        assert stored["token_version"] == 2
        assert isinstance(ok.json().get("access_token"), str)
    finally:
        app.dependency_overrides.clear()


def test_suspend_member_prevents_self_suspend(monkeypatch):
    app.dependency_overrides[require_admin] = lambda: {
        "user_id": "00000000-0000-0000-0000-000000000001",
        "email": "admin@org.in",
        "role": "admin",
        "org_role": "ADMIN",
    }
    client = TestClient(app)
    try:
        resp = client.patch(
            "/organizations/members/00000000-0000-0000-0000-000000000001/status",
            json={"is_active": False},
        )
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.clear()
