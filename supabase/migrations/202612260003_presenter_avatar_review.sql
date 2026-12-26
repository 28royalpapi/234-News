create table if not exists public.presenter_avatar_reviews (
 id varchar(36) primary key,
 presenter_id varchar(36) not null references public.presenter_profiles(id) on delete cascade,
 reviewer_name varchar(180) not null,
 decision varchar(24) not null check (decision in ('approve','reject','hold')),
 original_synthetic_confirmed boolean not null default false,
 usage_rights_confirmed boolean not null default false,
 no_real_person_clone_confirmed boolean not null default false,
 visual_quality_checked boolean not null default false,
 review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_presenter_avatar_reviews_profile on public.presenter_avatar_reviews(presenter_id, created_at desc);
alter table public.presenter_avatar_reviews enable row level security;
revoke all on public.presenter_avatar_reviews from anon, authenticated;