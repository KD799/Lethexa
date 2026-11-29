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
