-- Cover foreign-key access paths identified by the 234 News Supabase performance advisor.
-- These indexes support article ingestion, dossier lookup, assignment joins,
-- rundown loading, observation history and media/story queries.
create index if not exists ix_articles_source_id
  on public.articles(source_id);
create index if not exists ix_crawl_events_source_id
  on public.crawl_events(source_id);
create index if not exists ix_evidence_article_id
  on public.evidence(article_id);
create index if not exists ix_evidence_story_id
  on public.evidence(story_id);
create index if not exists ix_research_assignments_desk_slug
  on public.research_assignments(desk_slug);
create index if not exists ix_research_briefs_desk_slug
  on public.research_briefs(desk_slug);
create index if not exists ix_rundown_segments_rundown_id
  on public.rundown_segments(rundown_id);
create index if not exists ix_source_observations_source_id
  on public.source_observations(source_id);
create index if not exists ix_stories_programme_id
  on public.stories(programme_id);
create index if not exists ix_visual_assets_story_id
  on public.visual_assets(story_id);
