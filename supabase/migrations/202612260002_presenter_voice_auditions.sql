create table if not exists public.presenter_voice_reviews (
 id varchar(36) primary key,
 presenter_id varchar(36) not null references public.presenter_profiles(id) on delete cascade,
 engine_id varchar(36) not null references public.presenter_engines(id) on delete restrict,
 reviewer_name varchar(180) not null,
 decision varchar(24) not null check (decision in ('approve','reject','hold')),
 native_editor_checked boolean not null default false,
 audio_quality_checked boolean not null default false,
 pronunciation_checked boolean not null default false,
 voice_identity_rights_checked boolean not null default false,
 review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_presenter_voice_reviews_profile on public.presenter_voice_reviews(presenter_id, created_at desc);
alter table public.presenter_voice_reviews enable row level security;
revoke all on public.presenter_voice_reviews from anon, authenticated;