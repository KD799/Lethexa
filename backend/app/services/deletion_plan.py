
import sys
from pathlib import Path

from dotenv import load_dotenv
from psycopg import Error as PostgresError

from app.services.dsr_engine import (
    requests_store,
    get_request_by_id,
)
from app.services.audit_logger import record_audit_event
from app.services.persistence import (
    save_deletion_plan,
    get_deletion_plan as get_persisted_deletion_plan,
    update_request_status,
)


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Load root .env without overwriting existing environment variables.
load_dotenv(PROJECT_ROOT / ".env", override=False)


# ==========================================
# CONNECTORS AND SCANNER
# ==========================================

# Root-level read-only scanner connectors.
from connectors.config import PostgresConfig
from connectors.postgres import PostgresConnector

from scanner.scan import scan_database
from scanner.locate import locate_subject

# Backend deletion executor and dependency expansion.
from app.connectors.executor import connect_executor
from app.connectors.dependency import expand_deletion_records


# ==========================================
# TEMPORARY CACHE AND SAFETY LIMITS
# ==========================================

deletion_plans_store = {}

MAX_DIRECT_KEYS = 5000


# ==========================================
# GENERATE DELETION PREVIEW
# ==========================================

def generate_deletion_plan(request_id: str):
    """
    Generate a dependency-aware deletion preview.

    1. Retrieve the DSR request.
    2. Scan the source database using read-only access.
    3. Locate matching PII records.
    4. Expand foreign-key dependencies.
    5. Persist the preview.

    This function does not permanently delete records.
    """

    request_record = get_request_by_id(request_id)

    if request_record is None:
        return None, "Request not found"

    if request_record.get("request_type") != "deletion":
        return None, "Only deletion requests can generate a preview"

    if request_record.get("status") not in ("verified", "located"):
        return None, "Identity verification is required first"

    direct_records = []

    try:
        # ======================================
        # STEP 1: LOCATE DIRECT MATCHES
        # ======================================

        with PostgresConnector(PostgresConfig.from_env()) as db:

            findings = scan_database(db)

            result = locate_subject(
                db=db,
                findings=findings,
                identifier=request_record["email"],
                category="EMAIL",
                max_keys=MAX_DIRECT_KEYS,
            )

            for match in result.matches:

                for key in match.keys:

                    reference = {
                        column: value
                        for column, value in zip(
                            match.key_columns,
                            key,
                        )
                    }

                    direct_records.append({
                        "table": match.table,
                        "record_reference": reference,
                    })

        # ======================================
        # STEP 2: REMOVE DUPLICATE REFERENCES
        # ======================================

        unique_records = {}

        for record in direct_records:

            key = (
                record["table"],
                tuple(
                    sorted(
                        record["record_reference"].items()
                    )
                ),
            )

            unique_records[key] = record

        direct_records = list(unique_records.values())

        if not direct_records:
            return None, (
                "No matching records were found for this request"
            )

        # ======================================
        # STEP 3: CHECK SCANNER SAFETY LIMIT
        # ======================================

        if any(
            len(match.keys) >= MAX_DIRECT_KEYS
            for match in result.matches
        ):
            return None, (
                "The number of matching records reached the safety limit. "
                "The preview was not created because it may be incomplete."
            )

        # ======================================
        # STEP 4: EXPAND FK DEPENDENCIES
        # ======================================

        # The executor performs restricted SELECT operations
        # during dependency discovery. No DELETE occurs here.

        conn = connect_executor()

        try:
            expanded_records = expand_deletion_records(
                conn,
                direct_records,
            )
        finally:
            conn.rollback()
            conn.close()

        if not expanded_records:
            return None, (
                "Dependency discovery returned no records"
            )

        # ======================================
        # STEP 5: BUILD DELETION PREVIEW
        # ======================================

        TABLE_RETENTION_POLICIES = {
            "payments": "MASK_ANONYMIZE",
        }

        RULE_8_3_RETENTION_TABLES = {
            "app_logs": (
                "DPDP Rule 8(3) requires retaining personal data, traffic data, "
                "and processing logs for at least 1 year for specified purposes. "
                "Confirm with legal counsel before hard deletion."
            ),
            "delivery_logs": (
                "DPDP Rule 8(3) may require retaining processing/delivery logs "
                "for at least 1 year. Confirm with legal counsel before hard deletion."
            ),
        }

        preview_records = []
        retention_warnings = []

        for record in expanded_records:
            table_name = record["table"]
            retention_policy = TABLE_RETENTION_POLICIES.get(
                table_name,
                "HARD_DELETE",
            )
            proposed_action = (
                "MASK_ANONYMIZE"
                if retention_policy == "MASK_ANONYMIZE"
                else "DELETE"
            )
            rule_warning = RULE_8_3_RETENTION_TABLES.get(table_name)
            if rule_warning and table_name not in {w["table"] for w in retention_warnings}:
                retention_warnings.append({
                    "table": table_name,
                    "rule": "DPDP Rule 8(3)",
                    "warning": rule_warning,
                })

            preview_records.append({
                "system": "PostgreSQL",
                "table": table_name,
                "record_reference": record["record_reference"],
                "related_record": record["related_record"],
                "deletion_order": record["deletion_order"],
                "retention_policy": retention_policy,
                "proposed_action": proposed_action,
                "retention_warning": rule_warning,
            })

        deletion_plan = {
            "request_id": request_id,
            "status": "preview",
            "direct_matching_rows": result.total_rows,
            "total_records_to_delete": len(preview_records),
            "previewed_records": len(preview_records),
            "records_truncated": False,
            "retention_warnings": retention_warnings,
            "records": preview_records,
            "dry_run": True,
            "message": (
                "Dependency-aware preview generated. "
                "No database records have been deleted."
            ),
        }

        # ======================================
        # STEP 6: SAVE PREVIEW
        # ======================================

        save_deletion_plan(
            request_id,
            deletion_plan,
        )

        deletion_plans_store[request_id] = deletion_plan

        # ======================================
        # STEP 7: UPDATE REQUEST STATUS
        # ======================================

        update_request_status(
            request_id,
            "located",
        )

        request_record["status"] = "located"
        requests_store[request_id] = request_record

        # ======================================
        # STEP 8: AUDIT LOGGING
        # ======================================

        record_audit_event(
            request_id=request_id,
            action="PII_RECORDS_LOCATED",
            actor="locator-service",
            details=(
                f"Located {result.total_rows} direct matching rows "
                f"across {result.columns_searched} flagged columns"
            ),
        )

        record_audit_event(
            request_id=request_id,
            action="DELETION_PREVIEW_CREATED",
            actor="deletion-service",
            details=(
                "Dependency-aware preview contains "
                f"{len(preview_records)} record references"
            ),
        )

        return deletion_plan, None

    except (ValueError, RuntimeError) as error:
        return None, str(error)

    except PostgresError:
        return None, (
            "A PostgreSQL operation failed while generating the preview"
        )


# ==========================================
# RETRIEVE DELETION PREVIEW
# ==========================================

def get_deletion_plan(request_id: str):
    """
    Retrieve a persisted deletion preview.

    PostgreSQL remains the permanent source of preview data.
    """

    persisted_record = get_persisted_deletion_plan(request_id)

    if persisted_record is None:
        deletion_plans_store.pop(request_id, None)
        return None

    deletion_plan = persisted_record.get("plan_data")

    if deletion_plan is None:
        return None

    deletion_plans_store[request_id] = deletion_plan

    return deletion_plan
