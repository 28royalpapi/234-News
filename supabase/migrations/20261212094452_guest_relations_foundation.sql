-- Guest Relations and interview management foundation for 234 News.
-- Private records: access only through the authenticated server-side operator API.
create table if not exists public.guests (
 id varchar(36) primary key, full_name varchar(240) not null,
 professional_title varchar(240), current_organisation varchar(300),
 primary_expertise varchar(240), expertise_areas jsonb not null default '[]'::jsonb,
 discovery_query text, relevance_score numeric(5,2) not null default 0 check(relevance_score between 0 and 100),
 suitability_reason text not null default '', relationship_status varchar(50) not null default 'identified'
 check(relationship_status in ('identified','research_in_progress','research_completed','awaiting_editorial_approval','invitation_prepared','invitation_sent','invitation_delivered','awaiting_response','interested','declined','requested_information','negotiating_availability','confirmed','meeting_scheduled','attended','did_not_attend','interview_completed','follow_up_required','do_not_contact')),
 profile_url varchar(1500), created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.guest_sources (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete cascade,
 source_type varchar(50) not null check(source_type in ('official_profile','institution_directory','academic_profile','publication','book','conference','previous_interview','company_profile','government_profile','other')),
 source_url varchar(1500) not null, publisher varchar(300), title text, published_at timestamptz,
 retrieved_at timestamptz not null default now(), excerpt text not null default '', supports_claim text not null default '',
 verification_status varchar(40) not null default 'unreviewed' check(verification_status in ('unreviewed','supports_claim','disputed','not_relevant')),
 notes text not null default '', created_at timestamptz not null default now(), unique(guest_id,source_url)
);
create table if not exists public.guest_credentials (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete cascade,
 credential_type varchar(80) not null, description text not null, institution varchar(300), date_or_period varchar(180),
 source_id varchar(36) references public.guest_sources(id) on delete set null,
 verification_status varchar(40) not null default 'unverified' check(verification_status in ('unverified','source_supported','editor_verified','disputed','not_publicly_documented')),
 created_at timestamptz not null default now()
);
create table if not exists public.guest_contact_methods (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete cascade,
 method_type varchar(30) not null check(method_type in ('professional_email','official_contact_form','institutional_phone','professional_profile')),
 contact_value varchar(1500) not null, source_url varchar(1500) not null,
 classification varchar(40) not null check(classification in ('public_professional','official_institutional_route')),
 verified_at timestamptz, active boolean not null default true, created_at timestamptz not null default now()
);
create unique index if not exists uq_guest_contact_value_active on public.guest_contact_methods(guest_id,method_type,lower(contact_value)) where active=true;
create table if not exists public.guest_research_profiles (
 guest_id varchar(36) primary key references public.guests(id) on delete cascade, biography text not null default '',
 qualifications jsonb not null default '[]'::jsonb, professional_experience jsonb not null default '[]'::jsonb,
 published_work jsonb not null default '[]'::jsonb, previous_public_interviews jsonb not null default '[]'::jsonb,
 relevance_explanation text not null default '', recommended_questions jsonb not null default '[]'::jsonb,
 reporting_gaps jsonb not null default '[]'::jsonb,
 research_status varchar(40) not null default 'research_in_progress' check(research_status in ('research_in_progress','research_completed','needs_more_sources','editor_review_required')),
 last_researched_at timestamptz, updated_at timestamptz not null default now()
);
create table if not exists public.guest_relationship_events (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete cascade,
 event_type varchar(80) not null, previous_status varchar(50), new_status varchar(50),
 actor_type varchar(30) not null default 'system' check(actor_type in ('system','editor','guest','email_gateway','meeting_provider')),
 actor_ref varchar(240), details jsonb not null default '{}'::jsonb, created_at timestamptz not null default now()
);
create table if not exists public.guest_do_not_contact (
 id varchar(36) primary key, guest_id varchar(36) references public.guests(id) on delete set null,
 contact_hash char(64), reason text not null, source varchar(80) not null default 'editorial',
 created_at timestamptz not null default now(), expires_at timestamptz, active boolean not null default true,
 check(guest_id is not null or contact_hash is not null)
);
create index if not exists ix_guest_dnc_hash_active on public.guest_do_not_contact(contact_hash) where active=true;
create index if not exists ix_guest_status_updated on public.guests(relationship_status,updated_at desc);
create table if not exists public.guest_invitations (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete restrict,
 contact_method_id varchar(36) references public.guest_contact_methods(id) on delete set null,
 programme_id varchar(36) references public.programmes(id) on delete set null,
 occurrence_id varchar(36) references public.programme_occurrences(id) on delete set null,
 topic text not null, subject varchar(500) not null, body text not null, proposed_start_at timestamptz,
 duration_minutes integer not null default 20 check(duration_minutes between 5 and 240),
 timezone_name varchar(80) not null default 'Africa/Lagos',
 format varchar(30) not null default 'remote' check(format in ('remote','in_person','pre_recorded','panel')),
 recording_notice text not null default '',
 status varchar(40) not null default 'draft'
 check(status in ('draft','awaiting_editorial_approval','approved_for_sending','queued','sent','delivered','bounced','awaiting_response','interested','declined','requested_information','reschedule_requested','cancelled','suppressed')),
 approved_by varchar(180), approved_at timestamptz, sent_at timestamptz, provider_message_id varchar(500),
 idempotency_key varchar(120) unique, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index if not exists ix_guest_invitations_status_created on public.guest_invitations(status,created_at desc);
create table if not exists public.guest_responses (
 id varchar(36) primary key, invitation_id varchar(36) not null references public.guest_invitations(id) on delete cascade,
 provider_message_id varchar(500) unique, thread_id varchar(500), subject varchar(500),
 received_at timestamptz not null default now(), body_excerpt text not null default '',
 intent varchar(40) not null default 'needs_human_review'
 check(intent in ('acceptance','decline','reschedule','request_information','delegate','meeting_format_question','unsubscribe','bounce','needs_human_review')),
 proposed_times jsonb not null default '[]'::jsonb, confidence numeric(4,3) check(confidence between 0 and 1),
 requires_human_review boolean not null default true, processed_at timestamptz, created_at timestamptz not null default now()
);
create table if not exists public.interviews (
 id varchar(36) primary key, programme_id varchar(36) references public.programmes(id) on delete set null,
 occurrence_id varchar(36) references public.programme_occurrences(id) on delete set null,
 topic text not null, proposed_start_at timestamptz, confirmed_start_at timestamptz, end_at timestamptz,
 timezone_name varchar(80) not null default 'Africa/Lagos',
 format varchar(30) not null default 'remote' check(format in ('remote','in_person','pre_recorded','panel')),
 status varchar(40) not null default 'proposed'
 check(status in ('proposed','awaiting_guest_confirmation','confirmed','waiting_for_guest','guest_joined','guest_disconnected','guest_absent','cancelled','in_progress','completed','fallback_activated')),
 attendance_status varchar(40) not null default 'not_expected'
 check(attendance_status in ('not_expected','waiting_for_guest','joined','connection_problems','temporarily_disconnected','absent','cancelled','in_progress','completed')),
 recording_consent_status varchar(40) not null default 'not_requested'
 check(recording_consent_status in ('not_requested','requested','granted','declined','withdrawn')),
 editorial_approved boolean not null default false, technical_ready boolean not null default false,
 backup_programme text not null default '', created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(), check(end_at is null or confirmed_start_at is null or end_at>confirmed_start_at)
);
create table if not exists public.interview_guests (
 interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 guest_id varchar(36) not null references public.guests(id) on delete restrict,
 invitation_id varchar(36) references public.guest_invitations(id) on delete set null,
 role varchar(40) not null default 'guest', confirmation_status varchar(40) not null default 'pending',
 created_at timestamptz not null default now(), primary key(interview_id,guest_id)
);
create table if not exists public.interview_availability (
 id varchar(36) primary key, guest_id varchar(36) not null references public.guests(id) on delete cascade,
 interview_id varchar(36) references public.interviews(id) on delete cascade,
 starts_at timestamptz not null, ends_at timestamptz not null,
 timezone_name varchar(80) not null default 'Africa/Lagos',
 availability_status varchar(30) not null default 'proposed'
 check(availability_status in ('proposed','available','unavailable','selected','withdrawn')),
 source_response_id varchar(36) references public.guest_responses(id) on delete set null,
 created_at timestamptz not null default now(), check(ends_at>starts_at)
);
create table if not exists public.interview_questions (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 position integer not null, question_type varchar(40) not null default 'primary', question_text text not null,
 evidence_refs jsonb not null default '[]'::jsonb, asked_at timestamptz,
 answer_notes text not null default '', status varchar(30) not null default 'prepared',
 created_at timestamptz not null default now(), unique(interview_id,position)
);
create table if not exists public.interview_briefings (
 interview_id varchar(36) primary key references public.interviews(id) on delete cascade,
 guest_biography text not null default '', verified_credentials jsonb not null default '[]'::jsonb,
 published_work jsonb not null default '[]'::jsonb, previous_interviews jsonb not null default '[]'::jsonb,
 topic_research jsonb not null default '[]'::jsonb, key_statistics jsonb not null default '[]'::jsonb,
 primary_questions jsonb not null default '[]'::jsonb, follow_up_questions jsonb not null default '[]'::jsonb,
 open_claims_to_clarify jsonb not null default '[]'::jsonb, producer_notes text not null default '',
 prepared_at timestamptz not null default now(), requires_editorial_review boolean not null default true
);
create table if not exists public.meeting_rooms (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 provider varchar(30) not null check(provider in ('livekit','jitsi','local_test')),
 provider_room_name varchar(240) not null, join_url varchar(1500), access_token_hash char(64),
 status varchar(30) not null default 'provisioning' check(status in ('provisioning','ready','active','ended','failed','expired')),
 waiting_room_enabled boolean not null default true, host_controls_enabled boolean not null default true,
 expires_at timestamptz not null, created_at timestamptz not null default now(), ended_at timestamptz,
 unique(provider,provider_room_name)
);
create table if not exists public.meeting_participants (
 id varchar(36) primary key, meeting_room_id varchar(36) not null references public.meeting_rooms(id) on delete cascade,
 guest_id varchar(36) references public.guests(id) on delete set null, participant_identity varchar(240) not null,
 participant_role varchar(30) not null check(participant_role in ('host','producer','guest','ai_presenter')),
 joined_at timestamptz, left_at timestamptz, connection_state varchar(30) not null default 'invited',
 created_at timestamptz not null default now()
);
create table if not exists public.meeting_events (
 id varchar(36) primary key, meeting_room_id varchar(36) not null references public.meeting_rooms(id) on delete cascade,
 participant_id varchar(36) references public.meeting_participants(id) on delete set null,
 event_type varchar(60) not null, event_payload jsonb not null default '{}'::jsonb,
 occurred_at timestamptz not null default now()
);
create table if not exists public.recording_consents (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 guest_id varchar(36) not null references public.guests(id) on delete cascade,
 consent_status varchar(30) not null check(consent_status in ('requested','granted','declined','withdrawn')),
 notice_version varchar(80) not null, notice_text text not null, consented_at timestamptz,
 withdrawn_at timestamptz, created_at timestamptz not null default now(), unique(interview_id,guest_id)
);
create table if not exists public.interview_recordings (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 storage_provider varchar(40) not null, storage_object_key varchar(1500) not null,
 media_type varchar(30) not null, duration_seconds integer, checksum_sha256 char(64), retention_until timestamptz,
 status varchar(30) not null default 'pending_consent' check(status in ('pending_consent','recording','stored','quarantined','deleted')),
 created_at timestamptz not null default now()
);
create table if not exists public.interview_transcripts (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 recording_id varchar(36) references public.interview_recordings(id) on delete set null,
 language_code varchar(20), transcript_text text not null default '', segments jsonb not null default '[]'::jsonb,
 diarisation_status varchar(30) not null default 'not_started', editorial_review_status varchar(30) not null default 'pending',
 created_at timestamptz not null default now()
);
create table if not exists public.interview_claims (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 transcript_id varchar(36) references public.interview_transcripts(id) on delete set null,
 guest_id varchar(36) references public.guests(id) on delete set null, claim_text text not null,
 claim_type varchar(30) not null default 'factual_claim', verification_status varchar(40) not null default 'unverified',
 supporting_evidence jsonb not null default '[]'::jsonb, conflicting_evidence jsonb not null default '[]'::jsonb,
 created_at timestamptz not null default now()
);
create table if not exists public.interview_followups (
 id varchar(36) primary key, interview_id varchar(36) not null references public.interviews(id) on delete cascade,
 guest_id varchar(36) references public.guests(id) on delete set null,
 followup_type varchar(40) not null, description text not null, due_at timestamptz,
 status varchar(30) not null default 'open', created_at timestamptz not null default now()
);
create table if not exists public.programme_fallbacks (
 id varchar(36) primary key, occurrence_id varchar(36) references public.programme_occurrences(id) on delete cascade,
 interview_id varchar(36) references public.interviews(id) on delete cascade,
 backup_type varchar(40) not null default 'prepared_analysis', backup_title varchar(300) not null,
 backup_rundown jsonb not null default '[]'::jsonb, trigger_after_minutes integer not null default 5 check(trigger_after_minutes between 1 and 60),
 status varchar(30) not null default 'prepared' check(status in ('prepared','activated','cancelled','completed')),
 activated_at timestamptz, created_at timestamptz not null default now(),
 check(occurrence_id is not null or interview_id is not null)
);
create index if not exists ix_interview_calendar on public.interviews(confirmed_start_at,status);
create index if not exists ix_guest_availability_window on public.interview_availability(guest_id,starts_at,ends_at);
create index if not exists ix_meeting_events_room_time on public.meeting_events(meeting_room_id,occurred_at desc);
create index if not exists ix_interview_claims_status on public.interview_claims(verification_status,created_at desc);
do $$
declare t text;
begin
 foreach t in array array[
  'guests','guest_sources','guest_credentials','guest_contact_methods','guest_research_profiles',
  'guest_relationship_events','guest_do_not_contact','guest_invitations','guest_responses',
  'interviews','interview_guests','interview_availability','interview_questions','interview_briefings',
  'meeting_rooms','meeting_participants','meeting_events','recording_consents','interview_recordings',
  'interview_transcripts','interview_claims','interview_followups','programme_fallbacks'
 ] loop
  execute format('alter table public.%I enable row level security',t);
  execute format('revoke all on table public.%I from anon, authenticated',t);
  execute format('grant all on table public.%I to service_role',t);
 end loop;
end $$;
