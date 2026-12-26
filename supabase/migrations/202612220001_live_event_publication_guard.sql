-- Current-event publication guard.
-- A live declaration is time-limited and audited; the public API must recheck
-- source evidence and editorial approval on every read.

CREATE TABLE IF NOT EXISTS public.story_live_status (
    story_id varchar(36) PRIMARY KEY REFERENCES public.stories(id) ON DELETE CASCADE,
    state varchar(20) NOT NULL CHECK (state IN ('ongoing', 'ended', 'retracted')),
    editor_name varchar(180) NOT NULL,
    evidence_url varchar(1500),
    live_video_url varchar(1500),
    note text NOT NULL DEFAULT '',
    checked_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_story_live_status_expiry
    ON public.story_live_status (state, expires_at, checked_at);

CREATE TABLE IF NOT EXISTS public.story_live_status_audit (
    id varchar(36) PRIMARY KEY,
    story_id varchar(36) NOT NULL REFERENCES public.stories(id) ON DELETE CASCADE,
    previous_state varchar(20),
    new_state varchar(20) NOT NULL CHECK (new_state IN ('ongoing', 'ended', 'retracted')),
    editor_name varchar(180) NOT NULL,
    evidence_url varchar(1500),
    live_video_url varchar(1500),
    note text NOT NULL DEFAULT '',
    checked_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_story_live_status_audit_story_checked
    ON public.story_live_status_audit (story_id, checked_at DESC);

ALTER TABLE public.story_live_status ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.story_live_status_audit ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.story_live_status FROM anon, authenticated;
REVOKE ALL ON TABLE public.story_live_status_audit FROM anon, authenticated;
GRANT ALL ON TABLE public.story_live_status TO service_role;
GRANT ALL ON TABLE public.story_live_status_audit TO service_role;
