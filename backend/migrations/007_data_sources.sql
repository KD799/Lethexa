-- Lethexa Registered Data Sources Schema (TDD Section 4.2)
-- Run as PostgreSQL owner (e.g. postgres) against lethexa_app:
--   psql -U postgres -h 127.0.0.1 -d lethexa_app -f Lethexa/backend/migrations/007_data_sources.sql

CREATE TABLE IF NOT EXISTS data_sources (
    source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(128) NOT NULL,
    source_type VARCHAR(24) NOT NULL CHECK (source_type IN ('POSTGRES', 'PGVECTOR', 'S3')),
    host VARCHAR(255) NOT NULL DEFAULT '',
    port INTEGER NOT NULL DEFAULT 5432,
    db_name VARCHAR(128) NOT NULL DEFAULT '',
    ro_username VARCHAR(128) NOT NULL DEFAULT '',
    ro_password_enc TEXT NOT NULL DEFAULT '',
    read_only_verified BOOLEAN NOT NULL DEFAULT FALSE,
    pgvector_available BOOLEAN NOT NULL DEFAULT FALSE,
    last_checked_at TIMESTAMPTZ,
    created_by VARCHAR(255) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_data_sources_type ON data_sources(source_type);
