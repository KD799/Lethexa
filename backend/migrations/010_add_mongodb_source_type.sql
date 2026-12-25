-- 010_add_mongodb_source_type.sql
-- Expand data_sources.source_type CHECK constraint to support read-only MONGODB connectors.

ALTER TABLE public.data_sources
    DROP CONSTRAINT IF EXISTS data_sources_source_type_check;

ALTER TABLE public.data_sources
    ADD CONSTRAINT data_sources_source_type_check
    CHECK (source_type IN ('POSTGRES', 'PGVECTOR', 'S3', 'MONGODB'));
