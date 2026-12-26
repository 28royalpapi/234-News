-- 234 News commercial and sponsorship foundation. No fixed prices are seeded.
create table if not exists public.advertisers (
 id varchar(36) primary key, legal_name varchar(240) not null, brand_name varchar(180) not null,
 industry varchar(120) not null default 'other', website varchar(1200) not null default '',
 country varchar(80) not null default 'Nigeria',
 status varchar(32) not null default 'prospect'
   check (status in ('prospect','qualified','active','paused','do_not_trade','inactive')),
 notes text not null default '', created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create index if not exists ix_advertisers_status_brand on public.advertisers(status,brand_name);
create table if not exists public.advertiser_contacts (
 id varchar(36) primary key,
 advertiser_id varchar(36) not null references public.advertisers(id) on delete cascade,
 full_name varchar(180) not null, role varchar(120) not null default '',
 email varchar(320) not null default '', phone varchar(80) not null default '',
 preferred_channel varchar(32) not null default 'email',
 is_primary boolean not null default false,
 contact_permission_recorded boolean not null default false,
 do_not_contact boolean not null default false, notes text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_advertiser_contacts_advertiser on public.advertiser_contacts(advertiser_id,is_primary);
create table if not exists public.advertising_agencies (
 id varchar(36) primary key, name varchar(240) not null unique, website varchar(1200) not null default '',
 contact_name varchar(180) not null default '', contact_email varchar(320) not null default '',
 contact_phone varchar(80) not null default '',
 status varchar(32) not null default 'prospect' check (status in ('prospect','active','paused','inactive')),
 notes text not null default '', created_at timestamptz not null default now()
);
create table if not exists public.sponsorship_packages (
 id varchar(36) primary key, slug varchar(140) not null unique,
 programme_id varchar(36) not null references public.programmes(id) on delete cascade,
 package_type varchar(60) not null check (package_type in ('title_sponsorship','segment_sponsorship','commercial_break','sponsored_production')),
 name varchar(200) not null, description text not null default '',
 deliverables jsonb not null default '[]'::jsonb,
 base_price numeric(14,2), currency varchar(3) not null default 'NGN',
 quote_required boolean not null default true,
 status varchar(32) not null default 'active' check (status in ('active','paused','retired')),
 editorial_review_required boolean not null default true,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 constraint uq_sponsorship_package_programme_type unique(programme_id,package_type),
 constraint ck_sponsorship_package_price check (base_price is null or base_price >= 0)
);
create index if not exists ix_sponsorship_packages_status on public.sponsorship_packages(status,programme_id);
create table if not exists public.campaign_deals (
 id varchar(36) primary key, reference varchar(48) not null unique,
 advertiser_id varchar(36) not null references public.advertisers(id) on delete restrict,
 agency_id varchar(36) references public.advertising_agencies(id) on delete set null,
 campaign_name varchar(240) not null, objective text not null default '',
 start_date date not null, end_date date not null,
 proposed_amount numeric(14,2), agreed_amount numeric(14,2),
 currency varchar(3) not null default 'NGN',
 status varchar(32) not null default 'draft'
   check (status in ('draft','proposed','approved','rejected','active','completed','cancelled')),
 contract_uri varchar(1200) not null default '',
 editorial_independence_acknowledged boolean not null default false,
 approved_by varchar(180), approved_at timestamptz,
 activated_by varchar(180), activated_at timestamptz,
 notes text not null default '', created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 constraint ck_campaign_deal_dates check (end_date >= start_date),
 constraint ck_campaign_deal_proposed check (proposed_amount is null or proposed_amount >= 0),
 constraint ck_campaign_deal_agreed check (agreed_amount is null or agreed_amount >= 0)
);
create index if not exists ix_campaign_deals_status_dates on public.campaign_deals(status,start_date,end_date);
create index if not exists ix_campaign_deals_advertiser on public.campaign_deals(advertiser_id,created_at);
create table if not exists public.campaign_placements (
 id varchar(36) primary key,
 deal_id varchar(36) not null references public.campaign_deals(id) on delete cascade,
 package_id varchar(36) not null references public.sponsorship_packages(id) on delete restrict,
 programme_id varchar(36) not null references public.programmes(id) on delete restrict,
 programme_occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete restrict,
 placement_key varchar(100) not null,
 placement_type varchar(60) not null,
 scheduled_at timestamptz not null,
 duration_seconds integer not null default 15,
 sponsor_label varchar(240) not null,
 creative_asset_uri varchar(1200) not null default '',
 creative_rights_status varchar(32) not null default 'pending_review'
   check (creative_rights_status in ('pending_review','cleared','rejected','revoked')),
 label_reviewed boolean not null default false,
 status varchar(32) not null default 'reserved'
   check (status in ('reserved','creative_review','approved','delivered','missed','cancelled')),
 approved_by varchar(180), approved_at timestamptz,
 notes text not null default '', created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 constraint uq_campaign_placement_occurrence_key unique(programme_occurrence_id,placement_key),
 constraint ck_campaign_placement_duration check (duration_seconds between 1 and 1800)
);
create index if not exists ix_campaign_placements_deal_status on public.campaign_placements(deal_id,status);
create index if not exists ix_campaign_placements_programme_time on public.campaign_placements(programme_id,scheduled_at);
create table if not exists public.campaign_deliveries (
 id varchar(36) primary key,
 placement_id varchar(36) not null unique references public.campaign_placements(id) on delete cascade,
 delivered_at timestamptz not null, actual_duration_seconds integer not null,
 proof_uri varchar(1200) not null,
 measurement_source varchar(180) not null default '',
 measurement_method varchar(120) not null default '',
 impressions integer, unique_viewers integer, completed_views integer,
 audience_report_uri varchar(1200) not null default '',
 verified_by varchar(180) not null, notes text not null default '',
 created_at timestamptz not null default now(),
 constraint ck_campaign_delivery_duration check (actual_duration_seconds >= 0),
 constraint ck_campaign_delivery_impressions check (impressions is null or impressions >= 0),
 constraint ck_campaign_delivery_unique_viewers check (unique_viewers is null or unique_viewers >= 0),
 constraint ck_campaign_delivery_completed_views check (completed_views is null or completed_views >= 0)
);
create table if not exists public.commercial_invoices (
 id varchar(36) primary key,
 deal_id varchar(36) not null references public.campaign_deals(id) on delete restrict,
 invoice_number varchar(80) not null unique,
 issue_date date not null, due_date date not null,
 net_amount numeric(14,2) not null, tax_amount numeric(14,2) not null default 0,
 total_amount numeric(14,2) not null, currency varchar(3) not null default 'NGN',
 status varchar(24) not null default 'issued'
   check (status in ('draft','issued','part_paid','paid','overdue','cancelled')),
 description text not null default '', issued_by varchar(180) not null,
 created_at timestamptz not null default now(),
 constraint ck_commercial_invoice_dates check (due_date >= issue_date),
 constraint ck_commercial_invoice_amounts check (net_amount >= 0 and tax_amount >= 0 and total_amount > 0 and total_amount = net_amount + tax_amount)
);
create index if not exists ix_commercial_invoices_status_due on public.commercial_invoices(status,due_date);
create table if not exists public.commercial_payments (
 id varchar(36) primary key,
 invoice_id varchar(36) not null references public.commercial_invoices(id) on delete restrict,
 payment_reference varchar(120) not null unique,
 amount numeric(14,2) not null, currency varchar(3) not null default 'NGN',
 paid_at timestamptz not null,
 payment_method varchar(60) not null,
 proof_uri varchar(1200) not null default '',
 reconciled_by varchar(180) not null, notes text not null default '',
 created_at timestamptz not null default now(),
 constraint ck_commercial_payment_amount check (amount > 0)
);

-- Quote-only packages are seeded for every active programme. No market price is invented.
insert into public.sponsorship_packages
 (id,slug,programme_id,package_type,name,description,deliverables,base_price,currency,quote_required,status,editorial_review_required)
select
 '234-pack-' || p.slug || '-' || v.package_type,
 p.slug || '-' || v.package_type,
 p.id,
 v.package_type,
 p.name || ' — ' || v.package_name,
 v.description,
 v.deliverables::jsonb,
 null,
 'NGN',
 true,
 'active',
 true
from public.programmes p
cross join (values
 ('title_sponsorship','Programme title sponsor','Named, clearly labelled sponsorship of the programme. No editorial influence or guaranteed editorial coverage.','["Sponsor acknowledgement at programme opening","Sponsor acknowledgement at programme close","Approved logo/brand slate where scheduled"]'),
 ('segment_sponsorship','Segment sponsor','Clearly labelled sponsor acknowledgement for an agreed editorial segment. Editorial decisions remain independent.','["Sponsor acknowledgement at the approved segment boundary","Approved sponsor slate and lower-third treatment"]'),
 ('commercial_break','Commercial break placement','A paid commercial placement in a defined programme break, subject to creative and rights approval.','["Defined duration and insertion position","Creative rights and brand-safety review","Playback delivery record"]'),
 ('sponsored_production','Sponsored production','A separately commissioned branded production, documentary or explainer, with sponsorship disclosure and editorial separation.','["Agreed production scope and deliverables","Prominent sponsorship disclosure","Production acceptance and delivery proof"]')
) as v(package_type,package_name,description,deliverables)
where p.active = true
on conflict (slug) do nothing;

alter table public.advertisers enable row level security;
alter table public.advertiser_contacts enable row level security;
alter table public.advertising_agencies enable row level security;
alter table public.sponsorship_packages enable row level security;
alter table public.campaign_deals enable row level security;
alter table public.campaign_placements enable row level security;
alter table public.campaign_deliveries enable row level security;
alter table public.commercial_invoices enable row level security;
alter table public.commercial_payments enable row level security;

revoke all on public.advertisers from anon, authenticated;
revoke all on public.advertiser_contacts from anon, authenticated;
revoke all on public.advertising_agencies from anon, authenticated;
revoke all on public.sponsorship_packages from anon, authenticated;
revoke all on public.campaign_deals from anon, authenticated;
revoke all on public.campaign_placements from anon, authenticated;
revoke all on public.campaign_deliveries from anon, authenticated;
revoke all on public.commercial_invoices from anon, authenticated;
revoke all on public.commercial_payments from anon, authenticated;
