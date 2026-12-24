from fastapi import APIRouter, Depends, HTTPException, Query
import psycopg
from pydantic import BaseModel, Field

from app.api.sources import decrypt_secret
from app.connectors.executor import connect_executor
from app.connectors.pgvector_connector import (
    delete_customer_vectors,
    deterministic_embedding,
    format_vector_literal,
    query_rag_chunks,
)
from app.core.security import require_roles
from app.database import get_app_connection
from app.database.connection import get_source_connection
from app.services.audit_logger import record_audit_event
from app.services.rag_probe import run_rag_canary_probe

router = APIRouter(prefix="/rag", tags=["AI/RAG Retrieval"])


def _connect_source_or_default(source_id: str | None):
    if not source_id:
        return get_source_connection()

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT host, port, db_name, ro_username, ro_password_enc, source_type
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            src = cursor.fetchone()
            if not src:
                raise HTTPException(status_code=404, detail="Data source not found")
            if src["source_type"] == "S3":
                raise HTTPException(status_code=400, detail="AI/RAG requires a PostgreSQL/pgvector source")

    host = src["host"].strip()
    is_local = host.lower() in {"127.0.0.1", "localhost", "::1", "source-db"}
    kwargs = {
        "host": host,
        "port": int(src["port"]),
        "dbname": src["db_name"],
        "user": src["ro_username"],
        "password": decrypt_secret(src["ro_password_enc"]),
        "connect_timeout": 5,
    }
    if not is_local:
        kwargs["sslmode"] = "require"
    return psycopg.connect(**kwargs)


class CanaryProbeRequest(BaseModel):
    customer_id: int = Field(ge=1)
    subject_token: str = Field(min_length=2, max_length=255)
    source_id: str | None = Field(default=None)
    similarity_threshold: float = Field(default=0.75, ge=0.0, le=1.0)


class VectorEraseRequest(BaseModel):
    customer_id: int = Field(ge=1)
    subject_token: str = Field(min_length=2, max_length=255)
    source_id: str | None = Field(default=None)
    executor_username: str | None = Field(default=None, max_length=128)
    executor_password: str | None = Field(default=None, max_length=256)
    confirm_erase: bool = False
    similarity_threshold: float = Field(default=0.75, ge=0.0, le=1.0)


def _connect_executor_for_source(
    source_id: str | None,
    executor_username: str | None,
    executor_password: str | None,
):
    if not source_id:
        return connect_executor()

    if not executor_username or not executor_password:
        raise HTTPException(
            status_code=400,
            detail=(
                "Provide scoped executor credentials (username + password) "
                "to erase vectors on a remote registered source. "
                "Credentials are used for this request only and never stored."
            ),
        )

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT host, port, db_name, source_type
                FROM data_sources
                WHERE source_id = %s::uuid
                """,
                (source_id,),
            )
            src = cursor.fetchone()
            if not src:
                raise HTTPException(status_code=404, detail="Data source not found")
            if src["source_type"] == "S3":
                raise HTTPException(status_code=400, detail="AI/RAG requires a PostgreSQL/pgvector source")

    host = src["host"].strip()
    is_supabase_pooler = host.lower().endswith(".pooler.supabase.com")
    if is_supabase_pooler and "." not in executor_username.strip():
        raise HTTPException(
            status_code=400,
            detail=(
                "Supabase Shared Pooler requires the project ref in the executor username "
                "(for example: lethexa_executor.<project-ref>)."
            ),
        )

    is_local = host.lower() in {"127.0.0.1", "localhost", "::1", "source-db"}
    kwargs = {
        "host": host,
        "port": int(src["port"]),
        "dbname": src["db_name"],
        "user": executor_username.strip(),
        "password": executor_password,
        "connect_timeout": 5,
    }
    if not is_local:
        kwargs["sslmode"] = "require"
    return psycopg.connect(**kwargs)


@router.get("/query")
def search_rag_knowledge_base(
    q: str = Query(..., min_length=2, max_length=300),
    customer_id: int | None = Query(default=None),
    source_id: str | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=20),
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR", "VIEWER")),
):
    conn = None
    try:
        conn = _connect_source_or_default(source_id)
        matches = query_rag_chunks(conn, query_text=q, customer_id=customer_id, limit=limit)
        return {
            "query": q,
            "source_id": source_id,
            "total_matches": len(matches),
            "matches": matches,
        }
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"RAG query failed: {err}")
    finally:
        if conn:
            conn.close()


@router.post("/canary-probe")
def execute_canary_probe(
    payload: CanaryProbeRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    conn = None
    try:
        conn = _connect_source_or_default(payload.source_id)
        probe = run_rag_canary_probe(
            conn,
            customer_id=payload.customer_id,
            subject_token=payload.subject_token,
            similarity_threshold=payload.similarity_threshold,
        )
        try:
            record_audit_event(
                request_id=payload.source_id or f"CUST-{payload.customer_id}",
                action="RAG_CANARY_PROBE_COMPLETED",
                actor=current_user["email"],
                details={
                    "customer_id": payload.customer_id,
                    "query_vector_hash": probe["query_vector_hash"],
                    "metadata_hits": probe["metadata_hits"],
                    "chunk_hits": probe["chunk_hits"],
                    "knn_hits": probe["knn_hits"],
                    "verified_erased": probe["verified_erased"],
                },
            )
        except Exception:
            pass
        return probe
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"Canary probe failed: {err}")
    finally:
        if conn:
            conn.close()


@router.post("/erase")
def erase_customer_rag_vectors(
    payload: VectorEraseRequest,
    current_user=Depends(require_roles("ADMIN", "REVIEWER")),
):
    """
    FR-13: Atomically delete pgvector embeddings and source chunks for a customer
    inside a single SQL transaction, commit, and immediately run a post-erasure
    QA-09 canary probe to prove zero residual hits.
    """
    if payload.confirm_erase is not True:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation required: set confirm_erase=true.",
        )

    conn = None
    try:
        conn = _connect_executor_for_source(
            payload.source_id,
            payload.executor_username,
            payload.executor_password,
        )
        conn.autocommit = False
        cur = conn.cursor()
        try:
            deleted = delete_customer_vectors(cur, payload.customer_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()

        probe = run_rag_canary_probe(
            conn,
            customer_id=payload.customer_id,
            subject_token=payload.subject_token,
            similarity_threshold=payload.similarity_threshold,
        )

        try:
            record_audit_event(
                request_id=payload.source_id or f"CUST-{payload.customer_id}",
                action="RAG_VECTORS_ERASED",
                actor=current_user["email"],
                details={
                    "customer_id": payload.customer_id,
                    **deleted,
                    "verified_erased": probe["verified_erased"],
                },
            )
            record_audit_event(
                request_id=payload.source_id or f"CUST-{payload.customer_id}",
                action="RAG_CANARY_PROBE_COMPLETED",
                actor=current_user["email"],
                details={
                    "customer_id": payload.customer_id,
                    "query_vector_hash": probe["query_vector_hash"],
                    "metadata_hits": probe["metadata_hits"],
                    "chunk_hits": probe["chunk_hits"],
                    "knn_hits": probe["knn_hits"],
                    "verified_erased": probe["verified_erased"],
                },
            )
        except Exception:
            pass

        return {
            "status": "erased_and_verified" if probe["verified_erased"] else "residual_found",
            "customer_id": payload.customer_id,
            "deleted": deleted,
            "probe": probe,
        }
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"RAG vector erasure failed: {err}")
    finally:
        if conn:
            conn.close()


@router.get("/seed-sql")
def get_rag_seed_sql(
    current_user=Depends(require_roles("ADMIN", "REVIEWER", "OPERATOR")),
):
    """Return ready-to-run SQL with deterministic 384-dim vectors for Supabase SQL Editor."""
    items = [
        (1, "kyc_note", "Customer Arjun Rao (arjun.rao1@example.net) submitted PAN CDJPR1707V for KYC verification."),
        (2, "support_ticket", "Ticket for Sneha Kumar (sneha.kumar2@example.net): requested address update in Bengaluru."),
        (3, "support_ticket", "Ticket for Sanjay Pillai (sanjay.pillai3@example.net): billing inquiry for Ahmedabad order."),
    ]
    lines = [
        "CREATE EXTENSION IF NOT EXISTS vector;",
        "",
        "CREATE TABLE IF NOT EXISTS public.rag_document_chunks (",
        "    chunk_id SERIAL PRIMARY KEY,",
        "    customer_id INTEGER NOT NULL,",
        "    source_type TEXT NOT NULL DEFAULT 'support_ticket',",
        "    chunk_text TEXT NOT NULL,",
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP",
        ");",
        "",
        "CREATE TABLE IF NOT EXISTS public.rag_embeddings (",
        "    id SERIAL PRIMARY KEY,",
        "    chunk_id INTEGER NOT NULL REFERENCES public.rag_document_chunks(chunk_id) ON DELETE CASCADE,",
        "    customer_id INTEGER NOT NULL,",
        "    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,",
        "    embedding VECTOR(384) NOT NULL,",
        "    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP",
        ");",
        "",
    ]
    for cid, stype, text in items:
        vec = format_vector_literal(deterministic_embedding(text))
        safe_text = text.replace("'", "''")
        lines.append(
            f"WITH ins AS (INSERT INTO public.rag_document_chunks (customer_id, source_type, chunk_text) "
            f"VALUES ({cid}, '{stype}', '{safe_text}') RETURNING chunk_id) "
            f"INSERT INTO public.rag_embeddings (chunk_id, customer_id, metadata, embedding) "
            f"SELECT chunk_id, {cid}, '{{\"customer_id\": {cid}, \"source_type\": \"{stype}\"}}'::jsonb, '{vec}'::vector FROM ins;"
        )
    lines.extend([
        "",
        "ALTER TABLE public.rag_document_chunks DISABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.rag_embeddings DISABLE ROW LEVEL SECURITY;",
        "GRANT USAGE ON SCHEMA public TO lethexa_reader;",
        "GRANT SELECT ON public.rag_document_chunks, public.rag_embeddings TO lethexa_reader;",
        "-- Optional: grant scoped DELETE to your executor role for live FR-13 erasure:",
        "-- GRANT USAGE ON SCHEMA public TO lethexa_executor;",
        "-- GRANT SELECT, DELETE ON public.rag_document_chunks, public.rag_embeddings TO lethexa_executor;",
    ])
    return {"sql": "\n".join(lines)}
