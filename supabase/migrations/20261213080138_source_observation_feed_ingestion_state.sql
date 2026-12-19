create table if not exists public.source_observation_feed_state (
  id varchar(36) primary key,
  source_id varchar(36) not null references public.sources(id) on delete restrict,
  feed_key varchar(120) not null,
  source_url varchar(1500) not null,
  last_attempted_at timestamptz,
  last_success_at timestamptz,
  last_source_date date,
  last_records_received integer not null default 0,
  last_observations_inserted integer not null default 0,
  last_error text,
  updated_at timestamptz not null default now(),
  constraint uq_source_observation_feed_state_source_key unique(source_id, feed_key)
);

create index if not exists ix_source_observation_feed_state_attempted
  on public.source_observation_feed_state(last_attempted_at);

alter table public.source_observation_feed_state enable row level security;
revoke all on public.source_observation_feed_state from anon, authenticated;
grant select, insert, update, delete on public.source_observation_feed_state to service_role;

alter table public.newsroom_worker_runs
  add column if not exists structured_feeds_checked integer not null default 0,
  add column if not exists structured_observations_created integer not null default 0,
  add column if not exists structured_feed_errors integer not null default 0;
