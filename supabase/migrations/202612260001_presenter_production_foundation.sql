create table if not exists public.presenter_profiles (
 id varchar(36) primary key, slug varchar(80) not null unique, display_name varchar(120) not null,
 voice_gender varchar(24) not null check (voice_gender in ('female','male','nonbinary')),
 role varchar(80) not null default 'news_presenter', default_language varchar(12) not null default 'en',
 supported_languages jsonb not null default '[]'::jsonb, candidate_engine_slug varchar(100) not null,
 candidate_voice_preset varchar(80) not null, voice_status varchar(40) not null default 'pending_audition',
 avatar_status varchar(40) not null default 'not_created', avatar_asset_uri varchar(1200),
 personality_brief text not null default '', active boolean not null default true,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.presenter_engines (
 id varchar(36) primary key, slug varchar(100) not null unique, name varchar(180) not null,
 engine_type varchar(32) not null check (engine_type in ('tts','avatar_renderer','lip_sync','video_compositor','playout')),
 repository_url varchar(1200) not null, model_url varchar(1200),
 code_license varchar(80) not null default 'unknown', weights_license varchar(80) not null default 'unknown',
 commercial_status varchar(100) not null default 'review_required', supported_languages jsonb not null default '[]'::jsonb,
 capabilities jsonb not null default '[]'::jsonb, evaluation_status varchar(100) not null default 'not_auditioned',
 enabled boolean not null default false, notes text not null default '',
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.presenter_engine_reviews (
 id varchar(36) primary key, engine_id varchar(36) not null references public.presenter_engines(id) on delete cascade,
 reviewer_name varchar(180) not null, decision varchar(24) not null check (decision in ('approve','reject','hold')),
 code_license_checked boolean not null default false, weights_license_checked boolean not null default false,
 training_data_rights_checked boolean not null default false, voice_identity_rights_checked boolean not null default false,
 quality_audition_passed boolean not null default false, review_note text not null default '',
 created_at timestamptz not null default now()
);
create index if not exists ix_presenter_engine_reviews_engine on public.presenter_engine_reviews(engine_id, created_at desc);
create table if not exists public.presenter_pronunciations (
 id varchar(36) primary key, language varchar(12) not null, term varchar(240) not null,
 term_normalized varchar(240) not null, pronunciation_text varchar(400) not null,
 pronunciation_ipa varchar(400), usage_context text not null default '', source_reference varchar(1200) not null default '',
 review_status varchar(40) not null default 'pending_native_review', approved_by varchar(180), approved_at timestamptz,
 created_at timestamptz not null default now(),
 constraint uq_presenter_pronunciation_term unique(language, term_normalized),
 constraint ck_presenter_pronunciation_language check (language in ('en','yo','ig','ha','pcm'))
);
create index if not exists ix_presenter_pronunciations_status on public.presenter_pronunciations(review_status, language);
create table if not exists public.presenter_pronunciation_reviews (
 id varchar(36) primary key, pronunciation_id varchar(36) not null references public.presenter_pronunciations(id) on delete cascade,
 reviewer_name varchar(180) not null, decision varchar(24) not null check (decision in ('approve','reject','hold')),
 native_speaker_checked boolean not null default false, source_spelling_checked boolean not null default false,
 audio_checked boolean not null default false, review_note text not null default '', created_at timestamptz not null default now()
);
create index if not exists ix_presenter_pronunciation_reviews_term on public.presenter_pronunciation_reviews(pronunciation_id, created_at desc);
create table if not exists public.presenter_production_jobs (
 id varchar(36) primary key, rundown_segment_id varchar(36) not null references public.rundown_segments(id) on delete cascade,
 presenter_id varchar(36) not null references public.presenter_profiles(id) on delete restrict,
 engine_id varchar(36) references public.presenter_engines(id) on delete set null,
 revision integer not null default 1 check (revision > 0), language varchar(12) not null default 'en',
 narration_snapshot text not null, voice_preset_snapshot varchar(80) not null default '',
 status varchar(48) not null default 'awaiting_engine_clearance', audio_asset_uri varchar(1200), video_asset_uri varchar(1200),
 generation_metadata jsonb not null default '{}'::jsonb, last_error text,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 constraint uq_presenter_segment_revision unique(rundown_segment_id, revision)
);
create index if not exists ix_presenter_production_jobs_status_created on public.presenter_production_jobs(status, created_at desc);
create table if not exists public.presenter_media_reviews (
 id varchar(36) primary key, job_id varchar(36) not null references public.presenter_production_jobs(id) on delete cascade,
 reviewer_name varchar(180) not null, decision varchar(24) not null check (decision in ('approve','reject','hold')),
 pronunciation_checked boolean not null default false, lip_sync_checked boolean not null default false,
 presenter_identity_checked boolean not null default false, graphics_checked boolean not null default false,
 synthetic_disclosure_checked boolean not null default false, media_rights_checked boolean not null default false,
 review_note text not null default '', created_at timestamptz not null default now()
);
create index if not exists ix_presenter_media_reviews_job on public.presenter_media_reviews(job_id, created_at desc);
create table if not exists public.presenter_playout_channels (
 id varchar(36) primary key, slug varchar(100) not null unique, display_name varchar(180) not null,
 playback_url varchar(1200), status varchar(32) not null default 'not_connected',
 enabled boolean not null default false, created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create table if not exists public.presenter_playout_items (
 id varchar(36) primary key, channel_id varchar(36) not null references public.presenter_playout_channels(id) on delete cascade,
 production_job_id varchar(36) not null references public.presenter_production_jobs(id) on delete restrict,
 position integer not null check (position > 0), scheduled_at timestamptz,
 status varchar(32) not null default 'queued', created_at timestamptz not null default now(),
 constraint uq_presenter_playout_channel_position unique(channel_id, position)
);
create index if not exists ix_presenter_playout_queue on public.presenter_playout_items(channel_id, status, scheduled_at);
do $$
begin
 if not exists (select 1 from pg_constraint where conname='programme_slots_presenter_profile_fkey'
   and conrelid='public.programme_slots'::regclass) then
   alter table public.programme_slots add constraint programme_slots_presenter_profile_fkey
   foreign key (presenter) references public.presenter_profiles(slug) on update cascade on delete set null;
 end if;
end $$;
insert into public.presenter_profiles
 (id,slug,display_name,voice_gender,role,default_language,supported_languages,candidate_engine_slug,candidate_voice_preset,voice_status,avatar_status,personality_brief)
values
 ('234-presenter-amara','amara','Amara','female','news_presenter','en','["en"]'::jsonb,'yarngpt2','idera','pending_audition','not_created','Calm, precise lead newsreader. Clear Nigerian English, measured delivery and careful treatment of uncertainty.'),
 ('234-presenter-zara','zara','Zara','female','news_presenter','en','["en"]'::jsonb,'yarngpt2','zainab','pending_audition','not_created','Confident current-affairs and business presenter. Warm, authoritative delivery without exaggerated performance.'),
 ('234-presenter-tunde','tunde','Tunde','male','news_presenter','en','["en"]'::jsonb,'yarngpt2','jude','pending_audition','not_created','Grounded general-news and sports presenter. Conversational but disciplined delivery and accurate Nigerian pronunciation.')
on conflict (slug) do nothing;
insert into public.presenter_engines
 (id,slug,name,engine_type,repository_url,model_url,code_license,weights_license,commercial_status,supported_languages,capabilities,evaluation_status,enabled,notes)
values
 ('234-engine-yarngpt2','yarngpt2','YarnGPT2 — Nigerian-accented English','tts','https://github.com/saheedniyi02/yarngpt','https://huggingface.co/saheedniyi/YarnGPT2','readme_claims_mit_license_file_missing','apache-2.0','legal_review_and_voice_audition_required','["en"]'::jsonb,'["nigerian_accented_english","multi_voice","24khz_audio"]'::jsonb,'not_auditioned',false,'Candidate only. Upstream README claims MIT but the public repository root did not contain a LICENSE file. Confirm code, training-data/performer rights and voice identity before commercial use.'),
 ('234-engine-publica-omnivoice','publica-nigeria-omnivoice','Nigeria Multilanguage TTS — OmniVoice fine-tune','tts','https://huggingface.co/publica-ai/Nigeria-multilanguage-tts','https://huggingface.co/publica-ai/Nigeria-multilanguage-tts','apache-2.0','apache-2.0','legal_review_and_native_audition_required','["en","ha","ig","yo"]'::jsonb,'["multilingual_tts","nigerian_languages"]'::jsonb,'not_auditioned',false,'Candidate only. Public model card evaluation set is small; Yoruba quality needs particular scrutiny. Confirm training-data and voice rights and run native-speaker tests.'),
 ('234-engine-sadtalker','sadtalker','SadTalker — audio-driven talking-head renderer','avatar_renderer','https://github.com/OpenTalker/SadTalker','https://github.com/OpenTalker/SadTalker/releases','apache-2.0','third_party_review_required','third_party_checkpoint_and_face_rights_review_required','["audio_driven"]'::jsonb,'["portrait_animation","audio_driven_video","mp4_render"]'::jsonb,'not_auditioned',false,'Candidate renderer only. Review every checkpoint and third-party dependency licence; use only original synthetic presenter artwork with documented rights.'),
 ('234-engine-musetalk','musetalk','MuseTalk 1.5 — audio-driven lip synchronisation','lip_sync','https://github.com/TMElyralab/MuseTalk','https://huggingface.co/TMElyralab/MuseTalk','mit','dataset_and_third_party_review_required','weights_and_dependency_clearance_required','["audio_driven"]'::jsonb,'["lip_sync","real_time_research_candidate"]'::jsonb,'not_auditioned',false,'Candidate lip-sync stage. Code is MIT; do not assume all pretrained weights and third-party checkpoints are cleared for commercial use.')
on conflict (slug) do nothing;
insert into public.presenter_playout_channels (id,slug,display_name,status,enabled)
values ('234-news-preview-channel','234-news-preview','234 News — Preview Playout','not_connected',false)
on conflict (slug) do nothing;
with ranked as (
 select id,row_number() over(order by weekday,start_time,programme_id,id) rn
 from public.programme_slots where active=true and presenter is null
)
update public.programme_slots s
set presenter=case ((ranked.rn-1)%3) when 0 then 'amara' when 1 then 'zara' else 'tunde' end
from ranked where s.id=ranked.id;
alter table public.presenter_profiles enable row level security;
alter table public.presenter_engines enable row level security;
alter table public.presenter_engine_reviews enable row level security;
alter table public.presenter_pronunciations enable row level security;
alter table public.presenter_pronunciation_reviews enable row level security;
alter table public.presenter_production_jobs enable row level security;
alter table public.presenter_media_reviews enable row level security;
alter table public.presenter_playout_channels enable row level security;
alter table public.presenter_playout_items enable row level security;
revoke all on public.presenter_profiles from anon, authenticated;
revoke all on public.presenter_engines from anon, authenticated;
revoke all on public.presenter_engine_reviews from anon, authenticated;
revoke all on public.presenter_pronunciations from anon, authenticated;
revoke all on public.presenter_pronunciation_reviews from anon, authenticated;
revoke all on public.presenter_production_jobs from anon, authenticated;
revoke all on public.presenter_media_reviews from anon, authenticated;
revoke all on public.presenter_playout_channels from anon, authenticated;
revoke all on public.presenter_playout_items from anon, authenticated;