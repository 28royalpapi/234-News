create table if not exists public.story_link_candidates (
  id varchar(36) primary key,
  candidate_story_id varchar(36) not null references public.stories(id) on delete cascade,
  candidate_article_id varchar(36) not null references public.articles(id) on delete cascade,
  match_score numeric(5,2) not null default 0 check(match_score between 0 and 100),
  match_reason text not null,
  status varchar(24) not null default 'pending_review'
    check(status in ('pending_review','accepted','rejected')),
  reviewed_by varchar(180),
  reviewed_at timestamptz,
  review_note text not null default '',
  created_at timestamptz not null default now(),
  unique(candidate_story_id,candidate_article_id)
);
create index if not exists ix_story_link_candidates_status on public.story_link_candidates(status,created_at desc);
create index if not exists ix_story_link_candidates_story on public.story_link_candidates(candidate_story_id);
create index if not exists ix_story_link_candidates_article on public.story_link_candidates(candidate_article_id);
alter table public.story_link_candidates enable row level security;
revoke all on table public.story_link_candidates from anon, authenticated;
grant all on table public.story_link_candidates to service_role;