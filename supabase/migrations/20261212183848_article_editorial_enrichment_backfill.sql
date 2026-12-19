alter table public.articles
  add column if not exists structured_observations_processed_at timestamptz null,
  add column if not exists story_link_checked_at timestamptz null;

create index if not exists ix_articles_pending_editorial_enrichment
  on public.articles(retrieved_at desc)
  where feed_summary = false
    and (structured_observations_processed_at is null or story_link_checked_at is null);
