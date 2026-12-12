alter table public.source_observation_reviews
  add column if not exists corroborating_source_checked boolean not null default false;
