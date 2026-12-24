-- Lethexa Tenant Isolation Migration (Phase 3)
-- Run as PostgreSQL owner (e.g. postgres) against lethexa_app:
--   & "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -d lethexa_app -f Lethexa\backend\migrations\008_tenant_isolation.sql

ALTER TABLE data_sources
    ADD COLUMN IF NOT EXISTS org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_data_sources_org ON data_sources(org_id);
