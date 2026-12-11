create table if not exists public.editorial_decisions (
  id varchar(36) primary key,
  story_id varchar(36) not null references public.stories(id) on delete cascade,
  decision varchar(20) not null check (decision in ('approve','reject','hold')),
  editor_name varchar(180) not null,
  reason text not null,
  created_at timestamptz not null default now()
);
create index if not exists ix_editorial_decisions_story
  on public.editorial_decisions(story_id, created_at);
alter table public.editorial_decisions enable row level security;
revoke all on table public.editorial_decisions from anon, authenticated;
grant all on table public.editorial_decisions to service_role;
