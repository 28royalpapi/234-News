create table if not exists public.source_observation_reviews (
  id varchar(36) primary key,
  observation_id varchar(36) not null references public.source_observations(id) on delete cascade,
  reviewer_name varchar(180) not null,
  decision varchar(20) not null check (decision in ('verified','rejected')),
  source_page_checked boolean not null default false,
  metric_label_checked boolean not null default false,
  unit_checked boolean not null default false,
  reference_period_checked boolean not null default false,
  corroborating_observation_id varchar(36) null references public.source_observations(id) on delete set null,
  review_note text not null,
  created_at timestamptz not null default now()
);
create index if not exists ix_source_observation_reviews_observation
  on public.source_observation_reviews(observation_id, created_at desc);
alter table public.source_observation_reviews enable row level security;
revoke all on public.source_observation_reviews from anon, authenticated;
grant select, insert, update, delete on public.source_observation_reviews to service_role;
