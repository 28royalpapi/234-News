create table if not exists public.rundown_editorial_reviews (
  id varchar(36) primary key,
  rundown_id varchar(36) not null references public.rundowns(id) on delete cascade,
  reviewer_name varchar(180) not null,
  decision varchar(24) not null check (decision in ('approved','hold','rejected','approval_blocked')),
  timing_checked boolean not null default false,
  script_checked boolean not null default false,
  source_evidence_checked boolean not null default false,
  visual_rights_checked boolean not null default false,
  guest_booking_checked boolean not null default false,
  review_note text not null,
  blockers jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ix_rundown_editorial_reviews_rundown
  on public.rundown_editorial_reviews(rundown_id, created_at desc);
alter table public.rundown_editorial_reviews enable row level security;
revoke all on table public.rundown_editorial_reviews from anon, authenticated;
grant all on table public.rundown_editorial_reviews to service_role;
