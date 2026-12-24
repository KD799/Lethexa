from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user, require_admin
from app.api import sources as sources_api


def test_fernet_encrypt_decrypt_round_trip():
    secret = "super-secret-ro-password"
    enc = sources_api.encrypt_secret(secret)
    assert enc != secret
    assert sources_api.decrypt_secret(enc) == secret


def test_sources_require_auth():
    client = TestClient(app)
    assert client.get("/sources/").status_code == 401
    assert client.post("/sources/", json={"name": "DB"}).status_code == 401


def test_create_and_test_source_hides_password(monkeypatch):
    stored = {}
    monkeypatch.setattr(sources_api, "record_audit_event", lambda **kwargs: None)
    monkeypatch.setattr(
        sources_api,
        "probe_postgres_read_only",
        lambda **kwargs: {
            "connected": True,
            "transaction_read_only": True,
            "write_probe_blocked": True,
            "read_only_verified": True,
            "pgvector_available": False,
            "message": "Connection verified: read-only enforced.",
        },
    )

    class _FakeCursor:
        def __init__(self):
            self._row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            if "to_regclass" in sql:
                self._row = {"tbl": "data_sources"}
            elif "INSERT INTO data_sources" in sql:
                sid = "00000000-0000-0000-0000-000000000099"
                stored[sid] = {
                    "source_id": sid,
                    "name": params[0],
                    "source_type": params[1],
                    "host": params[2],
                    "port": params[3],
                    "db_name": params[4],
                    "ro_username": params[5],
                    "ro_password_enc": params[6],
                    "read_only_verified": False,
                    "pgvector_available": False,
                    "created_at": "2026-12-19T00:00:00+00:00",
                }
                self._row = {k: v for k, v in stored[sid].items() if k != "ro_password_enc"}
            elif "SELECT source_id::text" in sql and "WHERE source_id" in sql:
                self._row = stored.get(params[0])
            elif "UPDATE data_sources" in sql:
                s = stored[params[3]]
                s["read_only_verified"] = params[0]
                s["pgvector_available"] = params[1]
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

    monkeypatch.setattr(sources_api, "get_app_connection", lambda: _FakeConn())
    admin_user = {"email": "admin@lethexa.local", "role": "admin", "org_role": "ADMIN", "is_active": True}
    app.dependency_overrides[require_admin] = lambda: admin_user
    app.dependency_overrides[get_current_user] = lambda: admin_user
    client = TestClient(app)
    try:
        create_resp = client.post(
            "/sources/",
            json={
                "name": "Local Source DB",
                "source_type": "POSTGRES",
                "host": "127.0.0.1",
                "port": 5432,
                "db_name": "lethexa_source",
                "ro_username": "lethexa_reader",
                "ro_password": "my-secret-password",
            },
        )
        assert create_resp.status_code == 201
        body = create_resp.json()
        assert "ro_password" not in str(body)
        assert "my-secret-password" not in str(body)

        sid = body["source"]["source_id"]
        test_resp = client.post(f"/sources/{sid}/test-connection")
        assert test_resp.status_code == 200
        assert test_resp.json()["read_only_verified"] is True
    finally:
        app.dependency_overrides.clear()
