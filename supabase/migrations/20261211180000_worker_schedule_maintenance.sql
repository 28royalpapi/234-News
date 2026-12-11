alter table public.newsroom_worker_runs
  add column if not exists occurrences_created integer not null default 0,
  add column if not exists tasks_scheduled integer not null default 0,
  add column if not exists assignments_created integer not null default 0;
