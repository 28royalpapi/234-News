from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, SmallInteger,
    String, Text, Time, UniqueConstraint, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Programme(Base):
    __tablename__ = "programmes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    default_duration_minutes: Mapped[int] = mapped_column(Integer)
    theme_aware: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    slots: Mapped[list["ProgrammeSlot"]] = relationship(
        back_populates="programme", cascade="all, delete-orphan"
    )


class ProgrammeSlot(Base):
    __tablename__ = "programme_slots"
    __table_args__ = (UniqueConstraint("programme_id", "weekday", "start_time"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    programme_id: Mapped[str] = mapped_column(ForeignKey("programmes.id", ondelete="CASCADE"))
    weekday: Mapped[int] = mapped_column(SmallInteger, index=True)
    start_time: Mapped[Time] = mapped_column(Time)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    presenter: Mapped[str | None] = mapped_column(String(120), nullable=True)
    format_notes: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    programme: Mapped[Programme] = relationship(back_populates="slots")


class EditorialTheme(Base):
    __tablename__ = "editorial_themes"

    weekday: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    topics: Mapped[list] = mapped_column(JSON, default=list)


class ResearchDesk(Base):
    __tablename__ = "research_desks"

    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    remit: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    scope: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(180))
    url: Mapped[str] = mapped_column(String(1000), unique=True)
    source_type: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(80))
    authority_level: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    feed_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    crawl_interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(30), default="not_checked")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)



class SourceObservation(Base):
    __tablename__ = "source_observations"
    __table_args__ = (Index("ix_source_observations_published_at", "published_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    metric_name: Mapped[str] = mapped_column(String(240))
    value_text: Mapped[str] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reference_period: Mapped[str | None] = mapped_column(String(180), nullable=True)
    source_url: Mapped[str] = mapped_column(String(1500))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publication_timestamp_precision: Mapped[str] = mapped_column(String(16), default="timestamp")
    ingestion_method: Mapped[str] = mapped_column(String(32), default="unknown")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    freshness_window_minutes: Mapped[int] = mapped_column(Integer, default=1440)
    reported_delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    freshness_classification: Mapped[str] = mapped_column(
        String(40), default="timestamp_unknown"
    )


class SourceObservationFeedState(Base):
    __tablename__ = "source_observation_feed_state"
    __table_args__ = (
        UniqueConstraint("source_id", "feed_key"),
        Index("ix_source_observation_feed_state_attempted", "last_attempted_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    feed_key: Mapped[str] = mapped_column(String(120))
    source_url: Mapped[str] = mapped_column(String(1500))
    last_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_source_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_records_received: Mapped[int] = mapped_column(Integer, default=0)
    last_observations_inserted: Mapped[int] = mapped_column(Integer, default=0)
    poll_interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SourceObservationReview(Base):
    __tablename__ = "source_observation_reviews"
    __table_args__ = (
        Index("ix_source_observation_reviews_observation", "observation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("source_observations.id", ondelete="CASCADE")
    )
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(20))
    source_page_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    metric_label_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    unit_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    reference_period_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    corroborating_source_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    corroborating_observation_id: Mapped[str | None] = mapped_column(
        ForeignKey("source_observations.id", ondelete="SET NULL"), nullable=True
    )
    review_note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        Index("ix_articles_content_hash", "content_hash"),
        Index("ix_articles_published_at", "published_at"),
        Index("ix_articles_title_signature", "title_signature"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(String(1500), unique=True)
    original_url: Mapped[str] = mapped_column(String(1500))
    author: Mapped[str | None] = mapped_column(String(300), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(300), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    text: Mapped[str] = mapped_column(Text, default="")
    feed_summary: Mapped[bool] = mapped_column(Boolean, default=False)
    extraction_method: Mapped[str] = mapped_column(String(40), default="http_trafilatura")
    content_hash: Mapped[str] = mapped_column(String(64))
    title_signature: Mapped[str] = mapped_column(String(64))
    syndication_group: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_publisher_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    structured_observations_processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    story_link_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Story(Base):
    __tablename__ = "stories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    headline: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(180), nullable=True)
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="unverified")
    editorial_status: Mapped[str] = mapped_column(String(40), default="needs_review")
    programme_id: Mapped[str | None] = mapped_column(ForeignKey("programmes.id"), nullable=True)
    recommended_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requires_editorial_review: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"))
    article_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id"), nullable=True)
    claim_text: Mapped[str] = mapped_column(Text)
    evidence_excerpt: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(1500))
    evidence_role: Mapped[str] = mapped_column(String(40), default="supporting")
    independent_source_key: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoryLinkCandidate(Base):
    __tablename__ = "story_link_candidates"
    __table_args__ = (
        UniqueConstraint("candidate_story_id", "candidate_article_id"),
        Index("ix_story_link_candidates_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    candidate_story_id: Mapped[str] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"))
    candidate_article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"))
    match_score: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    match_reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="pending_review")
    reviewed_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoryCorrection(Base):
    __tablename__ = "story_corrections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"))
    previous_headline: Mapped[str] = mapped_column(Text)
    revised_headline: Mapped[str] = mapped_column(Text)
    previous_summary: Mapped[str] = mapped_column(Text)
    revised_summary: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    corrected_by: Mapped[str] = mapped_column(String(180), default="editorial")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EditorialDecision(Base):
    __tablename__ = "editorial_decisions"
    __table_args__ = (
        Index("ix_editorial_decisions_story", "story_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    story_id: Mapped[str] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"))
    decision: Mapped[str] = mapped_column(String(20))
    editor_name: Mapped[str] = mapped_column(String(180))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProgrammeArchive(Base):
    __tablename__ = "programme_archives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(
        ForeignKey("programme_occurrences.id", ondelete="CASCADE"), unique=True
    )
    archived_by: Mapped[str] = mapped_column(String(180))
    notes: Mapped[str] = mapped_column(Text, default="")
    archive_snapshot: Mapped[dict] = mapped_column(JSON)
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProgrammeOccurrence(Base):
    __tablename__ = "programme_occurrences"
    __table_args__ = (UniqueConstraint("slot_id", "start_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slot_id: Mapped[str] = mapped_column(ForeignKey("programme_slots.id", ondelete="CASCADE"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone_name: Mapped[str] = mapped_column(String(80), default="Africa/Lagos")
    status: Mapped[str] = mapped_column(String(40), default="scheduled")
    breaking_news_override: Mapped[bool] = mapped_column(Boolean, default=False)
    breaking_news_headline: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    breaking_news_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    breaking_news_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    breaking_news_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (
        UniqueConstraint("occurrence_id", "stage"),
        Index("ix_research_tasks_due", "status", "scheduled_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(40))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ResearchAssignment(Base):
    __tablename__ = "research_assignments"
    __table_args__ = (UniqueConstraint("occurrence_id", "desk_slug"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"))
    desk_slug: Mapped[str] = mapped_column(ForeignKey("research_desks.slug", ondelete="RESTRICT"))
    priority: Mapped[str] = mapped_column(String(20), default="normal")
    instructions: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="assigned")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ResearchFinding(Base):
    __tablename__ = "research_findings"
    __table_args__ = (
        UniqueConstraint("assignment_id", "article_id"),
        Index("ix_research_findings_article", "article_id"),
        Index("ix_research_findings_desk", "desk_slug", "relevance_score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("research_assignments.id", ondelete="CASCADE")
    )
    article_id: Mapped[str] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE")
    )
    desk_slug: Mapped[str] = mapped_column(
        ForeignKey("research_desks.slug", ondelete="RESTRICT")
    )
    relevance_score: Mapped[int] = mapped_column(Integer, default=0)
    matched_terms: Mapped[list] = mapped_column(JSON, default=list)
    disposition: Mapped[str] = mapped_column(String(40), default="candidate")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResearchBrief(Base):
    __tablename__ = "research_briefs"
    __table_args__ = (
        UniqueConstraint("occurrence_id", "desk_slug"),
        Index("ix_research_briefs_occurrence", "occurrence_id"),
        Index("ix_research_briefs_status", "status", "generated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(
        ForeignKey("programme_occurrences.id", ondelete="CASCADE")
    )
    desk_slug: Mapped[str] = mapped_column(
        ForeignKey("research_desks.slug", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String(40), default="pending")
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    key_points: Mapped[list] = mapped_column(JSON, default=list)
    open_questions: Mapped[list] = mapped_column(JSON, default=list)
    conflicts: Mapped[list] = mapped_column(JSON, default=list)
    source_article_ids: Mapped[list] = mapped_column(JSON, default=list)
    editorial_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    rewrite_source_ids: Mapped[list] = mapped_column(JSON, default=list)
    rewrite_status: Mapped[str] = mapped_column(String(40), default="not_generated")
    requires_editorial_review: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VisualAsset(Base):
    __tablename__ = "visual_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    story_id: Mapped[str | None] = mapped_column(ForeignKey("stories.id"), nullable=True)
    media_type: Mapped[str] = mapped_column(String(30))
    source_url: Mapped[str] = mapped_column(String(1500))
    source_page_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    license_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    creator: Mapped[str | None] = mapped_column(String(300), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    location: Mapped[str | None] = mapped_column(String(180), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    relevance: Mapped[str] = mapped_column(Text, default="")
    licence_status: Mapped[str] = mapped_column(String(40), default="unknown")
    attribution_requirements: Mapped[str] = mapped_column(Text, default="")
    reuse_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    illustrative_only: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VisualAssetRightsReview(Base):
    __tablename__ = "visual_asset_rights_reviews"
    __table_args__ = (
        Index("ix_visual_asset_rights_reviews_asset", "visual_asset_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    visual_asset_id: Mapped[str] = mapped_column(
        ForeignKey("visual_assets.id", ondelete="CASCADE")
    )
    reviewer: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    licence_status: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_page_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    license_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    attribution_requirements: Mapped[str] = mapped_column(Text, default="")
    illustrative_only: Mapped[bool] = mapped_column(Boolean, default=True)
    source_page_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    licence_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    event_relevance_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    event_date_checked_or_unavailable: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Rundown(Base):
    __tablename__ = "rundowns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="CASCADE"), unique=True)
    target_duration_minutes: Mapped[int] = mapped_column(Integer)
    shortage_minutes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(40), default="draft")
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RundownSegment(Base):
    __tablename__ = "rundown_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    rundown_id: Mapped[str] = mapped_column(ForeignKey("rundowns.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(180))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    narration: Mapped[str] = mapped_column(Text, default="")
    target_narration_words: Mapped[int] = mapped_column(Integer, default=0)
    speaking_rate_wpm: Mapped[int] = mapped_column(Integer, default=135)
    transition_instructions: Mapped[str] = mapped_column(Text, default="")
    facts: Mapped[list] = mapped_column(JSON, default=list)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    visual_cues: Mapped[list] = mapped_column(JSON, default=list)
    editorial_status: Mapped[str] = mapped_column(String(40), default="needs_research")


class RundownEditorialReview(Base):
    __tablename__ = "rundown_editorial_reviews"
    __table_args__ = (Index("ix_rundown_editorial_reviews_rundown", "rundown_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    rundown_id: Mapped[str] = mapped_column(ForeignKey("rundowns.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    timing_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    script_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    source_evidence_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    visual_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    guest_booking_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text)
    blockers: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CrawlEvent(Base):
    __tablename__ = "crawl_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="running")
    entries_found: Mapped[int] = mapped_column(Integer, default=0)
    articles_saved: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
