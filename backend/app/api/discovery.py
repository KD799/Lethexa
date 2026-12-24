
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from urllib.parse import urlparse
from dataclasses import asdict
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from psycopg import Error as PostgresError

from app.core.security import require_roles
from app.services.s3_pii_scanner import detect_pii
from app.services.scan_history import (
    get_latest_findings,
    list_scan_runs,
    persist_scan_run,
)
from app.connectors.s3_connector import S3Connector

PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env", override=False)

from connectors.config import PostgresConfig
from connectors.postgres import PostgresConnector
from scanner.scan import scan_database
from scanner.locate import locate_subject
from detectors.ner_detector import detect_unstructured_pii

router = APIRouter(
    prefix="/discovery",
    tags=["PII Discovery"],
)


class PIIScanRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100000)


class UnstructuredScanRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=200)


class S3ScanRequest(BaseModel):
    bucket_name: str = Field(min_length=3, max_length=255)
    endpoint_url: Optional[str] = "http://127.0.0.1:5000"

    @field_validator("bucket_name")
    @classmethod
    def validate_bucket_name(cls, value):
        value = value.strip()
        if not value or any(char.isspace() for char in value):
            raise ValueError("Invalid bucket name")
        return value

    @field_validator("endpoint_url")
    @classmethod
    def validate_endpoint_url(cls, value):
        if value is None:
            return value

        parsed = urlparse(value)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("Endpoint must use HTTP or HTTPS")

        if not parsed.hostname:
            raise ValueError("Invalid endpoint URL")

        if parsed.username or parsed.password:
            raise ValueError(
                "Credentials must not be embedded in endpoint URLs"
            )

        return value


class LocateRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    category: Optional[str] = None

    @field_validator("identifier")
    @classmethod
    def validate_identifier(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Identifier cannot be empty")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value):
        if value is None:
            return value
        value = value.strip().upper()
        return value or None


@router.post("/scan")
def scan_pii(
    request: PIIScanRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    result = detect_pii(request.text)

    return {
        "module": "CyberShield PII Discovery",
        "scan_status": "completed",
        "result": result,
    }


@router.post("/unstructured-scan")
def scan_unstructured_pii(
    request: UnstructuredScanRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    """Scan free-text strings using Presidio NER with regex fallback (NFR 5.3)."""
    result = detect_unstructured_pii(request.texts)
    return {
        "module": "LETHEXA Unstructured NER Discovery",
        "scan_status": "completed",
        "engine": result["engine"],
        "texts_received": len(request.texts),
        "findings": result["findings"],
    }


@router.get("/scan-history")
def get_scan_history(
    source_id: Optional[str] = None,
    limit: int = 20,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR", "VIEWER")),
):
    """Return recent persisted PII discovery scan runs (metadata only)."""
    return list_scan_runs(source_id=source_id, limit=limit)


@router.get("/findings/latest")
def get_latest_scan_findings(
    source_id: Optional[str] = None,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR", "VIEWER")),
):
    """Return the latest persisted scan run and its findings for the Data Map."""
    return get_latest_findings(source_id=source_id)


@router.post("/s3-scan")
def scan_s3_bucket(
    request: S3ScanRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    connector = S3Connector(endpoint_url=request.endpoint_url)

    try:
        files = connector.list_files(request.bucket_name)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Unable to list files in the requested bucket.",
        )

    supported_extensions = (".txt", ".csv", ".json", ".log")
    scan_results = []

    for file in files:
        file_name = file["file_name"]

        if not file_name.lower().endswith(supported_extensions):
            scan_results.append({
                "file_name": file_name,
                "scan_status": "skipped",
                "reason": "Unsupported file format",
            })
            continue

        try:
            content = connector.read_file(
                request.bucket_name,
                file_name,
            )
            result = detect_pii(content)

            scan_results.append({
                "file_name": file_name,
                "scan_status": "completed",
                "contains_pii": result["contains_pii"],
                "total_pii_categories": result["total_pii_categories"],
                "findings": result["findings"],
            })

        except ValueError:
            scan_results.append({
                "file_name": file_name,
                "scan_status": "failed",
                "reason": "Unable to read file",
            })

    scanned_files = sum(
        1 for item in scan_results
        if item["scan_status"] == "completed"
    )

    files_with_pii = sum(
        1 for item in scan_results
        if item.get("contains_pii") is True
    )

    return {
        "module": "CyberShield S3 PII Discovery",
        "bucket_name": request.bucket_name,
        "total_files": len(files),
        "scanned_files": scanned_files,
        "files_with_pii": files_with_pii,
        "results": scan_results,
    }


@router.post("/database-scan")
def scan_source_database(
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    start_time = time.perf_counter()

    try:
        config = PostgresConfig.from_env()

        with PostgresConnector(config) as db:
            connection_check = db.test_connection()

            if not connection_check.ok:
                raise HTTPException(
                    status_code=503,
                    detail="Source database connection failed.",
                )

            if not connection_check.read_only_verified:
                raise HTTPException(
                    status_code=403,
                    detail="Read-only access could not be verified.",
                )

            schema = db.get_schema()

            findings = scan_database(
                db,
                schema=schema,
                sample_size=100,
            )

            tables_scanned = len(schema.tables)
            columns_scanned = sum(
                len(table.columns) for table in schema.tables
            )

            flagged_columns = len({
                (finding.table, finding.column)
                for finding in findings
            })

            duration = round(time.perf_counter() - start_time, 2)
            findings_payload = [asdict(finding) for finding in findings]
            scan_id = persist_scan_run(
                source_id=None,
                source_name="configured-postgresql",
                source_type="POSTGRES",
                org_id=current_user.get("org_id") if isinstance(current_user, dict) else None,
                actor_email=current_user.get("email", "unknown") if isinstance(current_user, dict) else "unknown",
                tables_scanned=tables_scanned,
                columns_scanned=columns_scanned,
                findings=findings_payload,
                sample_size=100,
                duration_seconds=duration,
                read_only_verified=True,
            )

            return {
                "module": "LETHEXA PostgreSQL Discovery",
                "scan_id": scan_id,
                "scan_status": "completed",
                "schema": "public",
                "read_only_verified": True,
                "tables_scanned": tables_scanned,
                "columns_scanned": columns_scanned,
                "findings_count": len(findings),
                "flagged_columns_count": flagged_columns,
                "sample_size": 100,
                "duration_seconds": duration,
                "findings": findings_payload,
            }

    except HTTPException:
        raise

    except PostgresError as error:
        print(
            f"DISCOVERY DATABASE ERROR: {type(error).__name__}: {error}",
            flush=True,
        )
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL discovery scan failed.",
        )

    except (KeyError, ValueError) as error:
        print(
            f"DISCOVERY CONFIGURATION ERROR: {type(error).__name__}: {error}",
            flush=True,
        )
        raise HTTPException(
            status_code=503,
            detail="Source database configuration or scan is invalid.",
        )


@router.post("/locate")
def locate_pii_subject(
    request: LocateRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    try:
        with PostgresConnector(PostgresConfig.from_env()) as db:
            findings = scan_database(db)

            result = locate_subject(
                db=db,
                findings=findings,
                identifier=request.identifier,
                category=request.category,
            )

            return {
                "module": "CyberShield PII Subject Locator",
                "status": "completed",
                "category": result.category,
                "columns_searched": result.columns_searched,
                "total_matching_rows": result.total_rows,
                "matches": [
                    {
                        "table": match.table,
                        "column": match.column,
                        "match_count": match.match_count,
                        "key_columns": match.key_columns,
                        "keys": [
                            list(key) for key in match.keys
                        ],
                    }
                    for match in result.matches
                ],
            }

    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid subject locator request.",
        )

    except PostgresError:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to the PostgreSQL scanning database.",
        )
