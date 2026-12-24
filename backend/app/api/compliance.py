from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.security import require_admin
from app.database.connection import get_source_connection
from app.services.audit_logger import record_audit_event
from app.services.retention_breach import (
    scan_inactive_customers,
    compute_breach_blast_radius,
)

router = APIRouter(prefix="/compliance", tags=["DPDP Retention & Breach Scoping"])


class BreachScopeRequest(BaseModel):
    affected_tables: list[str] = Field(min_length=1)
    incident_id: str | None = Field(default=None, max_length=64)
    findings: list[dict] | None = None


@router.get("/inactivity-scan")
def run_inactivity_retention_scan(
    inactivity_days: int = Query(default=1095, ge=1, le=3650),
    current_user=Depends(require_admin),
):
    conn = None
    try:
        conn = get_source_connection()
        result = scan_inactive_customers(conn, inactivity_days=inactivity_days)
        try:
            record_audit_event(
                request_id="INACTIVITY-SCAN",
                action="INACTIVITY_RETENTION_SCAN_COMPLETED",
                actor=current_user["email"],
                details={
                    "inactivity_threshold_days": inactivity_days,
                    "flagged_inactive_count": result["flagged_inactive_count"],
                },
            )
        except Exception:
            pass
        return result
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"Inactivity scan failed: {err}")
    finally:
        if conn:
            conn.close()


@router.post("/breach-scope")
def generate_breach_scope(
    payload: BreachScopeRequest,
    current_user=Depends(require_admin),
):
    findings = payload.findings
    findings_source = "request_payload"
    if findings is None:
        findings = []
        findings_source = "live_scanner"
        try:
            import os
            from connectors.config import PostgresConfig
            from connectors.postgres import PostgresConnector
            from scanner.scan import scan_database

            config = PostgresConfig(
                host=os.getenv("SOURCE_HOST", "localhost"),
                port=int(os.getenv("SOURCE_PORT", "5432")),
                dbname=os.getenv("SOURCE_DB", "lethexa_source"),
                user=os.getenv("SOURCE_READER_USER", "lethexa_reader"),
                password=os.getenv("SOURCE_READER_PASSWORD", ""),
            )
            with PostgresConnector(config) as connector:
                scan_result = scan_database(connector)
                findings = [
                    {
                        "table": f.table,
                        "column": f.column,
                        "category": f.category,
                        "confidence": f.confidence,
                    }
                    for f in scan_result.findings
                ]
        except Exception:
            findings_source = "unavailable"

    report = compute_breach_blast_radius(
        affected_tables=payload.affected_tables,
        findings=findings,
        incident_id=payload.incident_id,
    )
    report["findings_source"] = findings_source
    try:
        record_audit_event(
            request_id=report["incident_id"],
            action="BREACH_SCOPE_GENERATED",
            actor=current_user["email"],
            details={
                "affected_tables": report["affected_tables_requested"],
                "pii_categories_exposed": report["pii_categories_exposed"],
                "findings_source": findings_source,
            },
        )
    except Exception:
        pass
    return report
