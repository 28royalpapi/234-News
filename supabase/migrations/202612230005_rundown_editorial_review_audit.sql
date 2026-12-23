-- Auditable approval history for broadcast rundown readiness.
CREATE TABLE IF NOT EXISTS public.rundown_editorial_reviews (
    id varchar(36) PRIMARY KEY,
    rundown_id varchar(36) NOT NULL
        REFERENCES public.rundowns(id) ON DELETE CASCADE,
    reviewer_name varchar(180) NOT NULL,
    decision varchar(24) NOT NULL
        CHECK (decision IN ('approval_blocked', 'approved', 'hold', 'rejected')),
    timing_checked boolean NOT NULL DEFAULT false,
    script_checked boolean NOT NULL DEFAULT false,
    source_evidence_checked boolean NOT NULL DEFAULT false,
    visual_rights_checked boolean NOT NULL DEFAULT false,
    guest_booking_checked boolean NOT NULL DEFAULT false,
    review_note text NOT NULL,
    blockers jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_rundown_editorial_reviews_rundown_created
    ON public.rundown_editorial_reviews (rundown_id, created_at DESC);

ALTER TABLE public.rundown_editorial_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.rundown_editorial_reviews FROM anon, authenticated;
GRANT ALL ON TABLE public.rundown_editorial_reviews TO service_role;
