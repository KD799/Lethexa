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