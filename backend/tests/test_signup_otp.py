from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.api import auth as auth_api


def test_signup_otp_full_flow(monkeypatch):
    sent_otps = {}
    auth_api._pending_signups.clear()

    monkeypatch.setattr(auth_api, "has_token_version_column", lambda cur: True)
    monkeypatch.setattr(auth_api, "record_audit_event", lambda **kwargs: None)
    monkeypatch.setattr(
        auth_api,
        "send_otp_email",
        lambda recipient, otp: sent_otps.__setitem__(recipient, otp),
    )

    class _FakeCursor:
        def __init__(self):
            self._row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            if "SELECT 1 FROM users" in sql:
                self._row = None
            elif "INSERT INTO users" in sql:
                self._row = {
                    "user_id": "00000000-0000-0000-0000-000000000077",
                    "email": params[0],
                    "role": "admin",
                }
            elif "to_regclass" in sql:
                self._row = {
                    "orgs": "organizations",
                    "mems": "org_memberships",
                    "subs": "subscriptions",
                }
            elif "INSERT INTO organizations" in sql:
                self._row = {
                    "org_id": "00000000-0000-0000-0000-000000000088",
                    "name": params[0],
                    "slug": params[1],
                    "plan_code": "starter",
                }
            else:
                self._row = None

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

    client = TestClient(app)

    # 1. Start signup sends OTP
    start_resp = client.post(
        "/auth/signup/start",
        json={
            "full_name": "Kanai Das",
            "org_name": "KD Group",
            "domain": "kdgroup.in",
            "email": "newfounder@kdgroup.in",
            "password": "StrongPassword123!",
        },
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["email_delivered"] is True
    otp = sent_otps["newfounder@kdgroup.in"]
    assert len(otp) == 6 and otp.isdigit()

    # 2. Wrong OTP rejected
    bad_verify = client.post(
        "/auth/signup/verify",
        json={"email": "newfounder@kdgroup.in", "code": "000000" if otp != "000000" else "111111"},
    )
    assert bad_verify.status_code == 400

    # 3. Valid OTP creates user + organization
    ok_verify = client.post(
        "/auth/signup/verify",
        json={"email": "newfounder@kdgroup.in", "code": otp},
    )
    assert ok_verify.status_code == 201
    body = ok_verify.json()
    assert body["user"]["email"] == "newfounder@kdgroup.in"
    assert body["organization"]["name"] == "KD Group"
    assert "newfounder@kdgroup.in" not in auth_api._pending_signups


def test_signup_otp_rejects_expired_code(monkeypatch):
    auth_api._pending_signups.clear()
    email = "expired@kdgroup.in"
    auth_api._pending_signups[email] = {
        "full_name": "Test User",
        "org_name": "Test Org",
        "domain": "",
        "email": email,
        "password_hash": "hash",
        "otp_hash": auth_api._hash_otp(email, "123456"),
        "expires_at": datetime.now(timezone.utc) - timedelta(minutes=1),
        "attempts": 0,
    }
    client = TestClient(app)
    resp = client.post("/auth/signup/verify", json={"email": email, "code": "123456"})
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()
