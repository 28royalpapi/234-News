from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PresenterProfile(Base):
    __tablename__ = "presenter_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    voice_gender: Mapped[str] = mapped_column(String(24))
    role: Mapped[str] = mapped_column(String(80), default="news_presenter")
    default_language: Mapped[str] = mapped_column(String(12), default="en")
    supported_languages: Mapped[list] = mapped_column(JSON, default=list)
    candidate_engine_slug: Mapped[str] = mapped_column(String(100), default="yarngpt2")
    candidate_voice_preset: Mapped[str] = mapped_column(String(80))
    voice_status: Mapped[str] = mapped_column(String(40), default="pending_audition")
    avatar_status: Mapped[str] = mapped_column(String(40), default="not_created")
    avatar_asset_uri: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    personality_brief: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterEngine(Base):
    __tablename__ = "presenter_engines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    engine_type: Mapped[str] = mapped_column(String(32))
    repository_url: Mapped[str] = mapped_column(String(1200))
    model_url: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    code_license: Mapped[str] = mapped_column(String(80), default="unknown")
    weights_license: Mapped[str] = mapped_column(String(80), default="unknown")
    commercial_status: Mapped[str] = mapped_column(String(100), default="review_required")
    supported_languages: Mapped[list] = mapped_column(JSON, default=list)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    evaluation_status: Mapped[str] = mapped_column(String(100), default="not_auditioned")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterPronunciation(Base):
    __tablename__ = "presenter_pronunciations"
    __table_args__ = (
        UniqueConstraint("language", "term_normalized", name="uq_presenter_pronunciation_term"),
        Index("ix_presenter_pronunciations_status", "review_status", "language"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    language: Mapped[str] = mapped_column(String(12))
    term: Mapped[str] = mapped_column(String(240))
    term_normalized: Mapped[str] = mapped_column(String(240))
    pronunciation_text: Mapped[str] = mapped_column(String(400))
    pronunciation_ipa: Mapped[str | None] = mapped_column(String(400), nullable=True)
    usage_context: Mapped[str] = mapped_column(Text, default="")
    source_reference: Mapped[str] = mapped_column(String(1200), default="")
    review_status: Mapped[str] = mapped_column(String(40), default="pending_native_review")
    approved_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterPronunciationReview(Base):
    __tablename__ = "presenter_pronunciation_reviews"
    __table_args__ = (Index("ix_presenter_pronunciation_reviews_term", "pronunciation_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    pronunciation_id: Mapped[str] = mapped_column(ForeignKey("presenter_pronunciations.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    native_speaker_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    source_spelling_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    audio_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterProductionJob(Base):
    __tablename__ = "presenter_production_jobs"
    __table_args__ = (
        Index("ix_presenter_production_jobs_status_created", "status", "created_at"),
        UniqueConstraint("rundown_segment_id", "revision", name="uq_presenter_segment_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    rundown_segment_id: Mapped[str] = mapped_column(ForeignKey("rundown_segments.id", ondelete="CASCADE"))
    presenter_id: Mapped[str] = mapped_column(ForeignKey("presenter_profiles.id", ondelete="RESTRICT"))
    engine_id: Mapped[str | None] = mapped_column(ForeignKey("presenter_engines.id", ondelete="SET NULL"), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    language: Mapped[str] = mapped_column(String(12), default="en")
    narration_snapshot: Mapped[str] = mapped_column(Text)
    voice_preset_snapshot: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(48), default="awaiting_engine_clearance")
    audio_asset_uri: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    video_asset_uri: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    generation_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterMediaReview(Base):
    __tablename__ = "presenter_media_reviews"
    __table_args__ = (Index("ix_presenter_media_reviews_job", "job_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("presenter_production_jobs.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    pronunciation_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    lip_sync_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    presenter_identity_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    graphics_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    synthetic_disclosure_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    media_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterPlayoutChannel(Base):
    __tablename__ = "presenter_playout_channels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    display_name: Mapped[str] = mapped_column(String(180))
    playback_url: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="not_connected")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterPlayoutItem(Base):
    __tablename__ = "presenter_playout_items"
    __table_args__ = (
        UniqueConstraint("channel_id", "position", name="uq_presenter_playout_channel_position"),
        Index("ix_presenter_playout_queue", "channel_id", "status", "scheduled_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(ForeignKey("presenter_playout_channels.id", ondelete="CASCADE"))
    production_job_id: Mapped[str] = mapped_column(ForeignKey("presenter_production_jobs.id", ondelete="RESTRICT"))
    position: Mapped[int] = mapped_column(Integer)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterEngineReview(Base):
    __tablename__ = "presenter_engine_reviews"
    __table_args__ = (Index("ix_presenter_engine_reviews_engine", "engine_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    engine_id: Mapped[str] = mapped_column(ForeignKey("presenter_engines.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    code_license_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    weights_license_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    training_data_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    voice_identity_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    quality_audition_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterVoiceReview(Base):
    __tablename__ = "presenter_voice_reviews"
    __table_args__ = (Index("ix_presenter_voice_reviews_profile", "presenter_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    presenter_id: Mapped[str] = mapped_column(ForeignKey("presenter_profiles.id", ondelete="CASCADE"))
    engine_id: Mapped[str] = mapped_column(ForeignKey("presenter_engines.id", ondelete="RESTRICT"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    native_editor_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    audio_quality_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    pronunciation_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    voice_identity_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterAvatarReview(Base):
    __tablename__ = "presenter_avatar_reviews"
    __table_args__ = (Index("ix_presenter_avatar_reviews_profile", "presenter_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    presenter_id: Mapped[str] = mapped_column(ForeignKey("presenter_profiles.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    original_synthetic_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    usage_rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    no_real_person_clone_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    visual_quality_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PresenterVoiceAudition(Base):
    __tablename__ = "presenter_voice_auditions"
    __table_args__ = (Index("ix_presenter_voice_auditions_profile", "presenter_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    presenter_id: Mapped[str] = mapped_column(ForeignKey("presenter_profiles.id", ondelete="CASCADE"))
    engine_id: Mapped[str] = mapped_column(ForeignKey("presenter_engines.id", ondelete="RESTRICT"))
    requested_by: Mapped[str] = mapped_column(String(180))
    language: Mapped[str] = mapped_column(String(12), default="en")
    voice_preset: Mapped[str] = mapped_column(String(80))
    script_text: Mapped[str] = mapped_column(Text)
    audio_asset_uri: Mapped[str] = mapped_column(String(1200))
    content_sha256: Mapped[str] = mapped_column(String(64))
    generation_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
