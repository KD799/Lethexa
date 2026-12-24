from app.core.crypto import keyed_hash
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_admin
from app.services import report_generator


def _patch_report_dependencies(monkeypatch, raw_email="ananya.sharma@example.com"):
    monkeypatch.setattr(
        report_generator,
        "get_request",
        lambda rid: {
            "request_id": rid,
            "request_type": "deletion",
            "status": "executed",
            "email": raw_email,
            "created_at": "2026-12-18T10:00:00+00:00",
        },
    )
    monkeypatch.setattr(
        report_generator,
        "get_verification",
        lambda rid: {"status": "verified", "verification_data": {}},
    )
    monkeypatch.setattr(
        report_generator,
        "get_deletion_plan",
        lambda rid: {
            "status": "preview",
            "plan_data": {
                "direct_matching_rows": 1,
                "total_records_to_delete": 3,
                "records": [
                    {"table": "order_items", "related_record": True},
                    {"table": "orders", "related_record": True},
                    {"table": "customers", "related_record": False},
                ],
            },
        },
    )
    monkeypatch.setattr(
        report_generator,
        "get_approval",
        lambda rid: {
            "decision": "approved",
            "reviewer_id": "sec-approver",
            "reviewer_role": "admin",
            "reviewed_at": "2026-12-18T10:05:00+00:00",
            "approval_data": {},
        },
    )
    monkeypatch.setattr(
        report_generator,
        "get_execution",
        lambda rid: {
            "status": "permanently_deleted",
            "dry_run": False,
            "execution_data": {
                "execution_id": "exec-001",
                "status": "permanently_deleted",
                "dry_run": False,
                "records_validated": 3,
                "table_counts": {"order_items": 1, "orders": 1, "customers": 1},
                "executed_at": "2026-12-18T10:06:00+00:00",
                "message": "Approved deletion completed and committed successfully.",
            },
        },
    )
    monkeypatch.setattr(
        report_generator,
        "get_audit_events",
        lambda rid: [
            {"action": "REQUEST_CREATED", "event_hash": "a" * 64},
            {"action": "PERMANENT_DELETION_COMPLETED", "event_hash": "b" * 64},
        ],
    )
    monkeypatch.setattr(report_generator, "verify_audit_chain", lambda: True)


def test_generate_evidence_pdf_zero_raw_pii(monkeypatch):
    raw_email = "ananya.sharma@example.com"
    _patch_report_dependencies(monkeypatch, raw_email=raw_email)

    report, err = report_generator.generate_evidence_report("REQ-100")
    assert err is None
    expected_hash = keyed_hash(raw_email, purpose="dsr_subject")
    assert report["request"]["subject_identifier_hash"] == expected_hash
    assert report["audit"]["final_audit_hash"] == "b" * 64
    assert raw_email not in str(report)

    pdf_bytes, pdf_err = report_generator.generate_evidence_pdf("REQ-100")
    assert pdf_err is None
    assert pdf_bytes.startswith(b"%PDF-")
    assert raw_email.encode("utf-8") not in pdf_bytes


def test_reports_pdf_endpoint_auth_and_download(monkeypatch):
    _patch_report_dependencies(monkeypatch)
    client = TestClient(app)

    # Unauthenticated must be rejected (401)
    unauth = client.get("/reports/REQ-100/pdf")
    assert unauth.status_code == 401

    # Authenticated admin downloads PDF
    app.dependency_overrides[require_admin] = lambda: {
        "email": "admin@lethexa.local",
        "role": "admin",
    }
    try:
        resp = client.get("/reports/REQ-100/pdf")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF-")
    finally:
        app.dependency_overrides.clear()


def test_public_register_blocked_and_revoked_token_rejected(monkeypatch):
    """QA-04 / S2.1: Public /auth/register blocked; revoked token_version returns 401."""
    from app.core import security
    from app.core.security import create_access_token, get_current_user

    client = TestClient(app)

    # Public registration without admin token must fail with 401
    reg = client.post(
        "/auth/register",
        json={"email": "attacker@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 401

    # Non-admin user attempting /auth/register must fail with 403
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "u-1",
        "email": "user@example.com",
        "role": "user",
        "is_active": True,
    }
    try:
        reg_non_admin = client.post(
            "/auth/register",
            json={"email": "new@example.com", "password": "StrongPassword123!"},
        )
        assert reg_non_admin.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Token with ver=1 is rejected with 401 once DB token_version is 2
    token = create_access_token("00000000-0000-0000-0000-000000000001", token_version=1)

    class _FakeCursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, *args, **kwargs): pass
        def fetchone(self):
            return {
                "user_id": "00000000-0000-0000-0000-000000000001",
                "email": "admin@lethexa.local",
                "role": "admin",
                "is_active": True,
                "token_version": 2,
            }

    class _FakeConn:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def cursor(self): return _FakeCursor()

    monkeypatch.setattr(security, "get_app_connection", lambda: _FakeConn())
    revoked_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert revoked_resp.status_code == 401


def test_four_eyes_approval_returns_403_for_creator_or_verifier(monkeypatch):
    """QA-05 / S2.2: Creator, verifier, or subject attempting approval receives 403."""
    from app.services import approval as approval_svc

    monkeypatch.setattr(
        approval_svc,
        "get_request_by_id",
        lambda rid: {
            "request_id": rid,
            "request_type": "deletion",
            "status": "located",
            "email": "subject@example.com",
            "created_by": "creator@lethexa.local",
        },
    )
    monkeypatch.setattr(
        approval_svc,
        "get_persisted_verification",
        lambda rid: {"verified_by": "verifier@lethexa.local", "verification_data": {}},
    )
    audit_calls = []
    monkeypatch.setattr(
        approval_svc,
        "record_audit_event",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = TestClient(app)
    for actor_email in ("creator@lethexa.local", "verifier@lethexa.local", "subject@example.com"):
        app.dependency_overrides[require_admin] = lambda e=actor_email: {
            "user_id": f"id-{e}",
            "email": e,
            "role": "admin",
        }
        try:
            resp = client.post(
                "/approvals/REQ-403",
                json={"decision": "approved", "comments": "self-approve attempt"},
            )
            assert resp.status_code == 403
        finally:
            app.dependency_overrides.clear()

    assert len(audit_calls) == 3
    assert all(c["action"] == "APPROVAL_BLOCKED_FOUR_EYES" for c in audit_calls)
