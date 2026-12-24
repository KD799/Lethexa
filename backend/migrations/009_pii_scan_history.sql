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
