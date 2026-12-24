"""
PRD v2.0 Section 7.1 Release Gate: Zero Raw PII Leakage Check.

Scans metadata and audit tables in `lethexa_app` to verify that raw customer
PII (emails, phones, PAN, Aadhaar, credit cards, IP addresses) from discovery
scans has NOT been persisted into the application datastore.

Never prints raw matched values — reports only table, column, category, count.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(PROJECT_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.database import get_app_connection
from detectors.rules import detect

# Tables and columns expected to hold metadata only (no raw customer PII).
# Operator/admin identity columns (e.g., actor_email, reviewer_email) are excluded.
TARGETS: dict[str, list[str]] = {
    "public.pii_scan_runs": ["source_name", "source_type"],
    "public.pii_scan_findings": ["table_name", "column_name", "category", "reason"],
    "public.pii_finding_reviews": [
        "source_name",
        "schema_name",
        "table_name",
        "column_name",
        "category",
        "detection_reason",
        "reviewer_notes",
    ],
    "public.pii_finding_review_events": [
        "source_name",
        "schema_name",
        "table_name",
        "column_name",
        "status",
        "reviewer_notes",
    ],
    "public.dsr_deletion_plans": ["plan_data"],
    "public.dsr_executions": ["execution_data"],
    "public.dsr_audit_events": ["action", "details"],
}


def _iter_strings(value):
    if value is None:
        return
    if isinstance(value, str):
        # Split on whitespace/punctuation to catch inline tokens inside prose/JSON
        for raw_tok in value.replace(",", " ").replace(";", " ").split():
            tok = raw_tok.strip("\"'()[]{}:")
            if tok:
                yield tok
        return
    if isinstance(value, dict):
        for v in value.values():
            yield from _iter_strings(v)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_strings(item)
        return


def main() -> int:
    findings: list[tuple[str, str, str, int]] = []
    scanned_tables = 0
    scanned_rows = 0

    try:
        with get_app_connection() as conn:
            with conn.cursor() as cursor:
                for table, cols in TARGETS.items():
                    cursor.execute("SELECT to_regclass(%s) AS tbl", (table,))
                    reg = cursor.fetchone()
                    exists = bool(
                        reg and (reg["tbl"] if isinstance(reg, dict) else reg[0])
                    )
                    if not exists:
                        print(f"[SKIP] {table} (table not present)")
                        continue

                    cursor.execute(f"SELECT {', '.join(cols)} FROM {table}")
                    rows = cursor.fetchall()
                    scanned_tables += 1
                    scanned_rows += len(rows)

                    counts: dict[tuple[str, str], int] = {}
                    for row in rows:
                        for col in cols:
                            val = row[col] if isinstance(row, dict) else row[cols.index(col)]
                            if isinstance(val, (dict, list)):
                                val = json.dumps(val, default=str)
                            for tok in _iter_strings(val):
                                for cat in detect(tok):
                                    counts[(col, cat)] = counts.get((col, cat), 0) + 1

                    if counts:
                        for (col, cat), cnt in sorted(counts.items()):
                            findings.append((table, col, cat, cnt))
                            print(f"[FLAG] {table}.{col} -> {cat} ({cnt} token hits)")
                    else:
                        print(f"[PASS] {table} ({len(rows)} rows scanned, 0 PII hits)")
    except Exception as exc:
        print(f"[ERROR] Unable to connect to lethexa_app: {type(exc).__name__}: {exc}")
        return 2

    print("\n--- ZERO-RAW-PII GATE SUMMARY ---")
    print(f"Tables scanned : {scanned_tables}")
    print(f"Rows scanned   : {scanned_rows}")
    print(f"Total flagged  : {sum(c for _, _, _, c in findings)}")

    if findings:
        print("GATE STATUS    : FAIL (review flagged columns above)")
        return 1

    print("GATE STATUS    : PASS (0 raw PII tokens detected)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
