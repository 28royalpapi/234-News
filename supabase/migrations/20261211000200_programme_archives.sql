create table if not exists public.programme_archives (
  id varchar(36) primary key,
  occurrence_id varchar(36) not null unique references public.programme_occurrences(id) on delete cascade,
  archived_by varchar(180) not null,
  notes text not null default '',
  archive_snapshot jsonb not null,
  archived_at timestamptz not null default now()
);
create index if not exists ix_programme_archives_archived_at
  on public.programme_archives(archived_at desc);
alter table public.programme_archives enable row level security;
revoke all on table public.programme_archives from anon, authenticated;
grant all on table public.programme_archives to service_role;
