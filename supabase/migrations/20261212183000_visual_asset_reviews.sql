-- Record every human rights and editorial relevance review for broadcast visuals.
create table if not exists public.visual_asset_reviews (
  id varchar(36) primary key,
  visual_asset_id varchar(36) not null references public.visual_assets(id) on delete cascade,
  reviewer_name varchar(180) not null,
  decision varchar(20) not null check (decision in ('approved', 'rejected')),
  source_page_checked boolean not null default false,
  licence_checked boolean not null default false,
  attribution_checked boolean not null default false,
  event_relevance_checked boolean not null default false,
  event_date_checked_or_unavailable boolean not null default false,
  event_date_confirmed boolean not null default false,
  event_location_confirmed boolean not null default false,
  depicts_reported_event boolean not null default false,
  notes text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists ix_visual_asset_reviews_asset
  on public.visual_asset_reviews(visual_asset_id, created_at desc);

alter table public.visual_asset_reviews enable row level security;
revoke all on table public.visual_asset_reviews from anon, authenticated;
grant all on table public.visual_asset_reviews to service_role;
