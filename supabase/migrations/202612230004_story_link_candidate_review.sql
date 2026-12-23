-- Human-reviewed story-to-article match queue.
-- Similarity scores are candidate discovery only, never evidence or approval.
CREATE TABLE IF NOT EXISTS public.story_link_candidates (
    id varchar(36) PRIMARY KEY,
    candidate_story_id varchar(36) NOT NULL
        REFERENCES public.stories(id) ON DELETE CASCADE,
    candidate_article_id varchar(36) NOT NULL
        REFERENCES public.articles(id) ON DELETE CASCADE,
    match_score numeric(5,2) NOT NULL DEFAULT 0,
    match_reason text NOT NULL,
    status varchar(32) NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('pending_review', 'accepted', 'rejected')),
    reviewed_by varchar(180),
    reviewed_at timestamptz,
    review_note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_story_link_candidate_story_article
        UNIQUE (candidate_story_id, candidate_article_id)
);

CREATE INDEX IF NOT EXISTS ix_story_link_candidates_status_created
    ON public.story_link_candidates (status, created_at DESC);

ALTER TABLE public.story_link_candidates ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.story_link_candidates FROM anon, authenticated;
GRANT ALL ON TABLE public.story_link_candidates TO service_role;
