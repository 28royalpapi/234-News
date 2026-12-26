from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NewsroomAgent(Base):
    __tablename__ = "newsroom_agents"

    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    department: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str] = mapped_column(String(180))
    responsibility: Mapped[str] = mapped_column(Text)
    execution_mode: Mapped[str] = mapped_column(String(40))
    autonomy_scope: Mapped[list] = mapped_column(JSON, default=list)
    mandatory_human_gates: Mapped[list] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    available: Mapped[bool] = mapped_column(Boolean, default=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AgentJob(Base):
    __tablename__ = "agent_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_agent_jobs_idempotency"),
        Index("ix_agent_jobs_due", "status", "scheduled_at", "priority"),
        Index("ix_agent_jobs_lease", "status", "lease_expires_at"),
        Index("ix_agent_jobs_target", "target_type", "target_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_slug: Mapped[str] = mapped_column(ForeignKey("newsroom_agents.slug", ondelete="RESTRICT"))
    job_type: Mapped[str] = mapped_column(String(100))
    target_type: Mapped[str] = mapped_column(String(80), default="")
    target_id: Mapped[str] = mapped_column(String(80), default="")
    idempotency_key: Mapped[str] = mapped_column(String(220))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    priority: Mapped[int] = mapped_column(Integer, default=50)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=4)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    locked_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AgentJobEvent(Base):
    __tablename__ = "agent_job_events"
    __table_args__ = (Index("ix_agent_job_events_job_time", "job_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("agent_jobs.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(80))
    actor: Mapped[str] = mapped_column(String(180), default="agent-runtime")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentWorkflowRun(Base):
    __tablename__ = "agent_workflow_runs"
    __table_args__ = (Index("ix_agent_workflow_runs_occurrence", "occurrence_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    workflow_slug: Mapped[str] = mapped_column(String(100), default="daily-programme-production")
    status: Mapped[str] = mapped_column(String(32), default="queued")
    requested_by: Mapped[str] = mapped_column(String(180))
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentWorkflowStep(Base):
    __tablename__ = "agent_workflow_steps"
    __table_args__ = (
        UniqueConstraint("workflow_run_id", "step_key", name="uq_agent_workflow_step_key"),
        Index("ix_agent_workflow_steps_run", "workflow_run_id", "sequence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workflow_run_id: Mapped[str] = mapped_column(ForeignKey("agent_workflow_runs.id", ondelete="CASCADE"))
    step_key: Mapped[str] = mapped_column(String(100))
    agent_slug: Mapped[str] = mapped_column(ForeignKey("newsroom_agents.slug", ondelete="RESTRICT"))
    sequence: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="waiting")
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    blocker: Mapped[str] = mapped_column(Text, default="")
    agent_job_id: Mapped[str | None] = mapped_column(ForeignKey("agent_jobs.id", ondelete="SET NULL"), nullable=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BroadcastMaster(Base):
    __tablename__ = "broadcast_masters"
    __table_args__ = (UniqueConstraint("occurrence_id", name="uq_broadcast_master_occurrence"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    rundown_id: Mapped[str] = mapped_column(ForeignKey("rundowns.id", ondelete="RESTRICT"))
    asset_uri: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    segment_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="waiting_for_approved_segments")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BroadcastRelease(Base):
    __tablename__ = "broadcast_releases"
    __table_args__ = (
        UniqueConstraint("master_id", name="uq_broadcast_release_master"),
        Index("ix_broadcast_releases_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    master_id: Mapped[str] = mapped_column(ForeignKey("broadcast_masters.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="draft")
    approved_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BroadcastPublication(Base):
    __tablename__ = "broadcast_publications"
    __table_args__ = (
        UniqueConstraint("release_id", "destination", name="uq_broadcast_publication_destination"),
        Index("ix_broadcast_publications_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    release_id: Mapped[str] = mapped_column(ForeignKey("broadcast_releases.id", ondelete="CASCADE"))
    destination: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="queued")
    external_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    public_url: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LiveBroadcastSession(Base):
    __tablename__ = "live_broadcast_sessions"
    __table_args__ = (
        UniqueConstraint("occurrence_id", name="uq_live_broadcast_occurrence"),
        Index("ix_live_broadcast_sessions_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    master_id: Mapped[str] = mapped_column(ForeignKey("broadcast_masters.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(32), default="prepared")
    web_hls_url: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    youtube_broadcast_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    youtube_stream_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    youtube_video_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    youtube_stream_target_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    youtube_privacy_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    youtube_lifecycle_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BroadcastEvent(Base):
    __tablename__ = "broadcast_events"
    __table_args__ = (Index("ix_broadcast_events_session", "session_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("live_broadcast_sessions.id", ondelete="SET NULL"), nullable=True)
    release_id: Mapped[str | None] = mapped_column(ForeignKey("broadcast_releases.id", ondelete="SET NULL"), nullable=True)
    actor: Mapped[str] = mapped_column(String(180))
    event_type: Mapped[str] = mapped_column(String(80))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OpsIncident(Base):
    __tablename__ = "ops_incidents"
    __table_args__ = (Index("ix_ops_incidents_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    service: Mapped[str] = mapped_column(String(80))
    incident_type: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str] = mapped_column(String(20), default="warning")
    status: Mapped[str] = mapped_column(String(24), default="open")
    message: Mapped[str] = mapped_column(Text)
    recovery_action: Mapped[str] = mapped_column(String(80), default="none")
    container_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    restart_count: Mapped[int] = mapped_column(Integer, default=0)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InterviewEngineCandidate(Base):
    __tablename__ = "interview_engine_candidates"

    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    engine_type: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(180))
    repository_url: Mapped[str] = mapped_column(String(1200))
    model_url: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    code_license: Mapped[str] = mapped_column(String(100), default="unknown")
    weights_license: Mapped[str] = mapped_column(String(120), default="unknown")
    commercial_status: Mapped[str] = mapped_column(String(100), default="review_required")
    supported_languages: Mapped[list] = mapped_column(JSON, default=list)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class InterviewHostSession(Base):
    __tablename__ = "interview_host_sessions"
    __table_args__ = (
        Index("ix_interview_host_sessions_interview", "interview_id", "created_at"),
        Index("ix_interview_host_sessions_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    interview_id: Mapped[str] = mapped_column(String(36))
    guest_id: Mapped[str] = mapped_column(String(36))
    guest_name: Mapped[str] = mapped_column(String(240))
    consent_record_id: Mapped[str] = mapped_column(String(36))
    consent_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    editorial_approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_by: Mapped[str] = mapped_column(String(180))
    model_slug: Mapped[str] = mapped_column(String(100), default="qwen3.5-4b")
    status: Mapped[str] = mapped_column(String(32), default="active")
    context_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InterviewHostMessage(Base):
    __tablename__ = "interview_host_messages"
    __table_args__ = (
        Index("ix_interview_host_messages_session", "session_id", "created_at"),
        UniqueConstraint("session_id", "turn_number", name="uq_interview_host_session_turn"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_host_sessions.id", ondelete="CASCADE"))
    turn_number: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(24))
    content: Mapped[str] = mapped_column(Text)
    cited_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    knowledge_status: Mapped[str] = mapped_column(String(32), default="not_assessed")
    requires_human_follow_up: Mapped[bool] = mapped_column(Boolean, default=False)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    generation_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InterviewEngineReview(Base):
    __tablename__ = "interview_engine_reviews"
    __table_args__ = (Index("ix_interview_engine_reviews_engine", "engine_slug", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    engine_slug: Mapped[str] = mapped_column(ForeignKey("interview_engine_candidates.slug", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    code_license_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    weights_license_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    training_data_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    privacy_security_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    original_character_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    quality_audition_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SocialOAuthState(Base):
    """Short-lived one-time OAuth state used to prevent callback forgery."""

    __tablename__ = "social_oauth_states"
    __table_args__ = (
        Index("ix_social_oauth_states_expires_at", "expires_at"),
    )

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(24))
    redirect_uri: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[str] = mapped_column(String(180))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SocialProviderConnection(Base):
    """Encrypted OAuth tokens for 234 News channel accounts. Never expose token columns."""

    __tablename__ = "social_provider_connections"
    __table_args__ = (
        UniqueConstraint("provider", "account_id", name="uq_social_provider_account"),
        Index("ix_social_provider_connection_selected", "provider", "status", "selected"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(24))
    account_id: Mapped[str] = mapped_column(String(200))
    account_name: Mapped[str] = mapped_column(String(200), default="")
    encrypted_access_token: Mapped[str] = mapped_column(Text)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    provider_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="connected")
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    connected_by: Mapped[str] = mapped_column(String(180), default="234 News administrator")
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
