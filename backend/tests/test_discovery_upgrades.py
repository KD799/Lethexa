from fastapi.testclient import TestClient

from app.main import app
from app.core.security import get_current_user
from app.api import discovery as discovery_api


def _override_user(role: str, org_role: str):
    return lambda: {
        "user_id": "00000000-0000-0000-0000-000000000001",
        "email": f"{org_role.lower()}@example.com",
        "role": role,
        "org_role": org_role,
        "org_id": "00000000-0000-0000-0000-000000000010",
    }


def test_operator_can_run_unstructured_and_text_scan():
    app.dependency_overrides[get_current_user] = _override_user("user", "OPERATOR")
    try:
        client = TestClient(app)

        res_text = client.post(
            "/discovery/scan",
            json={"text": "Contact arjun.rao1@example.net for details"},
        )
        assert res_text.status_code == 200
        assert res_text.json()["scan_status"] == "completed"

        res_ner = client.post(
            "/discovery/unstructured-scan",
            json={"texts": ["Reach out at arjun.rao1@example.net"]},
        )
        assert res_ner.status_code == 200
        body = res_ner.json()
        assert body["scan_status"] == "completed"
        assert body["engine"] in ("presidio", "regex_fallback")
        assert body["texts_received"] == 1
    finally:
        app.dependency_overrides.clear()


def test_viewer_read_only_on_discovery_history(monkeypatch):
    monkeypatch.setattr(
        discovery_api,
        "list_scan_runs",
        lambda source_id=None, limit=20: {"initialized": True, "total": 0, "runs": []},
    )
    monkeypatch.setattr(
        discovery_api,
        "get_latest_findings",
        lambda source_id=None: {"initialized": True, "run": None, "findings": []},
    )

    app.dependency_overrides[get_current_user] = _override_user("user", "VIEWER")
    try:
        client = TestClient(app)

        assert client.get("/discovery/scan-history").status_code == 200
        assert client.get("/discovery/findings/latest").status_code == 200
        assert client.post(
            "/discovery/unstructured-scan",
            json={"texts": ["hello"]},
        ).status_code == 403
        assert client.post(
            "/discovery/scan",
            json={"text": "hello"},
        ).status_code == 403
    finally:
        app.dependency_overrides.clear()
