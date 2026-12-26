-- Autonomous newsroom orchestration, programme masters and broadcast distribution.
create table if not exists public.newsroom_agents (
 slug varchar(100) primary key,
 department varchar(100) not null,
 display_name varchar(180) not null,
 responsibility text not null,
 execution_mode varchar(40) not null,
 autonomy_scope jsonb not null default '[]'::jsonb,
 mandatory_human_gates jsonb not null default '[]'::jsonb,
 enabled boolean not null default true,
 available boolean not null default false,
 last_heartbeat_at timestamptz,
 last_error text,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create table if not exists public.agent_jobs (
 id varchar(36) primary key,
 agent_slug varchar(100) not null references public.newsroom_agents(slug) on delete restrict,
 job_type varchar(100) not null,
 target_type varchar(80) not null default '',
 target_id varchar(80) not null default '',
 idempotency_key varchar(220) not null unique,
 payload jsonb not null default '{}'::jsonb,
 result jsonb,
 status varchar(32) not null default 'queued',
 priority integer not null default 50,
 attempts integer not null default 0,
 max_attempts integer not null default 4,
 scheduled_at timestamptz not null default now(),
 locked_by varchar(100),
 locked_at timestamptz,
 lease_expires_at timestamptz,
 started_at timestamptz,
 completed_at timestamptz,
 last_error text,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create index if not exists ix_agent_jobs_due on public.agent_jobs(status,scheduled_at,priority);
create index if not exists ix_agent_jobs_lease on public.agent_jobs(status,lease_expires_at);
create index if not exists ix_agent_jobs_target on public.agent_jobs(target_type,target_id);
create table if not exists public.agent_job_events (
 id varchar(36) primary key,
 job_id varchar(36) not null references public.agent_jobs(id) on delete cascade,
 event_type varchar(80) not null,
 actor varchar(180) not null default 'agent-runtime',
 details jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now()
);
create index if not exists ix_agent_job_events_job_time on public.agent_job_events(job_id,created_at);
create table if not exists public.agent_workflow_runs (
 id varchar(36) primary key,
 occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete cascade,
 workflow_slug varchar(100) not null default 'daily-programme-production',
 status varchar(32) not null default 'queued',
 requested_by varchar(180) not null,
 context jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now(),
 started_at timestamptz,
 completed_at timestamptz
);
create index if not exists ix_agent_workflow_runs_occurrence on public.agent_workflow_runs(occurrence_id,created_at);
create table if not exists public.agent_workflow_steps (
 id varchar(36) primary key,
 workflow_run_id varchar(36) not null references public.agent_workflow_runs(id) on delete cascade,
 step_key varchar(100) not null,
 agent_slug varchar(100) not null references public.newsroom_agents(slug) on delete restrict,
 sequence integer not null,
 status varchar(32) not null default 'waiting',
 requires_human_approval boolean not null default false,
 blocker text not null default '',
 agent_job_id varchar(36) references public.agent_jobs(id) on delete set null,
 result jsonb not null default '{}'::jsonb,
 started_at timestamptz,
 completed_at timestamptz,
 constraint uq_agent_workflow_step_key unique(workflow_run_id,step_key)
);
create index if not exists ix_agent_workflow_steps_run on public.agent_workflow_steps(workflow_run_id,sequence);

create table if not exists public.broadcast_masters (
 id varchar(36) primary key,
 occurrence_id varchar(36) not null unique references public.programme_occurrences(id) on delete cascade,
 rundown_id varchar(36) not null references public.rundowns(id) on delete restrict,
 asset_uri varchar(1200),
 checksum_sha256 varchar(64),
 duration_seconds integer,
 segment_count integer not null default 0,
 status varchar(32) not null default 'waiting_for_approved_segments',
 last_error text,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create table if not exists public.broadcast_releases (
 id varchar(36) primary key,
 occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete cascade,
 master_id varchar(36) not null unique references public.broadcast_masters(id) on delete restrict,
 title varchar(240) not null,
 description text not null default '',
 tags jsonb not null default '[]'::jsonb,
 status varchar(32) not null default 'draft',
 approved_by varchar(180),
 approved_at timestamptz,
 published_at timestamptz,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create index if not exists ix_broadcast_releases_status_created on public.broadcast_releases(status,created_at desc);
create table if not exists public.broadcast_publications (
 id varchar(36) primary key,
 release_id varchar(36) not null references public.broadcast_releases(id) on delete cascade,
 destination varchar(32) not null,
 status varchar(32) not null default 'queued',
 external_id varchar(240),
 public_url varchar(1200),
 attempts integer not null default 0,
 last_error text,
 result_metadata jsonb not null default '{}'::jsonb,
 published_at timestamptz,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 constraint uq_broadcast_publication_destination unique(release_id,destination),
 constraint ck_broadcast_publication_destination check (destination in ('website','youtube'))
);
create index if not exists ix_broadcast_publications_status on public.broadcast_publications(status,created_at);
create table if not exists public.live_broadcast_sessions (
 id varchar(36) primary key,
 occurrence_id varchar(36) not null unique references public.programme_occurrences(id) on delete cascade,
 master_id varchar(36) not null references public.broadcast_masters(id) on delete restrict,
 title varchar(240) not null,
 status varchar(32) not null default 'prepared',
 web_hls_url varchar(1200),
 youtube_broadcast_id varchar(240),
 youtube_stream_id varchar(240),
 youtube_video_id varchar(240),
 youtube_stream_target_ciphertext text,
 youtube_privacy_status varchar(24),
 approved_by varchar(180),
 approved_at timestamptz,
 started_at timestamptz,
 ended_at timestamptz,
 last_health_at timestamptz,
 last_error text,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create index if not exists ix_live_broadcast_sessions_status on public.live_broadcast_sessions(status,created_at);
create table if not exists public.broadcast_events (
 id varchar(36) primary key,
 session_id varchar(36) references public.live_broadcast_sessions(id) on delete set null,
 release_id varchar(36) references public.broadcast_releases(id) on delete set null,
 actor varchar(180) not null,
 event_type varchar(80) not null,
 detail jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now()
);
create index if not exists ix_broadcast_events_session on public.broadcast_events(session_id,created_at);

insert into public.newsroom_agents
(slug,department,display_name,responsibility,execution_mode,autonomy_scope,mandatory_human_gates,enabled,available)
values
('news-discovery','News gathering','News Discovery Agent','Find newly published Nigerian and international developments, retain timestamps and source provenance, and flag ongoing events separately from old background stories.','existing_research_worker','["poll_registered_sources","identify_new_articles","rank_relevance","flag_stale_material"]','["story_publication","live_event_declaration"]',true,true),
('desk-research','Research','Desk Research Agents','Research assigned editorial desks, compare primary and secondary reporting, and create source-cited briefs using retrieved evidence.','existing_research_worker','["retrieve_evidence","draft_research_briefs","identify_open_questions"]','["editorial_script_approval"]',true,true),
('story-verification','Verification','Story Verification Agent','Prepare corroboration and contradiction assessments; never convert a model confidence score into editorial confirmation.','review_assistant','["compare_reporting_groups","surface_conflicts","prepare_verification_packet"]','["evidence_acceptance","story_confirmation","editorial_publication"]',true,false),
('source-data','Data verification','Source Data Verification Agent','Check source identity, metric labels, units, reference periods and corroborating numeric observations.','review_assistant','["normalize_observation","find_period_mismatch","prepare_data_review_packet"]','["structured_data_verification"]',true,false),
('visual-rights','Visual journalism','Visual Research and Rights Agent','Find event-relevant visuals and assemble provenance, licence and attribution information for editor review.','review_assistant','["search_visual_assets","check_provenance_fields","flag_illustrative_media"]','["reuse_rights_approval","broadcast_visual_clearance"]',true,true),
('rundown-producer','Programme production','Rundown Producer Agent','Build timed programme rundowns and presenter scripts from verified, approved research without inventing source facts.','existing_ollama_worker','["draft_rundown","draft_narration","estimate_segment_timing"]','["rundown_editorial_approval"]',true,true),
('guest-relations','Guest Relations','Guest Relations Agent','Research public professional context, prepare invitation drafts, track replies and suggest meeting slots.','approval_gated_workflow','["public_source_research","draft_invitation","classify_inbound_response","propose_meeting"]','["approve_each_outbound_message","confirm_guest_booking","recording_consent"]',true,false),
('interview-host','Live interviews','Conversational Presenter Agent','Conduct approved interview conversations using programme briefs and a controlled local knowledge pack; distinguish known facts from uncertainty and allow interruption.','interactive_local_model','["retrieve_approved_brief","ask_follow_up_question","summarize_guest_answer","request_human_help"]','["guest_identity_and_consent","editorial_interview_approval","human_takeover_on_uncertainty"]',true,false),
('presenter-production','Presenter studio','Presenter Production Agent','Turn an approved rundown segment into synthetic presenter audio/video, apply pronunciation rules and prepare a review copy.','presenter_render_worker','["render_approved_script","apply_approved_pronunciations","prepare_video_review"]','["voice_audition","avatar_rights_approval","final_media_approval"]',true,true),
('broadcast-director','Broadcast operations','Broadcast Director Agent','Check show readiness, assemble approved presenter segments into a programme master and request the authorised on-air release.','broadcast_control_worker','["check_programme_readiness","assemble_approved_segments","prepare_stream_session"]','["programme_release_approval","live_start_authorisation","breaking_news_override"]',true,true),
('web-publisher','Digital publishing','Website Publisher Agent','Publish only approved programme masters and metadata to the public 234 News media library and live player.','publication_worker','["publish_approved_media","update_public_watch_feed","retry_transient_delivery"]','["release_approval"]',true,true),
('youtube-publisher','Social and video distribution','YouTube Publisher Agent','Upload approved programme recordings and prepare scheduled live broadcasts using the authorised 234 News YouTube account.','oauth_publication_worker','["upload_approved_recording","prepare_youtube_live_event","report_platform_status"]','["youtube_account_authorisation","release_approval","live_stream_approval"]',true,true),
('commercial-management','Commercial','Advertising and Sponsorship Agent','Organize advertiser CRM, campaign inventory, sponsor delivery reports and quote preparation without changing editorial coverage.','commercial_assistant','["prepare_media_kit","track_campaign_delivery","prepare_quote_draft"]','["price_approval","contract_approval","creative_clearance"]',true,false),
('audience-insights','Audience and analytics','Audience Insights Agent','Measure real website and video audience data and prepare campaign reports with source, time window and method attached.','analytics_worker','["aggregate_verified_metrics","compare_campaign_delivery","prepare_audience_report"]','["external_report_release"]',true,false),
('engineering-operations','Engineering operations','Newsroom Reliability Agent','Monitor the app, database, Redis scheduler, AI workers and media pipeline; restart only pre-authorised allow-listed services through a separate watchdog.','health_monitor_and_limited_recovery','["health_checks","detect_stale_heartbeats","restart_allowlisted_app_container","record_incident"]','["database_recovery","schema_changes","secret_rotation","data_repair"]',true,true)
on conflict (slug) do nothing;

alter table public.newsroom_agents enable row level security;
alter table public.agent_jobs enable row level security;
alter table public.agent_job_events enable row level security;
alter table public.agent_workflow_runs enable row level security;
alter table public.agent_workflow_steps enable row level security;
alter table public.broadcast_masters enable row level security;
alter table public.broadcast_releases enable row level security;
alter table public.broadcast_publications enable row level security;
alter table public.live_broadcast_sessions enable row level security;
alter table public.broadcast_events enable row level security;

revoke all on public.newsroom_agents from anon, authenticated;
revoke all on public.agent_jobs from anon, authenticated;
revoke all on public.agent_job_events from anon, authenticated;
revoke all on public.agent_workflow_runs from anon, authenticated;
revoke all on public.agent_workflow_steps from anon, authenticated;
revoke all on public.broadcast_masters from anon, authenticated;
revoke all on public.broadcast_releases from anon, authenticated;
revoke all on public.broadcast_publications from anon, authenticated;
revoke all on public.live_broadcast_sessions from anon, authenticated;
revoke all on public.broadcast_events from anon, authenticated;
