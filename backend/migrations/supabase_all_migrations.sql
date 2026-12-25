-- Combined Supabase migration script (001..010)
-- Run once in Supabase Dashboard -> SQL Editor
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE ROLE lethexa_app_user NOLOGIN;
CREATE EXTENSION IF NOT EXISTS vector;

-- Ensure role referenced by legacy GRANT statements exists on fresh Supabase DBs
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lethexa_app_user') THEN
        CREATE ROLE lethexa_app_user NOLOGIN;
    END IF;
END
$$;

-- ===== 001_initial_schema.sql =====
BEGIN;

-- Track applied migrations
CREATE TABLE IF NOT EXISTS public.schema_migrations (
    version VARCHAR(100) PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1. Application users
CREATE TABLE IF NOT EXISTS public.users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(254) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'admin')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower
    ON public.users (LOWER(email));

-- 2. Data subject requests
CREATE TABLE IF NOT EXISTS public.dsr_requests (
    request_id UUID PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(254) NOT NULL,
    request_type VARCHAR(20) NOT NULL
        CHECK (request_type IN ('access', 'deletion')),
    status VARCHAR(40) NOT NULL DEFAULT 'received',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    request_data JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_dsr_requests_created_at
    ON public.dsr_requests (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_dsr_requests_status
    ON public.dsr_requests (status);

CREATE INDEX IF NOT EXISTS idx_dsr_requests_email
    ON public.dsr_requests (LOWER(email));

-- 3. Identity verification
CREATE TABLE IF NOT EXISTS public.dsr_verifications (
    request_id UUID PRIMARY KEY,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    verification_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_verifications_request
        FOREIGN KEY (request_id)
        REFERENCES public.dsr_requests(request_id)
);

-- 4. Deletion plans
CREATE TABLE IF NOT EXISTS public.dsr_deletion_plans (
    request_id UUID PRIMARY KEY,
    status VARCHAR(30) NOT NULL DEFAULT 'preview',
    plan_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_deletion_plans_request
        FOREIGN KEY (request_id)
        REFERENCES public.dsr_requests(request_id)
);

-- 5. Administrator approvals
CREATE TABLE IF NOT EXISTS public.dsr_approvals (
    request_id UUID PRIMARY KEY,
    decision VARCHAR(20) NOT NULL
        CHECK (decision IN ('approved', 'rejected')),
    reviewer_id VARCHAR(254) NOT NULL,
    reviewer_role VARCHAR(30) NOT NULL,
    approval_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_approvals_request
        FOREIGN KEY (request_id)
        REFERENCES public.dsr_requests(request_id)
);

-- 6. Deletion execution evidence
CREATE TABLE IF NOT EXISTS public.dsr_executions (
    execution_id UUID PRIMARY KEY,
    request_id UUID NOT NULL,
    status VARCHAR(40) NOT NULL
        CHECK (
            status IN (
                'dry_run_rolled_back',
                'permanently_deleted'
            )
        ),
    dry_run BOOLEAN NOT NULL,
    execution_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    executed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_executions_request
        FOREIGN KEY (request_id)
        REFERENCES public.dsr_requests(request_id),

    CONSTRAINT chk_execution_status
        CHECK (
            (status = 'dry_run_rolled_back' AND dry_run = TRUE)
            OR
            (status = 'permanently_deleted' AND dry_run = FALSE)
        )
);

CREATE INDEX IF NOT EXISTS idx_dsr_executions_request
    ON public.dsr_executions (request_id, executed_at DESC);

-- 7. Audit events
CREATE TABLE IF NOT EXISTS public.dsr_audit_events (
    event_id UUID PRIMARY KEY,
    request_id UUID NOT NULL,
    action VARCHAR(100) NOT NULL,
    actor VARCHAR(254),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    previous_hash VARCHAR(64),
    event_hash VARCHAR(64) NOT NULL UNIQUE,

    CONSTRAINT fk_audit_request
        FOREIGN KEY (request_id)
        REFERENCES public.dsr_requests(request_id)
);

CREATE INDEX IF NOT EXISTS idx_audit_request_timestamp
    ON public.dsr_audit_events (
        request_id,
        event_timestamp,
        event_id
    );

CREATE INDEX IF NOT EXISTS idx_audit_timestamp
    ON public.dsr_audit_events (
        event_timestamp,
        event_id
    );

-- Record migration
INSERT INTO public.schema_migrations (version)
VALUES ('001_initial_schema')
ON CONFLICT (version) DO NOTHING;

-- Application database permissions
GRANT USAGE ON SCHEMA public TO lethexa_app_user;

GRANT SELECT, INSERT, UPDATE, DELETE
ON ALL TABLES IN SCHEMA public
TO lethexa_app_user;

COMMIT;

-- ===== 002_audit_sequence.sql =====
BEGIN;

CREATE SEQUENCE IF NOT EXISTS public.dsr_audit_events_event_sequence_seq;

ALTER TABLE public.dsr_audit_events
ADD COLUMN IF NOT EXISTS event_sequence BIGINT;

WITH ordered_events AS (
    SELECT
        event_id,
        ROW_NUMBER() OVER (
            ORDER BY event_timestamp ASC, event_id ASC
        ) AS sequence_number
    FROM public.dsr_audit_events
)
UPDATE public.dsr_audit_events AS target
SET event_sequence = ordered_events.sequence_number
FROM ordered_events
WHERE target.event_id = ordered_events.event_id
AND target.event_sequence IS NULL;

ALTER TABLE public.dsr_audit_events
ALTER COLUMN event_sequence
SET DEFAULT nextval(
    'public.dsr_audit_events_event_sequence_seq'
);

ALTER SEQUENCE public.dsr_audit_events_event_sequence_seq
OWNED BY public.dsr_audit_events.event_sequence;

SELECT setval(
    'public.dsr_audit_events_event_sequence_seq',
    COALESCE(
        (SELECT MAX(event_sequence)
         FROM public.dsr_audit_events),
        0
    ) + 1,
    false
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_dsr_audit_events_sequence
ON public.dsr_audit_events(event_sequence);

INSERT INTO public.schema_migrations(version)
VALUES ('002_audit_sequence')
ON CONFLICT (version) DO NOTHING;

COMMIT;

-- ===== 003_pii_finding_reviews.sql =====
BEGIN;

CREATE TABLE IF NOT EXISTS public.pii_finding_reviews (
    source_name VARCHAR(100) NOT NULL,
    schema_name VARCHAR(128) NOT NULL,
    table_name VARCHAR(128) NOT NULL,
    column_name VARCHAR(128) NOT NULL,
    category VARCHAR(100) NOT NULL,
    confidence NUMERIC(5,2) NOT NULL CHECK (confidence >= 0 AND confidence <= 100),
    detection_reason TEXT NOT NULL DEFAULT '',
    status VARCHAR(24) NOT NULL DEFAULT 'needs_review'
        CHECK (status IN ('needs_review', 'confirmed', 'false_positive', 'dismissed')),
    reviewer_notes TEXT NOT NULL DEFAULT '',
    reviewer_email VARCHAR(254) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (source_name, schema_name, table_name, column_name)
);

CREATE INDEX IF NOT EXISTS idx_pii_finding_reviews_status_updated
    ON public.pii_finding_reviews (status, updated_at DESC);

-- Append-only decision history. The application role receives INSERT/SELECT only.
CREATE TABLE IF NOT EXISTS public.pii_finding_review_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_name VARCHAR(100) NOT NULL,
    schema_name VARCHAR(128) NOT NULL,
    table_name VARCHAR(128) NOT NULL,
    column_name VARCHAR(128) NOT NULL,
    status VARCHAR(24) NOT NULL
        CHECK (status IN ('needs_review', 'confirmed', 'false_positive', 'dismissed')),
    reviewer_notes TEXT NOT NULL DEFAULT '',
    reviewer_email VARCHAR(254) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pii_finding_review_events_finding
    ON public.pii_finding_review_events
       (source_name, schema_name, table_name, column_name, created_at DESC);

GRANT SELECT, INSERT, UPDATE ON public.pii_finding_reviews TO lethexa_app_user;
GRANT SELECT, INSERT ON public.pii_finding_review_events TO lethexa_app_user;

INSERT INTO public.schema_migrations (version)
VALUES ('003_pii_finding_reviews')
ON CONFLICT (version) DO NOTHING;

COMMIT;

-- ===== 004_finding_review_audit_integration.sql =====
BEGIN;
ALTER TABLE public.dsr_audit_events
    ALTER COLUMN request_id DROP NOT NULL;
COMMIT;

-- ===== 005_token_version.sql =====
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 1;

-- ===== 006_orgs_subscriptions_rbac.sql =====
-- Lethexa Multi-Tenant Customer Onboarding, Subscriptions & RBAC Schema
-- Run as the PostgreSQL database owner (e.g. postgres) against lethexa_app:
--   psql -U postgres -d lethexa_app -f backend/migrations/006_orgs_subscriptions_rbac.sql

CREATE TABLE IF NOT EXISTS organizations (
    org_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(80) UNIQUE NOT NULL,
    domain VARCHAR(160) NOT NULL DEFAULT '',
    region VARCHAR(64) NOT NULL DEFAULT 'India (ap-south-1)',
    privacy_contact VARCHAR(255) NOT NULL DEFAULT '',
    plan_code VARCHAR(32) NOT NULL DEFAULT 'starter',
    subscription_status VARCHAR(32) NOT NULL DEFAULT 'trial',
    credits_allocated INTEGER NOT NULL DEFAULT 1000,
    credits_used INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS subscriptions (
    subscription_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    plan_code VARCHAR(32) NOT NULL,
    billing_cycle VARCHAR(16) NOT NULL DEFAULT 'monthly',
    price_inr INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    payment_ref VARCHAR(128) NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    renews_at TIMESTAMPTZ NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '30 days')
);

CREATE TABLE IF NOT EXISTS org_memberships (
    membership_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role VARCHAR(24) NOT NULL CHECK (role IN ('ADMIN', 'REVIEWER', 'OPERATOR', 'VIEWER')),
    invited_by VARCHAR(255) NOT NULL DEFAULT 'system',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_org_user UNIQUE (org_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_org ON subscriptions(org_id);
CREATE INDEX IF NOT EXISTS idx_org_memberships_org ON org_memberships(org_id);
CREATE INDEX IF NOT EXISTS idx_org_memberships_user ON org_memberships(user_id);

-- ===== 007_data_sources.sql =====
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

-- ===== 008_tenant_isolation.sql =====
-- Lethexa Tenant Isolation Migration (Phase 3)
-- Run as PostgreSQL owner (e.g. postgres) against lethexa_app:
--   & "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -d lethexa_app -f Lethexa\backend\migrations\008_tenant_isolation.sql

ALTER TABLE data_sources
    ADD COLUMN IF NOT EXISTS org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_data_sources_org ON data_sources(org_id);

-- ===== 009_pii_scan_history.sql =====
-- 009_pii_scan_history.sql
-- Persists PII discovery scan runs and metadata-only column findings
-- so the Data Map and scan history survive page refreshes without storing raw PII.

CREATE TABLE IF NOT EXISTS public.pii_scan_runs (
    scan_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NULL,
    source_name TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'POSTGRES',
    org_id UUID NULL,
    actor_email TEXT NOT NULL,
    tables_scanned INTEGER NOT NULL DEFAULT 0,
    columns_scanned INTEGER NOT NULL DEFAULT 0,
    findings_count INTEGER NOT NULL DEFAULT 0,
    flagged_columns_count INTEGER NOT NULL DEFAULT 0,
    sample_size INTEGER NOT NULL DEFAULT 100,
    duration_seconds NUMERIC(10, 2) NOT NULL DEFAULT 0,
    read_only_verified BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pii_scan_runs_source_created
    ON public.pii_scan_runs (source_name, created_at DESC);

CREATE TABLE IF NOT EXISTS public.pii_scan_findings (
    finding_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id UUID NOT NULL REFERENCES public.pii_scan_runs(scan_id) ON DELETE CASCADE,
    table_name TEXT NOT NULL,
    column_name TEXT NOT NULL,
    category TEXT NOT NULL,
    confidence NUMERIC(5, 4) NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    sample_size INTEGER NOT NULL DEFAULT 0,
    matched_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pii_scan_findings_scan
    ON public.pii_scan_findings (scan_id);

-- Grant runtime access to lethexa_app_user when role exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lethexa_app_user') THEN
        GRANT SELECT, INSERT, UPDATE ON public.pii_scan_runs TO lethexa_app_user;
        GRANT SELECT, INSERT, UPDATE ON public.pii_scan_findings TO lethexa_app_user;
    END IF;
END
$$;

-- ===== 010_add_mongodb_source_type.sql =====
-- 010_add_mongodb_source_type.sql
-- Expand data_sources.source_type CHECK constraint to support read-only MONGODB connectors.

ALTER TABLE public.data_sources
    DROP CONSTRAINT IF EXISTS data_sources_source_type_check;

ALTER TABLE public.data_sources
    ADD CONSTRAINT data_sources_source_type_check
    CHECK (source_type IN ('POSTGRES', 'PGVECTOR', 'S3', 'MONGODB'));
