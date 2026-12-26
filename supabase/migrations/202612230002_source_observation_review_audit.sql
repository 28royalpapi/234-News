-- Auditable editorial review for structured economic, market and public-service observations.
CREATE TABLE IF NOT EXISTS public.source_observation_reviews (
    id varchar(36) PRIMARY KEY,
    observation_id varchar(36) NOT NULL
        REFERENCES public.source_observations(id) ON DELETE CASCADE,
    reviewer_name varchar(180) NOT NULL,
    decision varchar(20) NOT NULL CHECK (decision IN ('verified', 'rejected')),
    source_page_checked boolean NOT NULL DEFAULT false,
    metric_label_checked boolean NOT NULL DEFAULT false,
    unit_checked boolean NOT NULL DEFAULT false,
    reference_period_checked boolean NOT NULL DEFAULT false,
    corroborating_source_checked boolean NOT NULL DEFAULT false,
    corroborating_observation_id varchar(36)
        REFERENCES public.source_observations(id) ON DELETE SET NULL,
    review_note text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.source_observation_reviews
    ADD COLUMN IF NOT EXISTS corroborating_source_checked boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS ix_source_observation_reviews_observation
    ON public.source_observation_reviews (observation_id, created_at DESC);

ALTER TABLE public.source_observation_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.source_observation_reviews FROM anon, authenticated;
GRANT ALL ON TABLE public.source_observation_reviews TO service_role;
