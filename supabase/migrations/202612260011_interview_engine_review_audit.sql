create table if not exists public.interview_engine_reviews (
 id varchar(36) primary key,
 engine_slug varchar(100) not null references public.interview_engine_candidates(slug) on delete cascade,
 reviewer_name varchar(180) not null,
 decision varchar(24) not null check (decision in ('approve','reject','hold')),
 code_license_checked boolean not null default false,
 weights_license_checked boolean not null default false,
 training_data_rights_checked boolean not null default false,
 privacy_security_checked boolean not null default false,
 original_character_rights_checked boolean not null default false,
 quality_audition_passed boolean not null default false,
 review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_interview_engine_reviews_engine on public.interview_engine_reviews(engine_slug,created_at desc);
alter table public.interview_engine_reviews enable row level security;
revoke all on public.interview_engine_reviews from anon, authenticated;