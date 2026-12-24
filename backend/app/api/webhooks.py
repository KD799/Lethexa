import hmac
import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.schemas.request import RequestCreate
from app.services.dsr_engine import create_request
from app.services.audit_logger import record_audit_event

router = APIRouter(prefix="/webhooks", tags=["Consent Manager Webhooks"])


class ConsentWithdrawnEvent(BaseModel):
    consent_id: str = Field(min_length=2, max_length=128)
    subject_email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(default="Consent Subject", min_length=2, max_length=150)
    consent_manager: str = Field(default="dpdp-consent-manager", max_length=128)
    reason: str = Field(default="Consent withdrawn by Data Principal", max_length=300)


@router.post("/consent-withdrawn", status_code=201)
def ingest_consent_withdrawn(
    payload: ConsentWithdrawnEvent,
    x_lethexa_webhook_key: str | None = Header(default=None),
):
    expected_key = os.getenv("CONSENT_WEBHOOK_KEY", "lethexa-dev-webhook-key")
    if not x_lethexa_webhook_key or not hmac.compare_digest(
        x_lethexa_webhook_key, expected_key
    ):
        raise HTTPException(status_code=401, detail="Invalid webhook signature key")

    req_data = RequestCreate(
        full_name=payload.full_name,
        email=payload.subject_email,
        request_type="deletion",
        details=f"Auto-created from Consent Manager ({payload.consent_manager}): {payload.consent_id}",
    )
    created = create_request(req_data)
    request_id = created.get("request_id") or created.get("id")

    try:
        record_audit_event(
            request_id=request_id,
            action="CONSENT_WITHDRAWN_WEBHOOK_INGESTED",
            actor=payload.consent_manager,
            details={"consent_id": payload.consent_id},
        )
    except Exception:
        pass

    return {
        "message": "Consent withdrawal ingested and DSR erasure request initialized",
        "consent_id": payload.consent_id,
        "request": created,
    }
