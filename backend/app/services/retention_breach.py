from datetime import datetime, timedelta, timezone

from app.core.crypto import keyed_hash


def scan_inactive_customers(
    conn,
    inactivity_days: int = 365 * 3,
    reference_time: datetime | None = None,
) -> dict:
    """
    DPDP Section 8(7) & Third Schedule: Identify accounts exceeding the
    inactivity threshold for 48-hour advance erasure notice workflows.

    Note: The 3-year erasure mandate under DPDP Rules (Third Schedule) applies
    to large e-commerce, online gaming, and social media platforms meeting
    specified user thresholds — most seed-stage startups fall outside it.
    Returns zero raw PII (only customer_id and keyed HMAC-SHA256 subject_hash).
    """
    now = reference_time or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=inactivity_days)

    query = """
        SELECT
            c.customer_id,
            c.email,
            GREATEST(
                c.created_at,
                COALESCE(MAX(o.created_at), c.created_at),
                COALESCE(MAX(l.logged_at), c.created_at)
            ) AS last_active_at
        FROM public.customers c
        LEFT JOIN public.orders o ON o.customer_id = c.customer_id
        LEFT JOIN public.app_logs l ON l.customer_id = c.customer_id
        GROUP BY c.customer_id, c.email, c.created_at
        ORDER BY c.customer_id ASC
    """
    rows = conn.execute(query).fetchall()

    flagged = []
    for row in rows:
        if isinstance(row, dict):
            cid = row["customer_id"]
            email = row.get("email") or ""
            last_active = row["last_active_at"]
        else:
            cid, email, last_active = row[0], row[1] or "", row[2]

        if isinstance(last_active, str):
            last_active = datetime.fromisoformat(last_active)
        if last_active.tzinfo is None:
            last_active = last_active.replace(tzinfo=timezone.utc)

        if last_active <= cutoff:
            inactive_days = (now - last_active).days
            subject_hash = keyed_hash(str(email), purpose="inactivity_subject")
            flagged.append(
                {
                    "customer_id": cid,
                    "subject_hash": subject_hash,
                    "last_active_at": last_active.isoformat(),
                    "inactive_days": inactive_days,
                    "notice_required_48h": True,
                    "notice_window_ends_at": (now + timedelta(hours=48)).isoformat(),
                }
            )

    return {
        "scanned_at": now.isoformat(),
        "inactivity_threshold_days": inactivity_days,
        "subject_hash_algorithm": "HMAC-SHA256",
        "applicability_note": (
            "DPDP Third Schedule 3-year erasure applies to large e-commerce, "
            "online gaming, and social media platforms meeting specified user "
            "thresholds. Most seed-stage startups fall outside this rule; "
            "confirm applicability with legal counsel."
        ),
        "total_customers_evaluated": len(rows),
        "flagged_inactive_count": len(flagged),
        "flagged_accounts": flagged,
    }


def compute_breach_blast_radius(
    affected_tables: list[str],
    findings: list[dict],
    incident_id: str | None = None,
    detected_at: datetime | None = None,
) -> dict:
    """
    DPDP Section 8(6) & Rule 7: Map compromised tables to discovered PII
    categories and calculate 72-hour DPBI & 6-hour CERT-In reporting deadlines.
    """
    now = detected_at or datetime.now(timezone.utc)
    normalized_tables = {t.strip().lower() for t in affected_tables if t and t.strip()}

    impacted_by_table: dict[str, list[dict]] = {}
    categories_exposed: set[str] = set()

    for finding in findings:
        table = str(finding.get("table") or finding.get("table_name") or "").strip().lower()
        if table not in normalized_tables:
            continue
        category = str(finding.get("category") or finding.get("pii_category") or "UNKNOWN")
        categories_exposed.add(category)
        impacted_by_table.setdefault(table, []).append(
            {
                "column": finding.get("column") or finding.get("column_name"),
                "category": category,
                "confidence": finding.get("confidence") or finding.get("confidence_score"),
            }
        )

    return {
        "incident_id": incident_id or f"INC-{now.strftime('%Y%m%d%H%M%S')}",
        "detected_at": now.isoformat(),
        "dpbi_notification_deadline_72h": (now + timedelta(hours=72)).isoformat(),
        "cert_in_notification_deadline_6h": (now + timedelta(hours=6)).isoformat(),
        "affected_tables_requested": sorted(normalized_tables),
        "impacted_tables_with_pii": sorted(impacted_by_table.keys()),
        "pii_categories_exposed": sorted(categories_exposed),
        "table_breakdown": impacted_by_table,
    }
