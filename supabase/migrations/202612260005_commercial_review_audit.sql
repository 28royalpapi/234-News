create table if not exists public.campaign_deal_reviews (
 id varchar(36) primary key,
 deal_id varchar(36) not null references public.campaign_deals(id) on delete cascade,
 reviewer_name varchar(180) not null,
 decision varchar(24) not null check (decision in ('approve','reject')),
 editorial_independence_acknowledged boolean not null default false,
 review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_campaign_deal_reviews_deal on public.campaign_deal_reviews(deal_id,created_at desc);
create table if not exists public.campaign_placement_reviews (
 id varchar(36) primary key,
 placement_id varchar(36) not null references public.campaign_placements(id) on delete cascade,
 reviewer_name varchar(180) not null,
 decision varchar(24) not null check (decision in ('approve','reject','hold')),
 creative_rights_checked boolean not null default false,
 sponsor_label_checked boolean not null default false,
 brand_safety_checked boolean not null default false,
 review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_campaign_placement_reviews_placement on public.campaign_placement_reviews(placement_id,created_at desc);
alter table public.campaign_deal_reviews enable row level security;
alter table public.campaign_placement_reviews enable row level security;
revoke all on public.campaign_deal_reviews from anon, authenticated;
revoke all on public.campaign_placement_reviews from anon, authenticated;