-- Expand the broadcast visual rights audit with explicit, independent human checks.
alter table if exists public.visual_asset_rights_reviews
  add column if not exists source_page_checked boolean not null default false,
  add column if not exists licence_checked boolean not null default false,
  add column if not exists attribution_checked boolean not null default false,
  add column if not exists event_relevance_checked boolean not null default false,
  add column if not exists event_date_checked_or_unavailable boolean not null default false;
