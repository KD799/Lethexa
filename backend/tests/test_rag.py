from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_admin
from app.connectors.pgvector_connector import (
    VECTOR_DIM,
    deterministic_embedding,
    format_vector_literal,
    delete_customer_vectors,
)
from app.services.rag_probe import run_rag_canary_probe
from app.services import report_generator
from detectors.ner_detector import detect_unstructured_pii


def test_deterministic_embedding_is_384_dim_unit_vector():
    vec = deterministic_embedding("arjun.rao1@example.net")
    assert len(vec) == VECTOR_DIM
    norm_sq = sum(v * v for v in vec)
    assert 0.99 <= norm_sq <= 1.01
    literal = format_vector_literal(vec)
    assert literal.startswith("[") and literal.endswith("]")


def test_atomic_vector_delete_and_canary_probe():
    """QA-09: Vector delete + post-commit canary probe confirms 0 residual hits."""
    store = {
        "embeddings": {1: [{"id": 10, "customer_id": 1}]},
        "chunks": {1: [{"chunk_id": 10, "customer_id": 1}]},
    }

    class _FakeResult:
        def __init__(self, row=None, rows=None):
            self._row = row
            self._rows = rows or []

        def fetchone(self):
            return self._row

        def fetchall(self):
            return self._rows

    class _FakeCursor:
        def __init__(self):
            self.rowcount = 0

        def execute(self, sql, params=()):
            cid = params[0] if len(params) == 1 else params[1]
            if "DELETE FROM public.rag_embeddings" in sql:
                removed = len(store["embeddings"].pop(cid, []))
                self.rowcount = removed
            elif "DELETE FROM public.rag_document_chunks" in sql:
                removed = len(store["chunks"].pop(cid, []))
                self.rowcount = removed

    class _FakeConn:
        def execute(self, sql, params=()):
            if "COUNT(*) FROM public.rag_embeddings" in sql:
                return _FakeResult(row=(len(store["embeddings"].get(params[0], [])),))
            if "COUNT(*) FROM public.rag_document_chunks" in sql:
                return _FakeResult(row=(len(store["chunks"].get(params[0], [])),))
            if "ORDER BY e.embedding" in sql or "ORDER BY embedding" in sql:
                cid = params[1]
                rows = [
                    (item["id"], cid, 0.99)
                    for item in store["embeddings"].get(cid, [])
                ]
                return _FakeResult(rows=rows)
            return _FakeResult()

    cur = _FakeCursor()
    deleted = delete_customer_vectors(cur, customer_id=1)
    assert deleted == {"rag_embeddings_deleted": 1, "rag_chunks_deleted": 1}

    probe = run_rag_canary_probe(_FakeConn(), customer_id=1, subject_token="arjun.rao1@example.net")
    assert probe["metadata_hits"] == 0
    assert probe["chunk_hits"] == 0
    assert probe["knn_hits"] == 0
    assert probe["verified_erased"] is True
    assert "does not constitute LLM model weight unlearning" in probe["disclaimer"]


def test_pdf_includes_rag_probe_proof(monkeypatch):
    monkeypatch.setattr(
        report_generator,
        "get_request",
        lambda rid: {
            "request_id": rid,
            "request_type": "deletion",
            "status": "executed",
            "email": "arjun.rao1@example.net",
            "created_at": "2026-12-18T10:00:00+00:00",
        },
    )
    monkeypatch.setattr(report_generator, "get_verification", lambda rid: {"status": "verified", "verification_data": {}})
    monkeypatch.setattr(report_generator, "get_deletion_plan", lambda rid: {"status": "preview", "plan_data": {"records": []}})
    monkeypatch.setattr(report_generator, "get_approval", lambda rid: {"decision": "approved", "reviewer_role": "admin", "approval_data": {}})
    monkeypatch.setattr(
        report_generator,
        "get_execution",
        lambda rid: {
            "status": "permanently_deleted",
            "dry_run": False,
            "execution_data": {
                "status": "permanently_deleted",
                "dry_run": False,
                "rag_probe_results": [
                    {
                        "probe_timestamp": "2026-12-18T10:07:00+00:00",
                        "query_vector_hash": "f" * 64,
                        "metadata_hits": 0,
                        "knn_hits": 0,
                        "verified_erased": True,
                        "disclaimer": "Retrieval-based verification only; not LLM weight unlearning.",
                    }
                ],
            },
        },
    )
    monkeypatch.setattr(report_generator, "get_audit_events", lambda rid: [{"action": "RAG_CANARY_PROBE_COMPLETED", "event_hash": "e" * 64}])
    monkeypatch.setattr(report_generator, "verify_audit_chain", lambda: True)

    pdf_bytes, err = report_generator.generate_evidence_pdf("REQ-RAG-1")
    assert err is None
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"arjun.rao1@example.net" not in pdf_bytes


def test_consent_webhook_and_access_export(monkeypatch):
    from app.api import webhooks, requests as req_api

    monkeypatch.setenv("CONSENT_WEBHOOK_KEY", "test-secret-key")
    monkeypatch.setattr(
        webhooks,
        "create_request",
        lambda data: {"request_id": "REQ-HOOK-1", "request_type": data.request_type, "status": "received"},
    )
    monkeypatch.setattr(webhooks, "record_audit_event", lambda **kwargs: None)

    client = TestClient(app)

    bad = client.post(
        "/webhooks/consent-withdrawn",
        json={"consent_id": "c-100", "subject_email": "user@example.com"},
        headers={"X-Lethexa-Webhook-Key": "wrong"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/webhooks/consent-withdrawn",
        json={"consent_id": "c-100", "subject_email": "user@example.com"},
        headers={"X-Lethexa-Webhook-Key": "test-secret-key"},
    )
    assert ok.status_code == 201
    assert ok.json()["request"]["request_id"] == "REQ-HOOK-1"

    monkeypatch.setattr(
        req_api,
        "get_request_by_id",
        lambda rid: {"request_id": rid, "request_type": "access", "status": "received", "created_at": "2026-12-18"},
    )
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@lethexa.local", "role": "admin"}
    try:
        exp = client.get("/requests/REQ-ACCESS-1/export")
        assert exp.status_code == 200
        assert exp.json()["dpdp_section"] == "Section 11 Right to Access"
    finally:
        app.dependency_overrides.clear()


def test_ner_detector_graceful_fallback():
    res = detect_unstructured_pii(["Contact support at user@example.com for PAN ABCDE1234F"])
    assert res["engine"] in {"presidio", "regex_fallback"}
    assert any(f["category"] == "EMAIL" for f in res["findings"])
