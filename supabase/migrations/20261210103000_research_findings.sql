-- Persist deterministic desk triage results. Idempotent for projects where
-- research_findings was created before this repository migration was synced.
create table if not exists public.research_findings (
  id varchar(36) primary key,
  assignment_id varchar(36) not null references public.research_assignments(id) on delete cascade,
  article_id varchar(36) not null references public.articles(id) on delete cascade,
  desk_slug varchar(100) not null references public.research_desks(slug) on delete restrict,
  relevance_score integer not null default 0 check (relevance_score between 0 and 100),
  matched_terms jsonb not null default '[]'::jsonb,
  disposition varchar(40) not null default 'candidate',
  created_at timestamptz not null default now()
);
create unique index if not exists research_findings_assignment_id_article_id_key
  on public.research_findings(assignment_id, article_id);
create index if not exists ix_research_findings_article
  on public.research_findings(article_id);
create index if not exists ix_research_findings_desk
  on public.research_findings(desk_slug, relevance_score desc);
alter table public.research_findings enable row level security;
revoke all on table public.research_findings from anon, authenticated;
grant all on table public.research_findings to service_role;
