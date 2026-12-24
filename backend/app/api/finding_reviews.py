from __future__ import annotations

from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core.security import require_roles
from app.database import get_app_connection
from app.services.persistence import append_audit_event

router = APIRouter(prefix="/discovery", tags=["PII Finding Reviews"])
ReviewStatus = Literal["needs_review", "confirmed", "false_positive", "dismissed"]


class FindingReviewUpsert(BaseModel):
    source_name: str = Field(default="configured-postgresql", min_length=1, max_length=100)
    schema_name: str = Field(min_length=1, max_length=128)
    table_name: str = Field(min_length=1, max_length=128)
    column_name: str = Field(min_length=1, max_length=128)
    category: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=100)
    detection_reason: str = Field(default="", max_length=2000)
    status: ReviewStatus = "needs_review"
    reviewer_notes: str = Field(default="", max_length=4000)

    @field_validator("source_name", "schema_name", "table_name", "column_name", "category")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value


@router.get("/finding-reviews")
def list_finding_reviews(
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR", "VIEWER")),
):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT source_name, schema_name, table_name, column_name,
                       category, confidence, detection_reason, status,
                       reviewer_notes, reviewer_email, created_at, updated_at
                FROM public.pii_finding_reviews
                ORDER BY updated_at DESC
                """
            )
            reviews = cursor.fetchall()
    return {"total": len(reviews), "reviews": reviews}


@router.post("/finding-reviews")
def upsert_finding_review(
    payload: FindingReviewUpsert,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    try:
        with get_app_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO public.pii_finding_reviews (
                        source_name, schema_name, table_name, column_name,
                        category, confidence, detection_reason, status,
                        reviewer_notes, reviewer_email
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (source_name, schema_name, table_name, column_name)
                    DO UPDATE SET
                        category = EXCLUDED.category,
                        confidence = EXCLUDED.confidence,
                        detection_reason = EXCLUDED.detection_reason,
                        status = EXCLUDED.status,
                        reviewer_notes = EXCLUDED.reviewer_notes,
                        reviewer_email = EXCLUDED.reviewer_email,
                        updated_at = NOW()
                    RETURNING source_name, schema_name, table_name, column_name,
                              category, confidence, detection_reason, status,
                              reviewer_notes, reviewer_email, created_at, updated_at
                    """,
                    (
                        payload.source_name, payload.schema_name, payload.table_name,
                        payload.column_name, payload.category, payload.confidence,
                        payload.detection_reason, payload.status, payload.reviewer_notes,
                        current_user["email"],
                    ),
                )
                review = cursor.fetchone()
                cursor.execute(
                    """
                    INSERT INTO public.pii_finding_review_events (
                        source_name, schema_name, table_name, column_name,
                        status, reviewer_notes, reviewer_email
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        payload.source_name, payload.schema_name, payload.table_name,
                        payload.column_name, payload.status, payload.reviewer_notes,
                        current_user["email"],
                    ),
                )
                audit_event = {
                    "event_id": str(uuid4()),
                    "request_id": None,
                    "action": f"pii_finding.review.{payload.status}",
                    "actor": current_user["email"],
                    "details": {
                        "resource_type": "pii_finding",
                        "resource_id": (
                            f"{payload.source_name}:{payload.schema_name}."
                            f"{payload.table_name}.{payload.column_name}"
                        ),
                        "source_name": payload.source_name,
                        "schema_name": payload.schema_name,
                        "table_name": payload.table_name,
                        "column_name": payload.column_name,
                        "category": payload.category,
                        "confidence": payload.confidence,
                        "status": payload.status,
                        "reviewer_notes": payload.reviewer_notes,
                    },
                }
                append_audit_event(audit_event, conn=conn)
        return {"message": "Finding review saved and audited", "review": review}
    except Exception as error:
        if error.__class__.__module__.startswith("psycopg"):
            raise HTTPException(
                status_code=503,
                detail="Unable to save and audit the finding review. Check migration 004 and app database permissions.",
            ) from error
        raise
