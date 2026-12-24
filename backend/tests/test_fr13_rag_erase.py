from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user
from app.api import rag as rag_api


def _override_user(role: str, org_role: str):
    return lambda: {
        "user_id": "00000000-0000-0000-0000-000000000001",
        "email": f"{org_role.lower()}@example.com",
        "role": role,
        "org_role": org_role,
        "org_id": "00000000-0000-0000-0000-000000000010",
    }


def test_rag_erase_rbac_and_confirm_gate():
    client = TestClient(app)

    app.dependency_overrides[get_current_user] = _override_user("user", "OPERATOR")
    try:
        res = client.post(
            "/rag/erase",
            json={"customer_id": 1, "subject_token": "arjun@example.net", "confirm_erase": True},
        )
        assert res.status_code == 403
    finally:
        app.dependency_overrides.clear()

    app.dependency_overrides[get_current_user] = _override_user("user", "REVIEWER")
    try:
        res = client.post(
            "/rag/erase",
            json={"customer_id": 1, "subject_token": "arjun@example.net", "confirm_erase": False},
        )
        assert res.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_rag_erase_commits_and_verifies_zero_hits(monkeypatch):
    audits = []

    class _FakeCur:
        rowcount = 1

        def execute(self, sql, params=None):
            pass

        def close(self):
            pass

    class _FakeConn:
        autocommit = False

        def __init__(self):
            self.committed = False
            self.rolled_back = False
            self.closed = False

        def cursor(self):
            return _FakeCur()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    fake_conn = _FakeConn()
    monkeypatch.setattr(rag_api, "_connect_executor_for_source", lambda *args: fake_conn)
    monkeypatch.setattr(
        rag_api,
        "delete_customer_vectors",
        lambda cur, cid: {"rag_embeddings_deleted": 1, "rag_chunks_deleted": 1},
    )
    monkeypatch.setattr(
        rag_api,
        "run_rag_canary_probe",
        lambda conn, **kw: {
            "probe_timestamp": "2026-12-21T00:00:00+00:00",
            "customer_id": kw["customer_id"],
            "query_vector_hash": "a" * 64,
            "metadata_hits": 0,
            "chunk_hits": 0,
            "knn_hits": 0,
            "max_similarity": 0.0,
            "verified_erased": True,
            "disclaimer": "Retrieval-based verification only.",
        },
    )
    monkeypatch.setattr(rag_api, "record_audit_event", lambda **kw: audits.append(kw))

    app.dependency_overrides[get_current_user] = _override_user("admin", "ADMIN")
    try:
        client = TestClient(app)
        res = client.post(
            "/rag/erase",
            json={"customer_id": 1, "subject_token": "arjun@example.net", "confirm_erase": True},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "erased_and_verified"
        assert body["deleted"]["rag_embeddings_deleted"] == 1
        assert body["probe"]["verified_erased"] is True
        assert fake_conn.committed is True
        assert fake_conn.rolled_back is False
        assert fake_conn.closed is True
        actions = {a["action"] for a in audits}
        assert "RAG_VECTORS_ERASED" in actions
        assert "RAG_CANARY_PROBE_COMPLETED" in actions
    finally:
        app.dependency_overrides.clear()


def test_rag_erase_rolls_back_on_error(monkeypatch):
    class _FakeCur:
        def close(self):
            pass

    class _FakeConn:
        autocommit = False

        def __init__(self):
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return _FakeCur()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            pass

    fake_conn = _FakeConn()
    monkeypatch.setattr(rag_api, "_connect_executor_for_source", lambda *args: fake_conn)

    def _boom(cur, cid):
        raise RuntimeError("Simulated pgvector delete error")

    monkeypatch.setattr(rag_api, "delete_customer_vectors", _boom)

    app.dependency_overrides[get_current_user] = _override_user("admin", "ADMIN")
    try:
        client = TestClient(app)
        res = client.post(
            "/rag/erase",
            json={"customer_id": 1, "subject_token": "arjun@example.net", "confirm_erase": True},
        )
        assert res.status_code == 503
        assert fake_conn.committed is False
        assert fake_conn.rolled_back is True
    finally:
        app.dependency_overrides.clear()
