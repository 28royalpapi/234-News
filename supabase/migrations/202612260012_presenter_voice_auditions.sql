create table if not exists public.presenter_voice_auditions (
 id varchar(36) primary key,
 presenter_id varchar(36) not null references public.presenter_profiles(id) on delete cascade,
 engine_id varchar(36) not null references public.presenter_engines(id) on delete restrict,
 requested_by varchar(180) not null,
 language varchar(12) not null default 'en',
 voice_preset varchar(80) not null,
 script_text text not null,
 audio_asset_uri varchar(1200) not null,
 content_sha256 varchar(64) not null,
 generation_metadata jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now()
);
create index if not exists ix_presenter_voice_auditions_profile on public.presenter_voice_auditions(presenter_id,created_at desc);
alter table public.presenter_voice_auditions enable row level security;
revoke all on public.presenter_voice_auditions from anon, authenticated;