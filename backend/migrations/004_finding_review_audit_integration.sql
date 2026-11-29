BEGIN;
ALTER TABLE public.dsr_audit_events
    ALTER COLUMN request_id DROP NOT NULL;
COMMIT;
