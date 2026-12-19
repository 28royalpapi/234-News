alter table public.newsroom_worker_runs
  add column if not exists backfill_articles_checked integer not null default 0,
  add column if not exists backfill_story_links_processed integer not null default 0,
  add column if not exists backfill_observations_processed integer not null default 0,
  add column if not exists backfill_failures integer not null default 0;
