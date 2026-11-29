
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
