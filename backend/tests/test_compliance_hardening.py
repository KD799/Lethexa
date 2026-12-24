from datetime import datetime, timezone
import hashlib

from app.core.crypto import keyed_hash
from app.services import deletion_execution as exec_svc
from app.services.rag_probe import RAG_VERIFICATION_DISCLAIMER
from app.services.retention_breach import scan_inactive_customers


def test_keyed_hash_is_not_plain_sha256():
    email = "subject@example.net"
    plain = hashlib.sha256(email.encode("utf-8")).hexdigest()
    hmac_digest = keyed_hash(email, purpose="dsr_subject")
    assert len(hmac_digest) == 64
    assert hmac_digest != plain
    assert hmac_digest == keyed_hash("  SUBJECT@EXAMPLE.NET ", purpose="dsr_subject")
    assert hmac_digest != keyed_hash(email, purpose="inactivity_subject")


def test_rag_disclaimer_states_evidence_not_proof():
    text = RAG_VERIFICATION_DISCLAIMER.lower()
    assert "evidence only" in text
    assert "not mathematical proof" in text
    assert "caches" in text and "chat logs" in text
    assert "unlearning" in text


def test_inactivity_scan_uses_hmac_and_third_schedule_note():
    class _FakeRes:
        def fetchall(self):
            return [
                (1, "old@example.net", datetime(2020, 1, 1, tzinfo=timezone.utc)),
            ]

    class _FakeConn:
        def execute(self, sql):
            return _FakeRes()

    res = scan_inactive_customers(
        _FakeConn(),
        reference_time=datetime(2026, 12, 24, tzinfo=timezone.utc),
    )
    assert res["subject_hash_algorithm"] == "HMAC-SHA256"
    assert "Third Schedule" in res["applicability_note"]
    assert res["flagged_inactive_count"] == 1
    assert res["flagged_accounts"][0]["subject_hash"] == keyed_hash(
        "old@example.net", purpose="inactivity_subject"
    )


def test_execution_marks_partially_completed_when_s3_unresolved(monkeypatch):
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
    monkeypatch.setattr(exec_svc, "get_persisted_verification", lambda rid: {"status": "verified"})
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_approval",
        lambda rid: {
            "decision": "approved",
            "reviewer_role": "REVIEWER",
            "reviewer_id": "reviewer@example.com",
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
                        "table": "customers",
                        "record_reference": {"customer_id": 1},
                        "deletion_order": 1,
                        "proposed_action": "HARD_DELETE",
                    }
                ],
            },
        },
    )
    monkeypatch.setattr(
        exec_svc,
        "get_persisted_execution",
        lambda rid: {"status": "dry_run_rolled_back"},
    )
    monkeypatch.setattr(
        exec_svc,
        "find_unresolved_external_systems",
        lambda: [
            {
                "source_id": "s3-1",
                "system": "S3",
                "name": "marketing-bucket",
                "status": "unresolved",
                "reason": "S3 object storage is read-only.",
            }
        ],
    )
    monkeypatch.setattr(exec_svc, "save_execution_once", lambda rid, rec: True)
    monkeypatch.setattr(exec_svc, "update_request_status", lambda rid, st: None)
    monkeypatch.setattr(exec_svc, "record_audit_event", lambda **kw: None)

    class _OkCur:
        rowcount = 1
        def execute(self, q, p=None): pass
        def fetchone(self): return (None,)
        def close(self): pass

    class _OkConn:
        def cursor(self): return _OkCur()
        def execute(self, q, p=None):
            class _R:
                def fetchone(self): return (None,)
            return _R()
        def commit(self): pass
        def rollback(self): pass
        def close(self): pass

    monkeypatch.setattr(exec_svc, "connect_executor", lambda: _OkConn())

    result, error = exec_svc.execute_deletion("req-s3", dry_run=False)
    assert error is None
    assert result["completion_status"] == "partially_completed"
    assert len(result["unresolved_systems"]) == 1
    assert result["unresolved_systems"][0]["system"] == "S3"
