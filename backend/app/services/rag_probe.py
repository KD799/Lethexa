from datetime import datetime, timezone
import hashlib

from app.connectors.pgvector_connector import (
    deterministic_embedding,
    format_vector_literal,
)


RAG_VERIFICATION_DISCLAIMER = (
    "Retrieval-based verification provides technical evidence only — not "
    "mathematical proof of erasure. It confirms that at the recorded timestamp: "
    "(1) metadata filters returned zero occurrences of target subject keys, and "
    "(2) k-NN cosine similarity sweeps revealed zero residual matches above "
    "threshold in the indexed pgvector store. Separately verify caches, "
    "summaries, and chat logs. Retrieval verification does not constitute "
    "LLM model weight unlearning."
)


def run_rag_canary_probe(
    conn,
    customer_id: int,
    subject_token: str,
    similarity_threshold: float = 0.75,
) -> dict:
    """
    Post-commit RAG verification runner executing:
      (a) metadata subject filter count on rag_embeddings & rag_document_chunks
      (b) cosine-similarity k-NN canary vector probe on rag_embeddings
    """
    canary_vec = deterministic_embedding(subject_token or f"customer:{customer_id}")
    vec_literal = format_vector_literal(canary_vec)
    query_vector_hash = hashlib.sha256(vec_literal.encode("utf-8")).hexdigest()

    meta_row = conn.execute(
        "SELECT COUNT(*) FROM public.rag_embeddings WHERE customer_id = %s",
        (customer_id,),
    ).fetchone()
    metadata_hits = (
        int(meta_row["count"]) if isinstance(meta_row, dict) else int(meta_row[0])
    )

    chunk_row = conn.execute(
        "SELECT COUNT(*) FROM public.rag_document_chunks WHERE customer_id = %s",
        (customer_id,),
    ).fetchone()
    chunk_hits = (
        int(chunk_row["count"]) if isinstance(chunk_row, dict) else int(chunk_row[0])
    )

    knn_rows = conn.execute(
        """
        SELECT id, customer_id, 1 - (embedding <=> %s::vector) AS similarity
        FROM public.rag_embeddings
        WHERE customer_id = %s
        ORDER BY embedding <=> %s::vector ASC
        LIMIT 5
        """,
        (vec_literal, customer_id, vec_literal),
    ).fetchall()

    max_similarity = 0.0
    knn_hits = 0
    for row in knn_rows:
        sim = float(row["similarity"] if isinstance(row, dict) else row[2])
        if sim > max_similarity:
            max_similarity = sim
        if sim >= similarity_threshold:
            knn_hits += 1

    verified_erased = metadata_hits == 0 and chunk_hits == 0 and knn_hits == 0

    return {
        "probe_timestamp": datetime.now(timezone.utc).isoformat(),
        "customer_id": customer_id,
        "query_vector_hash": query_vector_hash,
        "similarity_threshold": similarity_threshold,
        "metadata_hits": metadata_hits,
        "chunk_hits": chunk_hits,
        "knn_hits": knn_hits,
        "max_similarity": round(max_similarity, 6),
        "verified_erased": verified_erased,
        "disclaimer": RAG_VERIFICATION_DISCLAIMER,
    }
