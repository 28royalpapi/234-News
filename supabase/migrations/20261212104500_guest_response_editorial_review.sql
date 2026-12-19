-- Store explicit human review of guest response classifications.
alter table public.guest_responses add column if not exists reviewed_by varchar(180);
alter table public.guest_responses add column if not exists reviewed_at timestamptz;
alter table public.guest_responses add column if not exists review_note text not null default '';
