from __future__ import annotations

from sqlalchemy.orm import Session

from app.orchestration_models import NewsroomAgent


AGENTS = (
    {
        "slug": "news-discovery",
        "department": "News gathering",
        "display_name": "News Discovery Agent",
        "responsibility": "Find newly published Nigerian and international developments, retain timestamps and source provenance, and flag ongoing events separately from old background stories.",
        "execution_mode": "existing_research_worker",
        "autonomy_scope": ["poll_registered_sources", "identify_new_articles", "rank_relevance", "flag_stale_material"],
        "mandatory_human_gates": ["story_publication", "live_event_declaration"],
        "available": True,
    },
    {
        "slug": "desk-research",
        "department": "Research",
        "display_name": "Desk Research Agents",
        "responsibility": "Research assigned editorial desks, compare primary and secondary reporting, and create source-cited briefs using retrieved evidence.",
        "execution_mode": "existing_research_worker",
        "autonomy_scope": ["retrieve_evidence", "draft_research_briefs", "identify_open_questions"],
        "mandatory_human_gates": ["editorial_script_approval"],
        "available": True,
    },
    {
        "slug": "story-verification",
        "department": "Verification",
        "display_name": "Story Verification Agent",
        "responsibility": "Prepare corroboration and contradiction assessments; never convert a model confidence score into editorial confirmation.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["compare_reporting_groups", "surface_conflicts", "prepare_verification_packet"],
        "mandatory_human_gates": ["evidence_acceptance", "story_confirmation", "editorial_publication"],
        "available": False,
    },
    {
        "slug": "source-data",
        "department": "Data verification",
        "display_name": "Source Data Verification Agent",
        "responsibility": "Check source identity, metric labels, units, reference periods and corroborating numeric observations.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["normalize_observation", "find_period_mismatch", "prepare_data_review_packet"],
        "mandatory_human_gates": ["structured_data_verification"],
        "available": False,
    },
    {
        "slug": "visual-rights",
        "department": "Visual journalism",
        "display_name": "Visual Research and Rights Agent",
        "responsibility": "Find event-relevant visuals and assemble provenance, licence and attribution information for editor review.",
        "execution_mode": "review_assistant",
        "autonomy_scope": ["search_visual_assets", "check_provenance_fields", "flag_illustrative_media"],
        "mandatory_human_gates": ["reuse_rights_approval", "broadcast_visual_clearance"],
        "available": True,
    },
    {
        "slug": "rundown-producer",
        "department": "Programme production",
        "display_name": "Rundown Producer Agent",
        "responsibility": "Build timed programme rundowns and presenter scripts from verified, approved research without inventing source facts.",
        "execution_mode": "existing_ollama_worker",
        "autonomy_scope": ["draft_rundown", "draft_narration", "estimate_segment_timing"],
        "mandatory_human_gates": ["rundown_editorial_approval"],
        "available": True,
    },
    {
        "slug": "guest-relations",
        "department": "Guest Relations",
        "display_name": "Guest Relations Agent",
        "responsibility": "Research public professional context, prepare invitation drafts, track replies and suggest meeting slots.",
        "execution_mode": "approval_gated_workflow",
        "autonomy_scope": ["public_source_research", "draft_invitation", "classify_inbound_response", "propose_meeting"],
        "mandatory_human_gates": ["approve_each_outbound_message", "confirm_guest_booking", "recording_consent"],
        "available": False,
    },
    {
        "slug": "interview-host",
        "department": "Live interviews",
        "display_name": "Conversational Presenter Agent",
        "responsibility": "Conduct approved interview conversations using programme briefs and a controlled local knowledge pack; distinguish known facts from uncertainty and allow interruption.",
        "execution_mode": "interactive_local_model",
        "autonomy_scope": ["retrieve_approved_brief", "ask_follow_up_question", "summarize_guest_answer", "request_human_help"],
        "mandatory_human_gates": ["guest_identity_and_consent", "editorial_interview_approval", "human_takeover_on_uncertainty"],
        "available": False,
    },
    {
        "slug": "presenter-production",
        "department": "Presenter studio",
        "display_name": "Presenter Production Agent",
        "responsibility": "Turn an approved rundown segment into synthetic presenter audio/video, apply pronunciation rules and prepare a review copy.",
        "execution_mode": "presenter_render_worker",
        "autonomy_scope": ["render_approved_script", "apply_approved_pronunciations", "prepare_video_review"],
        "mandatory_human_gates": ["voice_audition", "avatar_rights_approval", "final_media_approval"],
        "available": True,
    },
    {
        "slug": "broadcast-director",
        "department": "Broadcast operations",
        "display_name": "Broadcast Director Agent",
        "responsibility": "Check show readiness, assemble approved presenter segments into a programme master and request the authorised on-air release.",
        "execution_mode": "broadcast_control_worker",
        "autonomy_scope": ["check_programme_readiness", "assemble_approved_segments", "prepare_stream_session"],
        "mandatory_human_gates": ["programme_release_approval", "live_start_authorisation", "breaking_news_override"],
        "available": True,
    },
    {
        "slug": "web-publisher",
        "department": "Digital publishing",
        "display_name": "Website Publisher Agent",
        "responsibility": "Publish only approved programme masters and metadata to the public 234 News media library and live player.",
        "execution_mode": "publication_worker",
        "autonomy_scope": ["publish_approved_media", "update_public_watch_feed", "retry_transient_delivery"],
        "mandatory_human_gates": ["release_approval"],
        "available": True,
    },
    {
        "slug": "youtube-publisher",
        "department": "Social and video distribution",
        "display_name": "YouTube Publisher Agent",
        "responsibility": "Upload approved programme recordings and prepare scheduled live broadcasts using the authorised 234 News YouTube account.",
        "execution_mode": "oauth_publication_worker",
        "autonomy_scope": ["upload_approved_recording", "prepare_youtube_live_event", "report_platform_status"],
        "mandatory_human_gates": ["youtube_account_authorisation", "release_approval", "live_stream_approval"],
        "available": True,
    },
    {
        "slug": "commercial-management",
        "department": "Commercial",
        "display_name": "Advertising and Sponsorship Agent",
        "responsibility": "Organize advertiser CRM, campaign inventory, sponsor delivery reports and quote preparation without changing editorial coverage.",
        "execution_mode": "commercial_assistant",
        "autonomy_scope": ["prepare_media_kit", "track_campaign_delivery", "prepare_quote_draft"],
        "mandatory_human_gates": ["price_approval", "contract_approval", "creative_clearance"],
        "available": False,
    },
    {
        "slug": "audience-insights",
        "department": "Audience and analytics",
        "display_name": "Audience Insights Agent",
        "responsibility": "Measure real website and video audience data and prepare campaign reports with source, time window and method attached.",
        "execution_mode": "analytics_worker",
        "autonomy_scope": ["aggregate_verified_metrics", "compare_campaign_delivery", "prepare_audience_report"],
        "mandatory_human_gates": ["external_report_release"],
        "available": False,
    },
    {
        "slug": "engineering-operations",
        "department": "Engineering operations",
        "display_name": "Newsroom Reliability Agent",
        "responsibility": "Monitor the app, database, Redis scheduler, AI workers and media pipeline; restart only pre-authorised allow-listed services through a separate watchdog.",
        "execution_mode": "health_monitor_and_limited_recovery",
        "autonomy_scope": ["health_checks", "detect_stale_heartbeats", "restart_allowlisted_app_container", "record_incident"],
        "mandatory_human_gates": ["database_recovery", "schema_changes", "secret_rotation", "data_repair"],
        "available": True,
    },
)


def seed_agent_registry(db: Session) -> int:
    created = 0
    for spec in AGENTS:
        row = db.query(NewsroomAgent).filter(NewsroomAgent.slug == spec["slug"]).first()
        if row is None:
            row = NewsroomAgent(slug=spec["slug"], **{k: v for k, v in spec.items() if k != "slug"})
            db.add(row)
            created += 1
        else:
            for key, value in spec.items():
                if key != "slug":
                    setattr(row, key, value)
    db.commit()
    return created
