from datetime import datetime, timezone
from sqlalchemy import String, Text, Integer, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

def utcnow(): return datetime.now(timezone.utc)

class Programme(Base):
    __tablename__ = "programmes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    start_time: Mapped[str] = mapped_column(String(5))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    format_key: Mapped[str] = mapped_column(String(60), default="daily")
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Desk(Base):
    __tablename__ = "research_desks"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    coverage: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    url: Mapped[str] = mapped_column(String(1000), unique=True)
    source_class: Mapped[str] = mapped_column(String(50))
    source_type: Mapped[str] = mapped_column(String(40))
    feed_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    robots_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (UniqueConstraint("canonical_url", name="uq_articles_canonical_url"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), nullable=True)
    canonical_url: Mapped[str] = mapped_column(String(1500))
    title: Mapped[str] = mapped_column(String(700))
    author: Mapped[str | None] = mapped_column(String(300), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="retrieved")
    source: Mapped["Source | None"] = relationship()

class Story(Base):
    __tablename__ = "stories"
    id: Mapped[int] = mapped_column(primary_key=True)
    headline: Mapped[str] = mapped_column(String(700))
    topic: Mapped[str] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(50), default="unverified")
    editorial_status: Mapped[str] = mapped_column(String(50), default="needs_review")
    assigned_programme: Mapped[str | None] = mapped_column(String(160), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"))
    claim_text: Mapped[str] = mapped_column(Text)
    evidence_article_id: Mapped[int | None] = mapped_column(ForeignKey("articles.id"), nullable=True)
    evidence_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    assessment: Mapped[str] = mapped_column(String(50), default="unverified")

class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (UniqueConstraint("programme_name", "broadcast_at", "stage", name="uq_research_task_window"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    programme_name: Mapped[str] = mapped_column(String(160))
    broadcast_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    stage: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(40), default="scheduled")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Rundown(Base):
    __tablename__ = "rundowns"
    id: Mapped[int] = mapped_column(primary_key=True)
    programme_name: Mapped[str] = mapped_column(String(160))
    broadcast_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    target_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40), default="draft")
    segments: Mapped[list] = mapped_column(JSON, default=list)

class MediaAsset(Base):
    __tablename__ = "media_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    story_id: Mapped[int | None] = mapped_column(ForeignKey("stories.id"), nullable=True)
    url: Mapped[str] = mapped_column(String(1500))
    creator: Mapped[str | None] = mapped_column(String(300), nullable=True)
    asset_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rights_status: Mapped[str] = mapped_column(String(40), default="unknown")
    attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    illustrative_only: Mapped[bool] = mapped_column(Boolean, default=False)
    @property
    def cleared_for_broadcast(self): return self.rights_status == "cleared"
