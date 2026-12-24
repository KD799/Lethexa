import hashlib
import math
from typing import Iterable


VECTOR_DIM = 384


def deterministic_embedding(text: str, dim: int = VECTOR_DIM) -> list[float]:
    """
    Generate a deterministic unit-normalized 384-dim embedding from text
    so semantic similarity & canary probes work offline without external APIs.
    """
    raw = (text or "").strip().lower().encode("utf-8")
    values: list[float] = []
    counter = 0
    while len(values) < dim:
        digest = hashlib.sha256(raw + counter.to_bytes(4, "big")).digest()
        for i in range(0, len(digest), 2):
            if len(values) >= dim:
                break
            chunk = int.from_bytes(digest[i : i + 2], "big", signed=False)
            values.append((chunk / 32767.5) - 1.0)
        counter += 1

    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [round(v / norm, 6) for v in values]


def format_vector_literal(vec: Iterable[float]) -> str:
    return "[" + ",".join(f"{float(v):.6f}" for v in vec) + "]"


def query_rag_chunks(conn, query_text: str, customer_id: int | None = None, limit: int = 5) -> list[dict]:
    """Query pgvector for top-k matching synthetic RAG chunks."""
    vec_literal = format_vector_literal(deterministic_embedding(query_text))
    if customer_id is not None:
        sql = """
            SELECT e.id, e.chunk_id, e.customer_id, c.source_type, c.chunk_text,
                   1 - (e.embedding <=> %s::vector) AS similarity
            FROM public.rag_embeddings e
            JOIN public.rag_document_chunks c ON c.chunk_id = e.chunk_id
            WHERE e.customer_id = %s
            ORDER BY e.embedding <=> %s::vector ASC
            LIMIT %s
        """
        params = (vec_literal, customer_id, vec_literal, limit)
    else:
        sql = """
            SELECT e.id, e.chunk_id, e.customer_id, c.source_type, c.chunk_text,
                   1 - (e.embedding <=> %s::vector) AS similarity
            FROM public.rag_embeddings e
            JOIN public.rag_document_chunks c ON c.chunk_id = e.chunk_id
            ORDER BY e.embedding <=> %s::vector ASC
            LIMIT %s
        """
        params = (vec_literal, vec_literal, limit)

    rows = conn.execute(sql, params).fetchall()
    results = []
    for row in rows:
        if isinstance(row, dict):
            results.append(row)
        else:
            results.append(
                {
                    "id": row[0],
                    "chunk_id": row[1],
                    "customer_id": row[2],
                    "source_type": row[3],
                    "chunk_text": row[4],
                    "similarity": float(row[5]),
                }
            )
    return results


def delete_customer_vectors(cursor, customer_id: int) -> dict:
    """
    Hard-delete pgvector embeddings and source chunks for a customer
    inside the caller's active SQL transaction.
    """
    cursor.execute(
        "DELETE FROM public.rag_embeddings WHERE customer_id = %s",
        (customer_id,),
    )
    embeddings_deleted = cursor.rowcount if cursor.rowcount is not None and cursor.rowcount >= 0 else 0

    cursor.execute(
        "DELETE FROM public.rag_document_chunks WHERE customer_id = %s",
        (customer_id,),
    )
    chunks_deleted = cursor.rowcount if cursor.rowcount is not None and cursor.rowcount >= 0 else 0

    return {
        "rag_embeddings_deleted": embeddings_deleted,
        "rag_chunks_deleted": chunks_deleted,
    }
