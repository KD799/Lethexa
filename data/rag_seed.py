import json

from app.connectors.pgvector_connector import (
    deterministic_embedding,
    format_vector_literal,
)


SYNTHETIC_RAG_KB = [
    {
        "customer_id": 1,
        "source_type": "kyc_note",
        "chunk_text": "Customer Arjun Rao (arjun.rao1@example.net) submitted PAN CDJPR1707V for KYC verification.",
    },
    {
        "customer_id": 2,
        "source_type": "support_ticket",
        "chunk_text": "Ticket for Sneha Kumar (sneha.kumar2@example.net): requested address update in Bengaluru.",
    },
    {
        "customer_id": 3,
        "source_type": "support_ticket",
        "chunk_text": "Ticket for Sanjay Pillai (sanjay.pillai3@example.net): billing inquiry for Ahmedabad order.",
    },
]


def seed_synthetic_rag_kb(conn) -> int:
    """Seed synthetic customer support/KYC chunks and pgvector embeddings."""
    inserted = 0
    with conn.cursor() as cursor:
        for item in SYNTHETIC_RAG_KB:
            cursor.execute(
                """
                INSERT INTO public.rag_document_chunks (customer_id, source_type, chunk_text)
                VALUES (%s, %s, %s)
                RETURNING chunk_id
                """,
                (item["customer_id"], item["source_type"], item["chunk_text"]),
            )
            row = cursor.fetchone()
            chunk_id = row["chunk_id"] if isinstance(row, dict) else row[0]
            vec_literal = format_vector_literal(deterministic_embedding(item["chunk_text"]))
            metadata = json.dumps({"customer_id": item["customer_id"], "source_type": item["source_type"]})
            cursor.execute(
                """
                INSERT INTO public.rag_embeddings (chunk_id, customer_id, metadata, embedding)
                VALUES (%s, %s, %s::jsonb, %s::vector)
                """,
                (chunk_id, item["customer_id"], metadata, vec_literal),
            )
            inserted += 1
    conn.commit()
    return inserted
