from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.orchestration_models import AgentJob, NewsroomAgent


AGENTS = (
    {
        "slug": "news-discovery",
        "department": "News gathering",
        "display_name": "News Discovery Agent",
        "responsibility": "Find newly published Nigerian and international developments, retain timestamps and source provenance, and flag ongoing events separately from old background stories.",
        "execution_mode": "existing_research_worker",
        "autonomy_scope": ["poll_registered_sources", "identify_new_articles", "rank_relevance", "flag_stale_material"],
        "mandatory_human_gates": ["story_publication", "live_event_declaration"],
    },
    {
        "slug": "desk-research",
        "department": "Research",
        "display_name": "Desk Research Agents",
        "responsibility": "Research assigned editorial desks, compare primary and secondary reporting, and create source-cited briefs using retrieved evidence.",
        "execution_mode": "existing_research_worker",
        "autonomy_scope": ["retrieve_evidence", "draft_research_briefs", "identify_open_questions"],
        "mandatory_human_gates": ["editorial_script_approval"],
    },
    {
        "slug": "story-verification",
        "department": "Verification",
        "display_name": "Story Verification Agent",
        "responsibility": "Prepare corroboration and contradiction assessments; never convert a model confidence score into editorial confirmation.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["compare_reporting_groups", "surface_conflicts", "prepare_verification_packet"],
        "mandatory_human_gates": ["evidence_acceptance", "story_confirmation", "editorial_publication"],
    },
    {
        "slug": "source-data",
        "department": "Data verification",
        "display_name": "Source Data Verification Agent",
        "responsibility": "Check source identity, metric labels, units, reference periods and corroborating numeric observations.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["normalize_observation", "find_period_mismatch", "prepare_data_review_packet"],
        "mandatory_human_gates": ["structured_data_verification"],
    },
    {
        "slug": "visual-rights",
        "department": "Visual journalism",
        "display_name": "Visual Research and Rights Agent",
        "responsibility": "Find event-relevant visuals and assemble provenance, licence and attribution information for editor review.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["search_visual_assets", "check_provenance_fields", "flag_illustrative_media"],
        "mandatory_human_gates": ["reuse_rights_approval", "broadcast_visual_clearance"],
    },
    {
        "slug": "rundown-producer",
        "department": "Programme production",
        "display_name": "Rundown Producer Agent",
        "responsibility": "Build timed programme rundowns and presenter scripts from verified, approved research without inventing source facts.",
        "execution_mode": "existing_ollama_worker",
        "autonomy_scope": ["draft_rundown", "draft_narration", "estimate_segment_timing"],
        "mandatory_human_gates": ["rundown_editorial_approval"],
    },
    {
        "slug": "guest-relations",
        "department": "Guest Relations",
        "display_name": "Guest Relations Agent",
        "responsibility": "Research public professional context, prepare invitation drafts, track replies and suggest meeting slots.",
        "execution_mode": "approval_gated_workflow",
        "autonomy_scope": ["public_source_research", "draft_invitation", "classify_inbound_response", "propose_meeting"],
        "mandatory_human_gates": ["approve_each_outbound_message", "confirm_guest_booking", "recording_consent"],
    },
    {
        "slug": "interview-host",
        "department": "Live interviews",
        "display_name": "Conversational Presenter Agent",
        "responsibility": "Conduct approved interview conversations using programme briefs and a controlled local knowledge pack; distinguish known facts from uncertainty and allow interruption.",
        "execution_mode": "interactive_local_model",
        "autonomy_scope": ["retrieve_approved_brief", "ask_follow_up_question", "summarize_guest_answer", "request_human_help"],
        "mandatory_human_gates": ["guest_identity_and_consent", "editorial_interview_approval", "human_takeover_on_uncertainty"],
    },
    {
        "slug": "presenter-production",
        "department": "Presenter studio",
        "display_name": "Presenter Production Agent",
        "responsibility": "Turn an approved rundown segment into synthetic presenter audio/video, apply pronunciation rules and prepare a review copy.",
        "execution_mode": "presenter_render_worker",
        "autonomy_scope": ["render_approved_script", "apply_approved_pronunciations", "prepare_video_review"],
        "mandatory_human_gates": ["voice_audition", "avatar_rights_approval", "final_media_approval"],
    },
    {
        "slug": "broadcast-director",
        "department": "Broadcast operations",
        "display_name": "Broadcast Director Agent",
        "responsibility": "Check show readiness, assemble approved presenter segments into a programme master and request the authorised on-air release.",
        "execution_mode": "broadcast_control_worker",
        "autonomy_scope": ["check_programme_readiness", "assemble_approved_segments", "prepare_stream_session"],
        "mandatory_human_gates": ["programme_release_approval", "live_start_authorisation", "breaking_news_override"],
    },
    {
        "slug": "web-publisher",
        "department": "Digital publishing",
        "display_name": "Website Publisher Agent",
        "responsibility": "Publish only approved programme masters and metadata to the public 234 News media library and live player.",
        "execution_mode": "publication_worker",
        "autonomy_scope": ["publish_approved_media", "update_public_watch_feed", "retry_transient_delivery"],
        "mandatory_human_gates": ["release_approval"],
    },
    {
        "slug": "youtube-publisher",
        "department": "Social and video distribution",
        "display_name": "YouTube Publisher Agent",
        "responsibility": "Upload approved programme recordings and prepare scheduled live broadcasts using the authorised 234 News YouTube account.",
        "execution_mode": "oauth_publication_worker",
        "autonomy_scope": ["upload_approved_recording", "prepare_youtube_live_event", "report_platform_status"],
        "mandatory_human_gates": ["youtube_account_authorisation", "release_approval", "live_stream_approval"],
    },
    {
        "slug": "social-distribution",
        "department": "Social media and audience distribution",
        "display_name": "Social Distribution Agent",
        "responsibility": "Prepare and distribute editor-approved programme releases to authorised 234 News social accounts, record provider receipts and report delivery failures without publishing unapproved claims.",
        "execution_mode": "approval_gated_multi_platform_publisher",
        "autonomy_scope": ["prepare_platform_copy", "publish_approved_releases", "record_external_receipts", "retry_transient_delivery"],
        "mandatory_human_gates": ["named_release_approval", "platform_account_authorisation", "platform_specific_content_review", "synthetic_media_disclosure"],
    },
    {
        "slug": "commercial-management",
        "department": "Commercial",
        "display_name": "Advertising and Sponsorship Agent",
        "responsibility": "Organize advertiser CRM, campaign inventory, sponsor delivery reports and quote preparation without changing editorial coverage.",
        "execution_mode": "commercial_assistant",
        "autonomy_scope": ["prepare_media_kit", "track_campaign_delivery", "prepare_quote_draft"],
        "mandatory_human_gates": ["price_approval", "contract_approval", "creative_clearance"],
    },
    {
        "slug": "audience-insights",
        "department": "Audience and analytics",
        "display_name": "Audience Insights Agent",
        "responsibility": "Measure real website and video audience data and prepare campaign reports with source, time window and method attached.",
        "execution_mode": "analytics_worker",
        "autonomy_scope": ["aggregate_verified_metrics", "compare_campaign_delivery", "prepare_audience_report"],
        "mandatory_human_gates": ["external_report_release"],
    },
    {
        "slug": "engineering-operations",
        "department": "Engineering operations",
        "display_name": "Newsroom Reliability Agent",
        "responsibility": "Monitor the app, database, Redis scheduler, AI workers and media pipeline; restart only pre-authorised allow-listed services through a separate watchdog.",
        "execution_mode": "health_monitor_and_limited_recovery",
        "autonomy_scope": ["health_checks", "detect_stale_heartbeats", "restart_allowlisted_app_container", "record_incident"],
        "mandatory_human_gates": ["database_recovery", "schema_changes", "secret_rotation", "data_repair"],
    },
    {
        "slug": "newsroom-director",
        "department": "Newsroom leadership",
        "display_name": "AI Newsroom Director",
        "responsibility": "Coordinate department handoffs, programme deadlines, breaking-news priority queues and stale-work escalation. It cannot verify facts, approve editorial releases or override an editor's hold.",
        "execution_mode": "cross_department_coordinator",
        "autonomy_scope": ["monitor_department_queues", "assign_approved_workflows", "escalate_freshness_risks", "prepare_shift_handover"],
        "mandatory_human_gates": ["story_verification", "editorial_decision", "programme_release_approval", "political_and_high_risk_content"],
    },
    {
        "slug": "social-intelligence",
        "department": "Social intelligence",
        "display_name": "Social Intelligence Agent",
        "responsibility": "Monitor permitted public web, Reddit and public YouTube signals for emerging topics and audience questions, preserve links and timestamps, then send leads to editorial research. It does not publish, message or treat popularity as evidence of truth.",
        "execution_mode": "public_signal_monitor",
        "autonomy_scope": ["monitor_public_sources", "identify_topic_velocity", "classify_audience_questions", "prepare_provenance_brief"],
        "mandatory_human_gates": ["story_corroboration", "source_rights_review", "editorial_publication"],
    },
    {
        "slug": "community-feedback",
        "department": "Audience and community",
        "display_name": "Audience and Community Agent",
        "responsibility": "Collect consented public feedback, classify corrections and audience questions, flag harmful content for human moderation and prepare periodic community reports. It never posts replies or removes criticism autonomously.",
        "execution_mode": "community_feedback_assistant",
        "autonomy_scope": ["classify_public_feedback", "route_correction_requests", "summarise_audience_questions", "flag_safety_concerns"],
        "mandatory_human_gates": ["public_reply", "content_moderation", "correction_decision", "user_data_export"],
    },
)


def refresh_agent_availability(
    db: Session,
    agent_slugs: set[str] | None = None,
    now: datetime | None = None,
) -> None:
    """Set working state from live, unexpired job leases only."""
    now = now or datetime.now(timezone.utc)
    agent_query = db.query(NewsroomAgent)
    active_query = db.query(AgentJob.agent_slug).filter(
        AgentJob.status == "running",
        AgentJob.lease_expires_at.is_not(None),
        AgentJob.lease_expires_at > now,
    )
    if agent_slugs is not None:
        if not agent_slugs:
            return
        agent_query = agent_query.filter(NewsroomAgent.slug.in_(agent_slugs))
        active_query = active_query.filter(AgentJob.agent_slug.in_(agent_slugs))
    active_agent_slugs = {row[0] for row in active_query.distinct().all()}
    for agent in agent_query.all():
        agent.available = agent.slug in active_agent_slugs


def seed_agent_registry(db: Session) -> int:
    """Seed definitions, then derive working status from real job leases."""
    created = 0
    for spec in AGENTS:
        values = {key: value for key, value in spec.items() if key not in {"slug", "available"}}
        row = db.query(NewsroomAgent).filter(NewsroomAgent.slug == spec["slug"]).first()
        if row is None:
            row = NewsroomAgent(slug=spec["slug"], **values)
            db.add(row)
            created += 1
        else:
            for key, value in values.items():
                setattr(row, key, value)
    refresh_agent_availability(db)
    db.commit()
    return created
