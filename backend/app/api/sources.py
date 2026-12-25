import base64
from datetime import datetime, timezone
import hashlib

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, status
import psycopg
from pydantic import BaseModel, Field

from app.core.config import JWT_SECRET
from app.core.security import require_admin, require_roles
from app.database import get_app_connection
from app.services.audit_logger import record_audit_event
from app.services.scan_history import persist_scan_run
from app.connectors.mongo_connector import (
    locate_mongo_subject,
    probe_mongo_read_only,
    scan_mongo_database,
)

router = APIRouter(prefix="/sources", tags=["Data Sources & Connections"])


def _get_fernet() -> Fernet:
    key_material = hashlib.sha256(str(JWT_SECRET).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def _has_org_id_column(cursor) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'data_sources' AND column_name = 'org_id'
        LIMIT 1
        """
    )
    return cursor.fetchone() is not None


def _require_sources_table(cursor):
    cursor.execute("SELECT to_regclass('public.data_sources') AS tbl")
    row = cursor.fetchone()
    if not row or not row.get("tbl"):
        raise HTTPException(
            status_code=503,
            detail=(
                "Table data_sources is not initialized. Run "
                "backend/migrations/007_data_sources.sql as PostgreSQL owner."
            ),
        )


def probe_postgres_read_only(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
) -> dict:
    """
    Connect to a target PostgreSQL database and verify:
      1. Connectivity
      2. Read-only enforcement (QA-01): session read-only + write probe blocked
      3. pgvector extension availability
    """
    is_supabase_pooler = host.strip().lower().endswith(".pooler.supabase.com")
    if is_supabase_pooler and "." not in user.strip():
        raise ValueError(
            "Supabase Shared Pooler requires the project ref in the username "
            "(for example: lethexa_reader.<project-ref>)."
        )

    conn = None
    try:
        is_local = host.strip().lower() in {"127.0.0.1", "localhost", "::1", "source-db"}
        connect_kwargs = {
            "host": host,
            "port": port,
            "dbname": dbname,
            "user": user,
            "password": password,
            "connect_timeout": 5,
        }
        if not is_local:
            connect_kwargs["sslmode"] = "require"

        conn = psycopg.connect(**connect_kwargs)
        conn.autocommit = False
        cur = conn.cursor()

        cur.execute("SHOW transaction_read_only")
        tx_ro = str(cur.fetchone()[0]).lower() == "on"

        # Check pgvector extension availability
        cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector' LIMIT 1")
        pgvector_available = cur.fetchone() is not None

        # Active canary write probe — must fail for a least-privilege SELECT-only role
        write_blocked = False
        try:
            cur.execute("CREATE TEMP TABLE __lethexa_ro_probe (id INT)")
            conn.rollback()
        except psycopg.Error:
            write_blocked = True
            conn.rollback()

        read_only_verified = tx_ro or write_blocked
        return {
            "connected": True,
            "transaction_read_only": tx_ro,
            "write_probe_blocked": write_blocked,
            "read_only_verified": read_only_verified,
            "pgvector_available": pgvector_available,
            "message": (
                "Connection verified: read-only enforced."
                if read_only_verified
                else "WARNING: Connected role has write privileges. Use a SELECT-only role."
            ),
        }
    finally:
        if conn:
            conn.close()


class SourceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    source_type: str = Field(default="POSTGRES", pattern="^(POSTGRES|PGVECTOR|S3|MONGODB)$")
    host: str = Field(default="127.0.0.1", max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = Field(default="", max_length=128)
    ro_username: str = Field(default="", max_length=128)
    ro_password: str = Field(default="", max_length=256)


class SourceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=128)
    source_type: str | None = Field(default=None, pattern="^(POSTGRES|PGVECTOR|S3|MONGODB)$")
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    db_name: str | None = Field(default=None, max_length=128)
    ro_username: str | None = Field(default=None, max_length=128)
    ro_password: str | None = Field(default=None, max_length=256)


@router.get("/")
def list_sources(current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR", "VIEWER"))):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            org_id = current_user.get("org_id")
            if org_id and _has_org_id_column(cursor):
                cursor.execute(
                    """
                    SELECT source_id::text, name, source_type, host, port, db_name,
                           ro_username, read_only_verified, pgvector_available,
                           last_checked_at, created_by, created_at
                    FROM data_sources
                    WHERE org_id = %s::uuid
                    ORDER BY created_at DESC
                    """,
                    (org_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT source_id::text, name, source_type, host, port, db_name,
                           ro_username, read_only_verified, pgvector_available,
                           last_checked_at, created_by, created_at
                    FROM data_sources
                    ORDER BY created_at DESC
                    """
                )
            sources = cursor.fetchall()
    return {"total": len(sources), "sources": sources}


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreateRequest, current_user=Depends(require_admin)):
    enc_password = encrypt_secret(payload.ro_password)
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            org_id = current_user.get("org_id")
            if org_id and _has_org_id_column(cursor):
                cursor.execute(
                    """
                    INSERT INTO data_sources
                        (org_id, name, source_type, host, port, db_name, ro_username, ro_password_enc, created_by)
                    VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING source_id::text, name, source_type, host, port, db_name,
                              ro_username, read_only_verified, pgvector_available, created_at
                    """,
                    (
                        org_id,
                        payload.name.strip(),
                        payload.source_type,
                        payload.host.strip(),
                        payload.port,
                        payload.db_name.strip(),
                        payload.ro_username.strip(),
                        enc_password,
                        current_user["email"],
                    ),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO data_sources
                        (name, source_type, host, port, db_name, ro_username, ro_password_enc, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING source_id::text, name, source_type, host, port, db_name,
                              ro_username, read_only_verified, pgvector_available, created_at
                    """,
                    (
                        payload.name.strip(),
                        payload.source_type,
                        payload.host.strip(),
                        payload.port,
                        payload.db_name.strip(),
                        payload.ro_username.strip(),
                        enc_password,
                        current_user["email"],
                    ),
                )
            source = cursor.fetchone()
            conn.commit()

    try:
        record_audit_event(
            request_id=source["source_id"],
            action="DATA_SOURCE_REGISTERED",
            actor=current_user["email"],
            details={"name": source["name"], "source_type": source["source_type"]},
        )
    except Exception:
        pass

    return {"message": "Data source registered", "source": source}


@router.post("/{source_id}/test-connection")
def test_source(source_id: str, current_user=Depends(require_roles("ADMIN", "REVIEWER"))):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            cursor.execute(
                """
                SELECT source_id::text, name, source_type, host, port, db_name,
                       ro_username, ro_password_enc
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            src = cursor.fetchone()
            if not src:
                raise HTTPException(status_code=404, detail="Data source not found")

    if src["source_type"] == "S3":
        return {
            "source_id": source_id,
            "connected": True,
            "read_only_verified": False,
            "pgvector_available": False,
            "message": "S3 bucket registered. Enforce IAM s3:ListBucket & s3:GetObject only.",
        }

    try:
        password = decrypt_secret(src["ro_password_enc"])
        if src["source_type"] == "MONGODB":
            probe = probe_mongo_read_only(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
            )
        else:
            probe = probe_postgres_read_only(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
            )
    except Exception as err:
        raise HTTPException(status_code=400, detail=f"Connection failed: {err}")

    now = datetime.now(timezone.utc)
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE data_sources
                SET read_only_verified = %s,
                    pgvector_available = %s,
                    last_checked_at = %s
                WHERE source_id = %s::uuid
                """,
                (probe["read_only_verified"], probe["pgvector_available"], now, source_id),
            )
            conn.commit()

    try:
        record_audit_event(
            request_id=source_id,
            action="DATA_SOURCE_TESTED",
            actor=current_user["email"],
            details={
                "read_only_verified": probe["read_only_verified"],
                "pgvector_available": probe["pgvector_available"],
            },
        )
    except Exception:
        pass

    return {"source_id": source_id, **probe, "checked_at": now.isoformat()}


@router.post("/{source_id}/scan")
def scan_registered_source(source_id: str, current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR"))):
    """Run read-only PII discovery against a registered PostgreSQL/pgvector data source."""
    from dataclasses import asdict
    import sys
    import time
    from pathlib import Path

    project_root = Path(__file__).resolve().parents[3]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from connectors.config import PostgresConfig
    from connectors.postgres import PostgresConnector
    from scanner.scan import scan_database

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            cursor.execute(
                """
                SELECT source_id::text, name, source_type, host, port, db_name,
                       ro_username, ro_password_enc
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            src = cursor.fetchone()
            if not src:
                raise HTTPException(status_code=404, detail="Data source not found")

    if src["source_type"] == "S3":
        raise HTTPException(status_code=400, detail="Use /discovery/s3-scan for S3 buckets")

    start = time.perf_counter()
    password = decrypt_secret(src["ro_password_enc"])

    if src["source_type"] == "MONGODB":
        try:
            probe = probe_mongo_read_only(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
            )
            if not probe["read_only_verified"]:
                raise HTTPException(status_code=403, detail="MongoDB read-only access could not be verified.")
            tables_scanned, columns_scanned, findings_payload = scan_mongo_database(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
                sample_size=100,
            )
            flagged_columns = len({(f["table"], f["column"]) for f in findings_payload})
        except HTTPException:
            raise
        except Exception as err:
            raise HTTPException(status_code=400, detail=f"MongoDB PII scan failed: {err}")

        duration = round(time.perf_counter() - start, 2)
        scan_id = persist_scan_run(
            source_id=source_id,
            source_name=src["name"],
            source_type="MONGODB",
            org_id=current_user.get("org_id") if isinstance(current_user, dict) else None,
            actor_email=current_user.get("email", "unknown") if isinstance(current_user, dict) else "unknown",
            tables_scanned=tables_scanned,
            columns_scanned=columns_scanned,
            findings=findings_payload,
            sample_size=100,
            duration_seconds=duration,
            read_only_verified=True,
        )
        try:
            record_audit_event(
                request_id=source_id,
                action="DATA_SOURCE_PII_SCANNED",
                actor=current_user["email"],
                details={
                    "source_name": src["name"],
                    "source_type": "MONGODB",
                    "scan_id": scan_id,
                    "tables_scanned": tables_scanned,
                    "columns_scanned": columns_scanned,
                    "flagged_columns_count": flagged_columns,
                },
            )
        except Exception:
            pass
        return {
            "source_id": source_id,
            "source_name": src["name"],
            "scan_id": scan_id,
            "scan_status": "completed",
            "schema": src["db_name"],
            "read_only_verified": True,
            "tables_scanned": tables_scanned,
            "columns_scanned": columns_scanned,
            "findings_count": len(findings_payload),
            "flagged_columns_count": flagged_columns,
            "duration_seconds": duration,
            "findings": findings_payload,
        }

    config = PostgresConfig(
        host=src["host"],
        port=int(src["port"]),
        dbname=src["db_name"],
        user=src["ro_username"],
        password=password,
    )

    try:
        with PostgresConnector(config) as db:
            check = db.test_connection()
            if not check.ok:
                raise HTTPException(status_code=503, detail="Source connection failed.")
            if not check.read_only_verified:
                raise HTTPException(status_code=403, detail="Read-only access could not be verified.")

            schema = db.get_schema()
            findings = scan_database(db, schema=schema, sample_size=100)
            tables_scanned = len(schema.tables)
            columns_scanned = sum(len(t.columns) for t in schema.tables)
            flagged_columns = len({(f.table, f.column) for f in findings})
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(status_code=400, detail=f"PII scan failed: {err}")

    duration = round(time.perf_counter() - start, 2)
    findings_payload = [asdict(f) for f in findings]
    scan_id = persist_scan_run(
        source_id=source_id,
        source_name=src["name"],
        source_type=src["source_type"],
        org_id=current_user.get("org_id") if isinstance(current_user, dict) else None,
        actor_email=current_user.get("email", "unknown") if isinstance(current_user, dict) else "unknown",
        tables_scanned=tables_scanned,
        columns_scanned=columns_scanned,
        findings=findings_payload,
        sample_size=100,
        duration_seconds=duration,
        read_only_verified=True,
    )

    try:
        record_audit_event(
            request_id=source_id,
            action="DATA_SOURCE_PII_SCANNED",
            actor=current_user["email"],
            details={
                "source_name": src["name"],
                "scan_id": scan_id,
                "tables_scanned": tables_scanned,
                "columns_scanned": columns_scanned,
                "flagged_columns_count": flagged_columns,
            },
        )
    except Exception:
        pass

    return {
        "source_id": source_id,
        "source_name": src["name"],
        "scan_id": scan_id,
        "scan_status": "completed",
        "read_only_verified": True,
        "tables_scanned": tables_scanned,
        "columns_scanned": columns_scanned,
        "findings_count": len(findings),
        "flagged_columns_count": flagged_columns,
        "duration_seconds": duration,
        "findings": findings_payload,
    }


class SourceLocateRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    request_id: str | None = Field(default=None, max_length=128)


@router.post("/{source_id}/locate")
def locate_subject_in_source(
    source_id: str,
    payload: SourceLocateRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    """
    Scan a registered PostgreSQL/pgvector data source (read-only) and locate
    all flagged tables/columns containing the DSR subject's email or phone.
    """
    from dataclasses import asdict
    import sys
    import time
    from pathlib import Path

    project_root = Path(__file__).resolve().parents[3]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from connectors.config import PostgresConfig
    from connectors.postgres import PostgresConnector
    from scanner.scan import scan_database
    from scanner.locate import locate_subject

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            cursor.execute(
                """
                SELECT source_id::text, name, source_type, host, port, db_name,
                       ro_username, ro_password_enc
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            src = cursor.fetchone()
            if not src:
                raise HTTPException(status_code=404, detail="Data source not found")

    if src["source_type"] == "S3":
        raise HTTPException(status_code=400, detail="Subject locator supports PostgreSQL/pgvector sources")

    start = time.perf_counter()
    password = decrypt_secret(src["ro_password_enc"])

    if src["source_type"] == "MONGODB":
        try:
            probe = probe_mongo_read_only(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
            )
            if not probe["read_only_verified"]:
                raise HTTPException(status_code=403, detail="MongoDB read-only access could not be verified.")
            tables_scanned, columns_scanned, findings_payload, matches = locate_mongo_subject(
                host=src["host"],
                port=int(src["port"]),
                dbname=src["db_name"],
                user=src["ro_username"],
                password=password,
                identifier=payload.identifier.strip(),
            )
            flagged_columns = len({(f["table"], f["column"]) for f in findings_payload})
            total_rows = sum(m["match_count"] for m in matches)
            columns_searched = flagged_columns
        except HTTPException:
            raise
        except Exception as err:
            raise HTTPException(status_code=400, detail=f"MongoDB locate failed: {err}")

        try:
            record_audit_event(
                request_id=payload.request_id or source_id,
                action="DSR_SUBJECT_LOCATED",
                actor=current_user["email"],
                details={
                    "source_name": src["name"],
                    "source_type": "MONGODB",
                    "tables_scanned": tables_scanned,
                    "columns_searched": columns_searched,
                    "total_matching_rows": total_rows,
                },
            )
        except Exception:
            pass
        return {
            "source_id": source_id,
            "source_name": src["name"],
            "request_id": payload.request_id,
            "scan_status": "completed",
            "schema": src["db_name"],
            "read_only_verified": True,
            "tables_scanned": tables_scanned,
            "columns_scanned": columns_scanned,
            "findings_count": len(findings_payload),
            "flagged_columns_count": flagged_columns,
            "columns_searched": columns_searched,
            "total_matching_rows": total_rows,
            "duration_seconds": round(time.perf_counter() - start, 2),
            "findings": findings_payload,
            "matches": matches,
        }

    config = PostgresConfig(
        host=src["host"],
        port=int(src["port"]),
        dbname=src["db_name"],
        user=src["ro_username"],
        password=password,
    )

    try:
        with PostgresConnector(config) as db:
            check = db.test_connection()
            if not check.ok:
                raise HTTPException(status_code=503, detail="Source connection failed.")
            if not check.read_only_verified:
                raise HTTPException(status_code=403, detail="Read-only access could not be verified.")

            schema = db.get_schema()
            findings = scan_database(db, schema=schema, sample_size=100)
            located = locate_subject(
                db=db,
                findings=findings,
                identifier=payload.identifier.strip(),
            )
            tables_scanned = len(schema.tables)
            columns_scanned = sum(len(t.columns) for t in schema.tables)
            flagged_columns = len({(f.table, f.column) for f in findings})
            matches = [asdict(m) for m in getattr(located, "matches", [])]
            total_rows = int(getattr(located, "total_rows", 0))
            columns_searched = int(getattr(located, "columns_searched", 0))
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(status_code=400, detail=f"Locate failed: {err}")

    try:
        record_audit_event(
            request_id=payload.request_id or source_id,
            action="DSR_SUBJECT_LOCATED",
            actor=current_user["email"],
            details={
                "source_name": src["name"],
                "tables_scanned": tables_scanned,
                "columns_searched": columns_searched,
                "total_matching_rows": total_rows,
            },
        )
    except Exception:
        pass

    return {
        "source_id": source_id,
        "source_name": src["name"],
        "request_id": payload.request_id,
        "scan_status": "completed",
        "read_only_verified": True,
        "tables_scanned": tables_scanned,
        "columns_scanned": columns_scanned,
        "findings_count": len(findings),
        "flagged_columns_count": flagged_columns,
        "columns_searched": columns_searched,
        "total_matching_rows": total_rows,
        "duration_seconds": round(time.perf_counter() - start, 2),
        "findings": [asdict(f) for f in findings],
        "matches": matches,
    }


@router.patch("/{source_id}")
def update_source(
    source_id: str,
    payload: SourceUpdateRequest,
    current_user=Depends(require_admin),
):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            cursor.execute(
                """
                SELECT source_id::text, name, source_type, host, port, db_name,
                       ro_username, ro_password_enc
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            existing = cursor.fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="Data source not found")

            new_name = payload.name.strip() if payload.name is not None else existing["name"]
            new_type = payload.source_type if payload.source_type is not None else existing["source_type"]
            new_host = payload.host.strip() if payload.host is not None else existing["host"]
            new_port = payload.port if payload.port is not None else existing["port"]
            new_db = payload.db_name.strip() if payload.db_name is not None else existing["db_name"]
            new_user = payload.ro_username.strip() if payload.ro_username is not None else existing["ro_username"]
            new_pw_enc = (
                encrypt_secret(payload.ro_password)
                if payload.ro_password
                else existing["ro_password_enc"]
            )

            cursor.execute(
                """
                UPDATE data_sources
                SET name = %s,
                    source_type = %s,
                    host = %s,
                    port = %s,
                    db_name = %s,
                    ro_username = %s,
                    ro_password_enc = %s,
                    read_only_verified = FALSE
                WHERE source_id = %s::uuid
                RETURNING source_id::text, name, source_type, host, port, db_name,
                          ro_username, read_only_verified, pgvector_available, last_checked_at, created_at
                """,
                (new_name, new_type, new_host, new_port, new_db, new_user, new_pw_enc, source_id),
            )
            updated = cursor.fetchone()
            conn.commit()

    try:
        record_audit_event(
            request_id=source_id,
            action="DATA_SOURCE_UPDATED",
            actor=current_user["email"],
            details={"name": updated["name"], "source_type": updated["source_type"]},
        )
    except Exception:
        pass

    return {"message": "Data source updated", "source": updated}


@router.delete("/{source_id}")
def delete_source(source_id: str, current_user=Depends(require_admin)):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_sources_table(cursor)
            cursor.execute(
                "DELETE FROM data_sources WHERE source_id = %s::uuid RETURNING source_id::text",
                (source_id,),
            )
            deleted = cursor.fetchone()
            if not deleted:
                raise HTTPException(status_code=404, detail="Data source not found")
            conn.commit()
    return {"message": "Data source removed", "source_id": source_id}
