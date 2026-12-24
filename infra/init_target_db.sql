CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.rag_document_chunks (
    chunk_id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'support_ticket',
    chunk_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.rag_embeddings (
    id SERIAL PRIMARY KEY,
    chunk_id INTEGER NOT NULL REFERENCES public.rag_document_chunks(chunk_id) ON DELETE CASCADE,
    customer_id INTEGER NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding VECTOR(384) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_rag_embeddings_customer ON public.rag_embeddings (customer_id);
