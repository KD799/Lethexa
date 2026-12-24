from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user
from app.api import deletion as deletion_api
from app.services import deletion_execution as exec_svc


def _override_user(role: str, org_role: str):
    return lambda: {
        "user_id": "00000000-0000-0000-0000-000000000001",
        "email": f"{org_role.lower()}@example.com",
        "role": role,
        "org_role": org_role,
        "org_id": "00000000-0000-0000-0000-000000000010",
    }


def _seed_valid_gates(monkeypatch, *, existing_execution=None):
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_request",
        lambda rid: {
            "request_id": rid,
            "email": "subject@example.net",
            "status": "approved",
            "request_data": {"request_type": "deletion"},
        },
    )
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_verification",
        lambda rid: {"status": "verified"},
    )
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_approval",
        lambda rid: {
            "decision": "approved",
            "reviewer_role": "REVIEWER",
            "reviewer_id": "independent.reviewer@example.com",
            "approval_data": {},
        },
    )
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_plan",
        lambda rid: {
            "status": "preview",
            "plan_data": {
                "dry_run": True,
                "records": [
                    {
                        "table": "payments",
                        "record_reference": {"payment_id": 10},
                        "deletion_order": 1,
                        "proposed_action": "MASK_ANONYMIZE",
                    },
                    {
                        "table": "customers",
                        "record_reference": {"customer_id": 1},
                        "deletion_order": 2,
                        "proposed_action": "HARD_DELETE",
                    },
                ],
            },
        },
    )
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_execution",
        lambda rid: existing_execution,
    )


def test_execute_permanent_requires_confirm_and_reviewer_role():
    client = TestClient(app)

    # OPERATOR cannot trigger permanent deletion
    app.dependency_overrides[get_current_user] = _override_user("user", "OPERATOR")
    try:
        res = client.post("/deletion/req-1/execute-permanent?confirm_permanent=true")
        assert res.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # ADMIN/REVIEWER must explicitly pass confirm_permanent=true
    app.dependency_overrides[get_current_user] = _override_user("user", "REVIEWER")
    try:
        res = client.post("/deletion/req-1/execute-permanent?confirm_permanent=false")
        assert res.status_code == 400
        assert "confirm_permanent=true" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_execute_permanent_blocks_without_prior_dry_run(monkeypatch):
    _seed_valid_gates(monkeypatch, existing_execution=None)
    result, error = exec_svc.execute_deletion("req-1", dry_run=False)
    assert result is None
    assert "dry-run" in error.lower()


def test_execute_permanent_atomic_rollback_on_mid_tx_error(monkeypatch):
    """PRD §7.1 Chaos test: forced failure on 2nd statement triggers full rollback."""
    _seed_valid_gates(monkeypatch, existing_execution={"status": "dry_run_rolled_back"})

    saved_calls = []
    monkeypatch.setattr(
        exec_svc,
        "save_execution_once",
        lambda rid, rec: saved_calls.append((rid, rec)) or True,
    )

    class _ChaosCursor:
        def __init__(self):
            self.calls = 0
            self.rowcount = 1

        def execute(self, query, params=None):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("Simulated mid-transaction FK/network failure")

        def fetchone(self):
            return None

        def close(self):
            pass

    class _ChaosConn:
        def __init__(self):
            self.committed = False
            self.rolled_back = 0
            self.closed = False

        def cursor(self):
            return _ChaosCursor()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back += 1

        def close(self):
            self.closed = True

    fake_conn = _ChaosConn()
    monkeypatch.setattr(exec_svc, "connect_executor", lambda: fake_conn)

    result, error = exec_svc.execute_deletion("req-1", dry_run=False)
    assert result is None
    assert "Simulated mid-transaction" in error
    assert fake_conn.committed is False
    assert fake_conn.rolled_back >= 1
    assert fake_conn.closed is True
    assert saved_calls == []


def test_execute_permanent_commits_and_advances_status(monkeypatch):
    _seed_valid_gates(monkeypatch, existing_execution={"status": "dry_run_rolled_back"})

    statuses = []
    audits = []
    monkeypatch.setattr(exec_svc, "save_execution_once", lambda rid, rec: True)
    monkeypatch.setattr(exec_svc, "update_request_status", lambda rid, st: statuses.append((rid, st)))
    monkeypatch.setattr(exec_svc, "record_audit_event", lambda **kw: audits.append(kw))

    class _OkCursor:
        rowcount = 1

        def execute(self, query, params=None):
            pass

        def fetchone(self):
            return (None,)

        def close(self):
            pass

    class _OkConn:
        def __init__(self):
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return _OkCursor()

        def execute(self, query, params=None):
            class _Res:
                def fetchone(self):
                    return (None,)
            return _Res()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            pass

    fake_conn = _OkConn()
    monkeypatch.setattr(exec_svc, "connect_executor", lambda: fake_conn)

    app.dependency_overrides[get_current_user] = _override_user("user", "REVIEWER")
    try:
        client = TestClient(app)
        res = client.post("/deletion/req-1/execute-permanent?confirm_permanent=true")
        assert res.status_code == 200
        body = res.json()["data"]
        assert body["status"] == "permanently_deleted"
        assert body["records_masked"] == 1
        assert body["records_deleted"] == 1
        assert fake_conn.committed is True
        assert fake_conn.rolled_back is False
        assert statuses == [("req-1", "executed")]
        assert any(a["action"] == "PERMANENT_DELETION_COMPLETED" for a in audits)
    finally:
        app.dependency_overrides.clear()
