"""Metadata-only persistence for PII discovery scan runs and findings."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.database import get_app_connection


def _scan_history_tables_ready(cursor) -> bool:
    cursor.execute(
        """
        SELECT
            to_regclass('public.pii_scan_runs') AS runs_tbl,
            to_regclass('public.pii_scan_findings') AS findings_tbl
        """
    )
    row = cursor.fetchone()
    if not row:
        return False
    if isinstance(row, dict):
        return bool(row.get("runs_tbl") and row.get("findings_tbl"))
    return bool(row[0] and row[1])


def persist_scan_run(
    *,
    source_id: str | None,
    source_name: str,
    source_type: str,
    org_id: str | None,
    actor_email: str,
    tables_scanned: int,
    columns_scanned: int,
    findings: list[dict[str, Any]],
    sample_size: int = 100,
    duration_seconds: float = 0.0,
    read_only_verified: bool = True,
) -> str | None:
    """
    Save a completed scan run and its metadata-only findings.
    Returns scan_id if persisted, or None if migration 009 has not been applied yet.
    """
    flagged_columns = len(
        {(f.get("table", ""), f.get("column", "")) for f in findings}
    )
    scan_id = str(uuid4())

    try:
        with get_app_connection() as conn:
            with conn.cursor() as cursor:
                if not _scan_history_tables_ready(cursor):
                    return None

                cursor.execute(
                    """
                    INSERT INTO public.pii_scan_runs (
                        scan_id, source_id, source_name, source_type, org_id,
                        actor_email, tables_scanned, columns_scanned,
                        findings_count, flagged_columns_count, sample_size,
                        duration_seconds, read_only_verified
                    ) VALUES (
                        %s::uuid, %s::uuid, %s, %s, %s::uuid,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        scan_id,
                        source_id,
                        source_name,
                        source_type,
                        org_id,
                        actor_email,
                        tables_scanned,
                        columns_scanned,
                        len(findings),
                        flagged_columns,
                        sample_size,
                        round(duration_seconds, 2),
                        read_only_verified,
                    ),
                )

                for item in findings:
                    cursor.execute(
                        """
                        INSERT INTO public.pii_scan_findings (
                            scan_id, table_name, column_name, category,
                            confidence, reason, sample_size, matched_count
                        ) VALUES (
                            %s::uuid, %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        """,
                        (
                            scan_id,
                            str(item.get("table", "")),
                            str(item.get("column", "")),
                            str(item.get("category", "")),
                            float(item.get("confidence", 0.0)),
                            str(item.get("reason", ""))[:2000],
                            int(item.get("sample_size", 0)),
                            int(item.get("matched_count", 0)),
                        ),
                    )
                conn.commit()
        return scan_id
    except Exception:
        return None


def list_scan_runs(
    *,
    source_id: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """List recent PII scan runs (metadata only)."""
    safe_limit = max(1, min(limit, 100))
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            if not _scan_history_tables_ready(cursor):
                return {"initialized": False, "total": 0, "runs": []}

            if source_id:
                cursor.execute(
                    """
                    SELECT scan_id::text, source_id::text, source_name, source_type,
                           actor_email, tables_scanned, columns_scanned,
                           findings_count, flagged_columns_count, sample_size,
                           duration_seconds::float, read_only_verified, created_at
                    FROM public.pii_scan_runs
                    WHERE source_id = %s::uuid
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (source_id, safe_limit),
                )
            else:
                cursor.execute(
                    """
                    SELECT scan_id::text, source_id::text, source_name, source_type,
                           actor_email, tables_scanned, columns_scanned,
                           findings_count, flagged_columns_count, sample_size,
                           duration_seconds::float, read_only_verified, created_at
                    FROM public.pii_scan_runs
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (safe_limit,),
                )
            runs = cursor.fetchall()
            return {"initialized": True, "total": len(runs), "runs": runs}


def get_latest_findings(source_id: str | None = None) -> dict[str, Any]:
    """Return the latest persisted scan run and its findings."""
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            if not _scan_history_tables_ready(cursor):
                return {"initialized": False, "run": None, "findings": []}

            if source_id:
                cursor.execute(
                    """
                    SELECT scan_id::text, source_id::text, source_name, source_type,
                           actor_email, tables_scanned, columns_scanned,
                           findings_count, flagged_columns_count, sample_size,
                           duration_seconds::float, read_only_verified, created_at
                    FROM public.pii_scan_runs
                    WHERE source_id = %s::uuid
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (source_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT scan_id::text, source_id::text, source_name, source_type,
                           actor_email, tables_scanned, columns_scanned,
                           findings_count, flagged_columns_count, sample_size,
                           duration_seconds::float, read_only_verified, created_at
                    FROM public.pii_scan_runs
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                )
            run = cursor.fetchone()
            if not run:
                return {"initialized": True, "run": None, "findings": []}

            scan_id = run["scan_id"] if isinstance(run, dict) else run[0]
            cursor.execute(
                """
                SELECT table_name AS "table", column_name AS "column",
                       category, confidence::float, reason,
                       sample_size, matched_count, created_at
                FROM public.pii_scan_findings
                WHERE scan_id = %s::uuid
                ORDER BY table_name, column_name, category
                """,
                (scan_id,),
            )
            findings = cursor.fetchall()
            return {"initialized": True, "run": run, "findings": findings}
