-- Human audit trail for every image/video rights clearance decision.
create table if not exists public.visual_asset_rights_reviews (
  id varchar(36) primary key,
  visual_asset_id varchar(36) not null references public.visual_assets(id) on delete cascade,
  reviewer varchar(180) not null,
  decision varchar(24) not null check(decision in ('cleared','rejected','revoked')),
  licence_status varchar(80),
  source_page_url varchar(1500),
  license_url varchar(1500),
  attribution_requirements text not null default '',
  illustrative_only boolean not null default true,
  review_note text not null,
  created_at timestamptz not null default now()
);
create index if not exists ix_visual_asset_rights_reviews_asset on public.visual_asset_rights_reviews(visual_asset_id,created_at desc);
alter table public.visual_asset_rights_reviews enable row level security;
revoke all on table public.visual_asset_rights_reviews from anon, authenticated;
grant all on table public.visual_asset_rights_reviews to service_role;
