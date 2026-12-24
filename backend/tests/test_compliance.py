from datetime import datetime, timezone
from app.core.crypto import keyed_hash
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_admin
from app.services.retention_breach import (
    scan_inactive_customers,
    compute_breach_blast_radius,
)


def test_scan_inactive_customers_flags_over_3_years_zero_raw_pii():
    ref_time = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)

    class _FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def fetchall(self):
            return self._rows

    class _FakeConn:
        def execute(self, query):
            return _FakeResult(
                [
                    (1, "old.user@example.net", datetime(2022, 10, 1, 0, 0, tzinfo=timezone.utc)),
                    (2, "active.user@example.net", datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)),
                ]
            )

    res = scan_inactive_customers(_FakeConn(), inactivity_days=1095, reference_time=ref_time)
    assert res["total_customers_evaluated"] == 2
    assert res["flagged_inactive_count"] == 1
    flagged = res["flagged_accounts"][0]
    assert flagged["customer_id"] == 1
    assert flagged["subject_hash"] == keyed_hash("old.user@example.net", purpose="inactivity_subject")
    assert flagged["notice_required_48h"] is True
    assert "old.user@example.net" not in str(res)


def test_compute_breach_blast_radius_72h_deadline():
    detected = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    findings = [
        {"table": "customers", "column": "email", "category": "EMAIL", "confidence": 0.99},
        {"table": "customers", "column": "pan_number", "category": "PAN", "confidence": 0.95},
        {"table": "payments", "column": "card_number", "category": "CREDIT_CARD", "confidence": 0.98},
    ]
    report = compute_breach_blast_radius(
        affected_tables=["customers"],
        findings=findings,
        incident_id="INC-2026-01",
        detected_at=detected,
    )
    assert report["incident_id"] == "INC-2026-01"
    assert report["dpbi_notification_deadline_72h"] == "2026-12-21T12:00:00+00:00"
    assert report["cert_in_notification_deadline_6h"] == "2026-12-18T18:00:00+00:00"
    assert report["impacted_tables_with_pii"] == ["customers"]
    assert report["pii_categories_exposed"] == ["EMAIL", "PAN"]


def test_compliance_endpoints_auth_and_breach_scope(monkeypatch):
    from app.api import compliance

    monkeypatch.setattr(compliance, "record_audit_event", lambda **kwargs: None)
    client = TestClient(app)

    unauth = client.post("/compliance/breach-scope", json={"affected_tables": ["customers"]})
    assert unauth.status_code == 401

    app.dependency_overrides[require_admin] = lambda: {"email": "dpo@lethexa.local", "role": "admin"}
    try:
        resp = client.post(
            "/compliance/breach-scope",
            json={
                "affected_tables": ["customers"],
                "findings": [
                    {"table": "customers", "column": "aadhaar_number", "category": "AADHAAR", "confidence": 0.97}
                ],
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["pii_categories_exposed"] == ["AADHAAR"]
        assert "dpbi_notification_deadline_72h" in body
    finally:
        app.dependency_overrides.clear()
