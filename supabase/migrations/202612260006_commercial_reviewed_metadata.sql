alter table public.campaign_deals
  add column if not exists reviewed_by varchar(180),
  add column if not exists reviewed_at timestamptz;
alter table public.campaign_placements
  add column if not exists reviewed_by varchar(180),
  add column if not exists reviewed_at timestamptz;