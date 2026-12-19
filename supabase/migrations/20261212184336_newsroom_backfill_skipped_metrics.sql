alter table public.newsroom_worker_runs
  add column if not exists backfill_skipped_inconsistent integer not null default 0;
