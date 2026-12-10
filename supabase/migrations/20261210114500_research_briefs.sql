create table if not exists public.research_briefs (
  id varchar(36) primary key,
  occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete cascade,
  desk_slug varchar(100) not null references public.research_desks(slug) on delete restrict,
  status varchar(40) not null default 'pending',
  model_name varchar(120),
  summary text not null default '',
  key_points jsonb not null default '[]'::jsonb,
  open_questions jsonb not null default '[]'::jsonb,
  conflicts jsonb not null default '[]'::jsonb,
  source_article_ids jsonb not null default '[]'::jsonb,
  requires_editorial_review boolean not null default true,
  error text,
  generated_at timestamptz,
  created_at timestamptz not null default now(),
  constraint uq_research_briefs_occurrence_desk unique (occurrence_id, desk_slug)
);
create index if not exists ix_research_briefs_occurrence on public.research_briefs(occurrence_id);
create index if not exists ix_research_briefs_status on public.research_briefs(status, generated_at);
alter table public.research_briefs enable row level security;
revoke all on table public.research_briefs from anon, authenticated;
grant all on table public.research_briefs to service_role;
