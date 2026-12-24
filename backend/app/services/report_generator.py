from datetime import datetime, timezone
from app.core.crypto import keyed_hash
from io import BytesIO
from uuid import uuid4

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.persistence import (
    get_request,
    get_verification,
    get_deletion_plan,
    get_approval,
    get_execution,
)

from app.services.audit_logger import (
    get_audit_events,
    verify_audit_chain,
)


def _data(row, field):
    if not row:
        return {}
    value = row.get(field, {})
    return value if isinstance(value, dict) else {}


def generate_evidence_report(request_id: str):
    request_row = get_request(request_id)

    if not request_row:
        return None, "Request not found"

    verification_row = get_verification(request_id)
    plan_row = get_deletion_plan(request_id)
    approval_row = get_approval(request_id)
    execution_row = get_execution(request_id)

    verification = _data(verification_row, "verification_data")
    plan = _data(plan_row, "plan_data")
    approval = _data(approval_row, "approval_data")
    execution = _data(execution_row, "execution_data")

    records = plan.get("records", [])
    table_counts = {}

    for record in records:
        table = record.get("table", "unknown")
        table_counts[table] = table_counts.get(table, 0) + 1

    dependent_records = [
        record for record in records
        if record.get("related_record", False)
    ]

    verified = bool(
        verification_row
        and verification_row.get("status") == "verified"
    )

    executed = bool(execution_row)

    audit_events = get_audit_events(request_id)
    integrity = verify_audit_chain()

    if isinstance(integrity, dict):
        integrity_valid = integrity.get("valid", False)
    else:
        integrity_valid = bool(integrity)

    execution_status = (
        execution.get("status", execution_row.get("status"))
        if executed else "not_executed"
    )

    dry_run = (
        execution.get("dry_run", execution_row.get("dry_run", True))
        if executed else True
    )

    final_audit_hash = (
        audit_events[-1].get("event_hash")
        if audit_events else None
    )
    raw_subject = request_row.get("email") or request_row.get("subject_identifier") or ""
    subject_identifier_hash = (
        keyed_hash(str(raw_subject), purpose="dsr_subject")
        if raw_subject else "N/A"
    )

    report = {
        "report_id": f"REPORT-{str(uuid4())[:8].upper()}",
        "generated_at": datetime.now(timezone.utc).isoformat(),

        "request": {
            "request_id": request_id,
            "request_type": request_row.get("request_type"),
            "status": request_row.get("status"),
            "subject_identifier_hash": subject_identifier_hash,
            "subject_hash_algorithm": "HMAC-SHA256",
            "created_at": request_row.get("created_at"),
        },

        "verification": {
            "verified": verified,
            "message": (
                "Identity verified successfully"
                if verified else "Identity verification not completed"
            ),
        },

        "discovery": {
            "preview_status": plan_row.get("status", "not_generated")
            if plan_row else "not_generated",
            "direct_matching_rows": plan.get("direct_matching_rows", 0),
            "dependent_records": len(dependent_records),
            "total_records_identified": plan.get(
                "total_records_to_delete", len(records)
            ),
            "previewed_records": plan.get("previewed_records", len(records)),
            "records_truncated": plan.get("records_truncated", False),
            "table_wise_records": table_counts,
        },

        "approval": {
            "decision": (
                approval_row.get("decision", "pending")
                if approval_row else "pending"
            ),
            "reviewer_id": (
                approval_row.get("reviewer_id")
                if approval_row else None
            ),
            "reviewer_role": (
                approval_row.get("reviewer_role")
                if approval_row else None
            ),
            "reviewed_at": (
                approval_row.get("reviewed_at")
                if approval_row else None
            ),
        },

        "execution": {
            "execution_id": (
                execution.get("execution_id")
                if executed else None
            ),
            "status": execution_status,
            "dry_run": dry_run,
            "records_validated": execution.get(
                "records_validated", 0
            ),
            "records_deleted": execution.get("records_deleted", 0),
            "records_masked": execution.get("records_masked", 0),
            "table_wise_validated_records": execution.get(
                "table_counts", {}
            ),
            "executed_at": execution.get("executed_at"),
            "rollback_confirmed": (
                execution_status == "dry_run_rolled_back"
                and dry_run is True
            ),
            "message": execution.get(
                "message", "No execution record found"
            ),
        },

        "rag_erasure": {
            "rag_deleted_counts": execution.get("rag_deleted_counts", {}),
            "rag_probe_results": execution.get("rag_probe_results", []),
        },

        "audit": {
            "total_events": len(audit_events),
            "integrity": "valid" if integrity_valid else "invalid",
            "final_audit_hash": final_audit_hash,
            "actions": [
                event.get("action") for event in audit_events
            ],
            "events": audit_events,
        },
    }

    return report, None


MANDATORY_DISCLAIMER = (
    "IMPORTANT NOTICE & REGULATORY DISCLAIMER: This technical execution report is produced "
    "by the Lethexa compliance orchestration engine for operational logging and evidentiary "
    "documentation purposes only. It reflects the automated execution of defined technical "
    "actions (such as deletion, masking, or verification queries) across connected, "
    "user-configured databases at the recorded timestamp. Lethexa is a software tool, not a "
    "legal advisory body or an authorized accreditation agency. Generating this document does "
    "not constitute formal certification of compliance with the Digital Personal Data "
    "Protection Act (DPDP Act 2023), the European Union General Data Protection Regulation "
    "(GDPR), or any other global data protection statutes. Lethexa makes no representations "
    "or warranties regarding whether the underlying databases configured by the customer "
    "comprise the totality of personal data held by the Data Fiduciary. Final assessment of "
    "legal adequacy, regulatory reporting, retention conflicts, and lawful compliance rests "
    "exclusively with the customer's designated Data Protection Officer and qualified legal "
    "counsel."
)


def generate_evidence_pdf(request_id: str):
    """Render a 1-2 page zero-raw-PII ReportLab PDF evidence report for a DSR."""
    report, error = generate_evidence_report(request_id)
    if error:
        return None, error

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Lethexa Evidence Report - {request_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LethexaTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    section_style = ParagraphStyle(
        "LethexaSection",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "LethexaBody",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#334155"),
    )
    disclaimer_style = ParagraphStyle(
        "LethexaDisclaimer",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#475569"),
    )

    req = report["request"]
    ver = report["verification"]
    disc = report["discovery"]
    appr = report["approval"]
    exe = report["execution"]
    audit = report["audit"]

    elements = [
        Paragraph("Lethexa — DSR Execution Evidence Report", title_style),
        Paragraph(
            f"Report ID: <b>{report['report_id']}</b> | Generated (UTC): {report['generated_at']}",
            body_style,
        ),
        Spacer(1, 6),
        Paragraph("1. Request & Subject Summary (Zero Raw PII)", section_style),
    ]

    summary_rows = [
        ["Request ID", str(req.get("request_id", ""))],
        ["Request Type", str(req.get("request_type", ""))],
        ["Current Status", str(req.get("status", ""))],
        ["Subject ID (SHA-256)", str(req.get("subject_identifier_hash", "N/A"))],
        ["Created At", str(req.get("created_at", "N/A"))],
        ["Identity Verified", f"{ver.get('verified')} — {ver.get('message')}"],
        ["Approval Decision", f"{appr.get('decision')} (Role: {appr.get('reviewer_role')}, At: {appr.get('reviewed_at')})"],
        ["Execution Status", f"{exe.get('status')} (Dry Run: {exe.get('dry_run')}, Executed At: {exe.get('executed_at')})"],
    ]
    summary_table = Table(summary_rows, colWidths=[48 * mm, 126 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(summary_table)

    elements.append(Paragraph("2. Per-Table Row Impact Breakdown", section_style))
    discovered_counts = disc.get("table_wise_records", {}) or {}
    validated_counts = exe.get("table_wise_validated_records", {}) or {}
    all_tables = sorted(set(discovered_counts.keys()) | set(validated_counts.keys()))
    table_rows = [["Table Name", "Planned Rows", "Validated / Processed Rows"]]
    if all_tables:
        for tbl in all_tables:
            table_rows.append([
                tbl,
                str(discovered_counts.get(tbl, 0)),
                str(validated_counts.get(tbl, 0)),
            ])
    else:
        table_rows.append(["(No table records)", "0", "0"])

    impact_table = Table(table_rows, colWidths=[74 * mm, 50 * mm, 50 * mm])
    impact_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(impact_table)

    elements.append(Paragraph("3. Tamper-Evident Audit Ledger Integrity", section_style))
    audit_rows = [
        ["Chain Integrity", str(audit.get("integrity", "unknown")).upper()],
        ["Total Audit Events", str(audit.get("total_events", 0))],
        ["Final Audit Hash", str(audit.get("final_audit_hash") or "N/A")],
    ]
    audit_table = Table(audit_rows, colWidths=[48 * mm, 126 * mm])
    audit_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(audit_table)

    rag = report.get("rag_erasure", {})
    probes = rag.get("rag_probe_results") or []
    elements.append(Paragraph("4. Verifiable AI/RAG Erasure Proof (pgvector)", section_style))
    if probes:
        probe_rows = [["Probe Timestamp", "Query Vector Hash", "Meta Hits", "k-NN Hits", "Verified"]]
        for p in probes:
            probe_rows.append([
                str(p.get("probe_timestamp", "")),
                str(p.get("query_vector_hash", ""))[:20] + "...",
                str(p.get("metadata_hits", 0)),
                str(p.get("knn_hits", 0)),
                "PASS (0 hits)" if p.get("verified_erased") else "FAIL",
            ])
        rag_table = Table(probe_rows, colWidths=[48 * mm, 48 * mm, 24 * mm, 24 * mm, 30 * mm])
        rag_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(rag_table)
        elements.append(Spacer(1, 4))
        elements.append(
            Paragraph(
                str(probes[0].get("disclaimer", "")),
                disclaimer_style,
            )
        )
    else:
        elements.append(
            Paragraph(
                "No pgvector RAG embeddings were targeted or probed for this request. "
                "Retrieval verification applies only to configured vector stores and does "
                "not constitute LLM model weight unlearning.",
                body_style,
            )
        )

    elements.append(Spacer(1, 10))
    elements.append(Paragraph(MANDATORY_DISCLAIMER, disclaimer_style))

    doc.build(elements)
    return buffer.getvalue(), None