-- Auditable human rights review for every image/video proposed for broadcast.
CREATE TABLE IF NOT EXISTS public.visual_asset_rights_reviews (
    id varchar(36) PRIMARY KEY,
    visual_asset_id varchar(36) NOT NULL
        REFERENCES public.visual_assets(id) ON DELETE CASCADE,
    reviewer varchar(180) NOT NULL,
    decision varchar(24) NOT NULL
        CHECK (decision IN ('cleared', 'rejected', 'revoked')),
    licence_status varchar(80),
    source_page_url varchar(1500),
    license_url varchar(1500),
    attribution_requirements text NOT NULL DEFAULT '',
    illustrative_only boolean NOT NULL DEFAULT true,
    source_page_checked boolean NOT NULL DEFAULT false,
    licence_checked boolean NOT NULL DEFAULT false,
    attribution_checked boolean NOT NULL DEFAULT false,
    event_relevance_checked boolean NOT NULL DEFAULT false,
    event_date_checked_or_unavailable boolean NOT NULL DEFAULT false,
    review_note text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.visual_asset_rights_reviews
    ADD COLUMN IF NOT EXISTS source_page_checked boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS licence_checked boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS attribution_checked boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS event_relevance_checked boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS event_date_checked_or_unavailable boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS ix_visual_asset_rights_reviews_asset
    ON public.visual_asset_rights_reviews (visual_asset_id, created_at DESC);

ALTER TABLE public.visual_asset_rights_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.visual_asset_rights_reviews FROM anon, authenticated;
GRANT ALL ON TABLE public.visual_asset_rights_reviews TO service_role;
