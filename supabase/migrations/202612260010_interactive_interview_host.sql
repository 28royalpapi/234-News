-- Conversational AI presenter host: private, consent-gated sessions and auditable turns.
create table if not exists public.interview_engine_candidates (
 slug varchar(100) primary key,
 engine_type varchar(32) not null check (engine_type in ('brain','asr','tts','avatar','lip_sync','turn_detector','orchestration')),
 name varchar(180) not null,
 repository_url varchar(1200) not null,
 model_url varchar(1200),
 code_license varchar(100) not null default 'unknown',
 weights_license varchar(120) not null default 'unknown',
 commercial_status varchar(100) not null default 'review_required',
 supported_languages jsonb not null default '[]'::jsonb,
 capabilities jsonb not null default '[]'::jsonb,
 enabled boolean not null default false,
 notes text not null default '',
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create table if not exists public.interview_host_sessions (
 id varchar(36) primary key,
 interview_id varchar(36) not null,
 guest_id varchar(36) not null,
 guest_name varchar(240) not null,
 consent_record_id varchar(36) not null,
 consent_verified_at timestamptz not null,
 editorial_approved_at timestamptz not null,
 started_by varchar(180) not null,
 model_slug varchar(100) not null default 'qwen3.5-4b',
 status varchar(32) not null default 'active'
   check(status in ('active','ended','needs_human','consent_revoked','model_unavailable','failed')),
 context_snapshot jsonb not null default '{}'::jsonb,
 message_count integer not null default 0 check(message_count >= 0),
 last_activity_at timestamptz not null default now(),
 ended_at timestamptz,
 ended_by varchar(180),
 end_reason text,
 created_at timestamptz not null default now()
);
create index if not exists ix_interview_host_sessions_interview on public.interview_host_sessions(interview_id,created_at desc);
create index if not exists ix_interview_host_sessions_status on public.interview_host_sessions(status,created_at desc);
create unique index if not exists uq_interview_host_one_active_session
 on public.interview_host_sessions(interview_id) where status='active';

create table if not exists public.interview_host_messages (
 id varchar(36) primary key,
 session_id varchar(36) not null references public.interview_host_sessions(id) on delete cascade,
 turn_number integer not null check(turn_number > 0),
 role varchar(24) not null check(role in ('system_event','guest','assistant','producer')),
 content text not null,
 cited_source_ids jsonb not null default '[]'::jsonb,
 knowledge_status varchar(32) not null default 'not_assessed',
 requires_human_follow_up boolean not null default false,
 model_name varchar(120),
 generation_ms integer,
 created_at timestamptz not null default now(),
 constraint uq_interview_host_session_turn unique(session_id,turn_number)
);
create index if not exists ix_interview_host_messages_session on public.interview_host_messages(session_id,created_at);

insert into public.interview_engine_candidates
(slug,engine_type,name,repository_url,model_url,code_license,weights_license,commercial_status,supported_languages,capabilities,enabled,notes)
values
('mynah-realtime','orchestration','Mynah real-time digital human stack','https://github.com/honwee/mynah','https://github.com/honwee/mynah','apache-2.0','component_specific_review_required','review_required','["en"]'::jsonb,'["webRTC","barge_in","rag","local_llm","tts_adapter","avatar_workers","session_control"]'::jsonb,false,'Candidate only. Review each model, container image, runtime and default endpoint. Keep admin APIs private; add domain/origin allowlists and authentication before exposing browser sessions.'),
('qwen3.5-4b','brain','Qwen 3.5 4B local interview brain','https://github.com/QwenLM/Qwen3.5','https://huggingface.co/Qwen/Qwen3.5-4B','apache-2.0','apache-2.0','review_required_until_local_audition','["en"]'::jsonb,'["local_dialogue","structured_json","brief_rag","uncertainty_handling"]'::jsonb,false,'Candidate local model. Not downloaded or tested on the 234 News host. Must be grounded in approved interview context and pass Nigerian English question/answer tests.'),
('mynah-flashhead','avatar','Mynah FlashHead talking-head renderer','https://github.com/honwee/mynah','https://github.com/Soul-AILab/SoulX-FlashHead','apache-2.0','apache-2.0_with_ltx_vae_variant_check','review_required_until_checkpoint_review','["audio_driven"]'::jsonb,'["portrait_animation","half_body","expressions","gesture"]'::jsonb,false,'Mynah documents FlashHead Apache-2.0. Avoid the Lite variant until the LTX-Video VAE terms are checked. Use only original synthetic 234 News character art.'),
('mynah-wav2lips','lip_sync','Mynah wav2lipLS lip-sync worker','https://github.com/honwee/mynah','https://github.com/honwee/mynah','mit_family_architecture','self_trained_weights_training_data_must_be_cleared','review_required_until_training_data_clearance','["audio_driven"]'::jsonb,'["low_latency_lip_sync","audio_to_mouth_motion"]'::jsonb,false,'Mynah distinguishes this from classic research-only Wav2Lip. Verify the actual weights release and training-data rights before use.'),
('mynah-smart-turn','turn_detector','Mynah Smart Turn v3.2 endpoint detector','https://github.com/honwee/mynah','https://github.com/honwee/mynah/tree/main/workers/turn','bsd-2-clause','bsd-2-clause','review_required_until_package_review','["audio"]'::jsonb,'["barge_in","turn_end_detection","onnx_cpu"]'::jsonb,false,'Candidate turn detector. Confirm exact bundled model/version and notices in the pinned deployment revision.'),
('talking-avatar-browser','avatar','Talking Avatar browser 3D character SDK','https://github.com/interviewflowai/talking-avatar','https://github.com/interviewflowai/talking-avatar','mit','custom_glb_asset_rights_required','review_required_until_character_audition','["browser_audio_visemes"]'::jsonb,'["glb_avatar","audio_visemes","facial_animation"]'::jsonb,false,'Browser close-up/3D SDK candidate, not a complete cinematic programme video pipeline. Use an original commissioned/generated GLB with cleared texture/rig assets.')
on conflict (slug) do nothing;

alter table public.interview_engine_candidates enable row level security;
alter table public.interview_host_sessions enable row level security;
alter table public.interview_host_messages enable row level security;
revoke all on public.interview_engine_candidates from anon, authenticated;
revoke all on public.interview_host_sessions from anon, authenticated;
revoke all on public.interview_host_messages from anon, authenticated;
