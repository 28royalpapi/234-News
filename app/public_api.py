from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config import APP_ENV, NEWSROOM_API_KEY
from app.db import Base, get_db
from app.models import Article, Evidence, Programme, ProgrammeSlot, Source, Story
from app.services.verification import independent_article_groups

router = APIRouter(tags=["public newsroom"])

LIVE_RECHECK_MINUTES = 5
MAX_ARTICLE_AGE_MINUTES = 60
MAX_RETRIEVAL_AGE_MINUTES = 15
VERIFIED_STATES = {"corroborated", "confirmed_by_primary_evidence"}
ACCEPTED_EVIDENCE_ROLES = {"supporting", "primary"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def require_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Operator access key is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


class StoryLiveStatus(Base):
    __tablename__ = "story_live_status"
    __table_args__ = (CheckConstraint("state IN ('ongoing', 'ended', 'retracted')"),)

    story_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True
    )
    state: Mapped[str] = mapped_column(String(20), default="ended")
    editor_name: Mapped[str] = mapped_column(String(180))
    evidence_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    live_video_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StoryLiveStatusAudit(Base):
    __tablename__ = "story_live_status_audit"
    __table_args__ = (CheckConstraint("new_state IN ('ongoing', 'ended', 'retracted')"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    story_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("stories.id", ondelete="CASCADE"), index=True
    )
    previous_state: Mapped[str | None] = mapped_column(String(20), nullable=True)
    new_state: Mapped[str] = mapped_column(String(20))
    editor_name: Mapped[str] = mapped_column(String(180))
    evidence_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    live_video_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LiveStatusPayload(BaseModel):
    state: Literal["ongoing", "ended", "retracted"]
    editor_name: str = Field(min_length=2, max_length=180)
    event_started_at: datetime | None = None
    evidence_url: str | None = Field(default=None, max_length=1500)
    live_video_url: str | None = Field(default=None, max_length=1500)
    note: str = Field(default="", max_length=2000)


def _source_host(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def _fresh_evidence(
    db: Session, story: Story, now: datetime
) -> tuple[list[dict], bool, set[str]]:
    """Return only recent, full-text, accepted reporting evidence.

    Candidate links, background/context records, contradictions and feed-only
    summaries are deliberately excluded from the live publication gate.
    """
    rows = (
        db.query(Evidence, Article, Source)
        .join(Article, Article.id == Evidence.article_id)
        .join(Source, Source.id == Article.source_id)
        .filter(
            Evidence.story_id == story.id,
            Evidence.evidence_role.in_(tuple(ACCEPTED_EVIDENCE_ROLES)),
        )
        .all()
    )
    evidence_items: list[dict] = []
    accepted_evidence = []
    articles_by_id: dict[str, Article] = {}
    has_primary = False

    for evidence, article, source in rows:
        published = as_utc(article.published_at)
        retrieved = as_utc(article.retrieved_at)
        body = (article.text or "").strip()
        if (
            article.feed_summary
            or len(body) < 300
            or published is None
            or retrieved is None
            or published < now - timedelta(minutes=MAX_ARTICLE_AGE_MINUTES)
            or published > now + timedelta(minutes=5)
            or retrieved < now - timedelta(minutes=MAX_RETRIEVAL_AGE_MINUTES)
            or retrieved > now + timedelta(minutes=5)
        ):
            continue

        article_url = article.original_url or article.canonical_url
        host = _source_host(article_url) or _source_host(source.url)
        accepted_evidence.append(evidence)
        articles_by_id[str(article.id)] = article

        primary_source = (
            source.authority_level in {"primary", "regulator"}
            or source.source_type in {"primary_institution", "regulator"}
        )
        if evidence.evidence_role == "primary" and primary_source:
            has_primary = True

        evidence_items.append({
            "title": article.title,
            "publisher": article.publisher or source.name,
            "url": article_url,
            "published_at": published.isoformat(),
            "retrieved_at": retrieved.isoformat(),
            "role": evidence.evidence_role,
            "host": host,
        })

    groups = independent_article_groups(accepted_evidence, articles_by_id)
    return evidence_items, has_primary, groups


def _live_gate(
    db: Session,
    story: Story,
    now: datetime,
    evidence_url: str | None = None,
    event_started_at: datetime | None = None,
) -> tuple[bool, list[dict], str]:
    if story.editorial_status != "approved":
        return False, [], "A human editor has not approved this story."
    if story.verification_status not in VERIFIED_STATES:
        return False, [], "The story has not passed source verification."
    active_event_start = as_utc(event_started_at) if event_started_at is not None else as_utc(story.event_at)
    if active_event_start is None:
        return False, [], "The event start time has not been recorded."
    if active_event_start > now + timedelta(minutes=5):
        return False, [], "The event start time is in the future."

    evidence, has_primary, groups = _fresh_evidence(db, story, now)
    if not evidence:
        return False, [], "No sufficiently recent, full-text evidence is available."
    if not has_primary and len(groups) < 2:
        return False, evidence, "At least two independent reporting groups or a primary source are required."

    if evidence_url and not any(row["url"] == evidence_url for row in evidence):
        return False, evidence, "The live-check URL must match a currently eligible source article."
    return True, evidence, ""


def _status_active(status: StoryLiveStatus, now: datetime) -> bool:
    checked = as_utc(status.checked_at)
    expires = as_utc(status.expires_at)
    return bool(
        status.state == "ongoing"
        and checked is not None
        and expires is not None
        and checked >= now - timedelta(minutes=LIVE_RECHECK_MINUTES)
        and expires > now
    )


def _public_article_payload(article: Article, source: Source) -> dict:
    body = (article.text or "").strip()
    summary = " ".join(body.split())[:280]
    return {
        "id": article.id,
        "title": article.title,
        "publisher": article.publisher or source.name,
        "source_name": source.name,
        "source_category": source.category,
        "source_url": article.original_url or article.canonical_url,
        "published_at": as_utc(article.published_at).isoformat() if article.published_at else None,
        "retrieved_at": as_utc(article.retrieved_at).isoformat(),
        "summary": summary,
        "feed_summary_only": bool(article.feed_summary),
        "status": "source_reported_unverified",
    }


def _public_articles_query(
    db: Session,
    category: str | None,
    query: str | None,
    hours: int,
):
    now = utc_now()
    statement = (
        db.query(Article, Source)
        .join(Source, Source.id == Article.source_id)
        .filter(
            Article.published_at.isnot(None),
            Article.published_at >= now - timedelta(hours=hours),
            Article.published_at <= now + timedelta(minutes=5),
            Article.retrieved_at >= now - timedelta(hours=24),
            Article.retrieved_at <= now + timedelta(minutes=5),
        )
    )
    if category:
        statement = statement.filter(Source.category == category.strip().lower())
    if query:
        term = f"%{query.strip()}%"
        statement = statement.filter(
            Article.title.ilike(term)
            | Article.text.ilike(term)
            | Article.publisher.ilike(term)
            | Source.name.ilike(term)
        )
    return statement.order_by(Article.published_at.desc(), Article.retrieved_at.desc())


@router.get("/api/public/articles")
def public_articles(
    category: str | None = Query(default=None, min_length=2, max_length=80),
    q: str | None = Query(default=None, min_length=2, max_length=120),
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=24, ge=1, le=60),
    offset: int = Query(default=0, ge=0, le=2000),
    db: Session = Depends(get_db),
):
    rows = _public_articles_query(db, category, q, hours).offset(offset).limit(limit).all()
    return {
        "as_of": utc_now().isoformat(),
        "window_hours": hours,
        "count": len(rows),
        "articles": [_public_article_payload(article, source) for article, source in rows],
    }


@router.get("/api/public/news-categories")
def public_news_categories(db: Session = Depends(get_db)):
    now = utc_now()
    rows = (
        db.query(Source.category)
        .join(Article, Article.source_id == Source.id)
        .filter(
            Article.published_at.isnot(None),
            Article.published_at >= now - timedelta(hours=24),
            Article.published_at <= now + timedelta(minutes=5),
            Article.retrieved_at >= now - timedelta(hours=24),
            Article.retrieved_at <= now + timedelta(minutes=5),
        )
        .distinct()
        .order_by(Source.category)
        .all()
    )
    return {"categories": [row[0] for row in rows if row[0]]}


@router.get("/api/public/articles/{article_id}")
def public_article_detail(article_id: str, db: Session = Depends(get_db)):
    now = utc_now()
    row = (
        db.query(Article, Source)
        .join(Source, Source.id == Article.source_id)
        .filter(
            Article.id == article_id,
            Article.published_at.isnot(None),
            Article.published_at >= now - timedelta(hours=24),
            Article.published_at <= now + timedelta(minutes=5),
            Article.retrieved_at >= now - timedelta(hours=24),
            Article.retrieved_at <= now + timedelta(minutes=5),
        )
        .first()
    )
    if row is None:
        raise HTTPException(404, "This report is outside the current public news window.")
    article, source = row
    return _public_article_payload(article, source)


@router.get("/api/public/config")
def public_config():
    raw_url = os.getenv("PUBLIC_LIVE_STREAM_URL", "").strip()
    stream_url = raw_url if raw_url.startswith("https://") else ""
    return {
        "brand": "234 News",
        "timezone": "Africa/Lagos",
        "stream_configured": bool(stream_url),
        "stream_url": stream_url or None,
        "live_recheck_minutes": LIVE_RECHECK_MINUTES,
    }


@router.get("/api/public/live")
def public_live_events(db: Session = Depends(get_db)):
    now = utc_now()
    statuses = (
        db.query(StoryLiveStatus)
        .filter(StoryLiveStatus.state == "ongoing")
        .order_by(StoryLiveStatus.checked_at.desc())
        .limit(50)
        .all()
    )
    output = []
    for status in statuses:
        if not _status_active(status, now):
            continue
        story = db.query(Story).filter(Story.id == status.story_id).first()
        if story is None:
            continue
        allowed, evidence, _reason = _live_gate(db, story, now, status.evidence_url)
        if not allowed:
            continue
        output.append({
            "id": story.id,
            "headline": story.headline,
            "summary": story.summary,
            "category": story.category,
            "location": story.location,
            "event_started_at": as_utc(story.event_at).isoformat(),
            "last_checked_at": as_utc(status.checked_at).isoformat(),
            "expires_at": as_utc(status.expires_at).isoformat(),
            "live_video_url": status.live_video_url,
            "evidence": evidence[:4],
        })
    return {"as_of": now.isoformat(), "recheck_minutes": LIVE_RECHECK_MINUTES, "stories": output}


@router.get("/api/public/schedule")
def public_schedule(db: Session = Depends(get_db)):
    rows = (
        db.query(Programme, ProgrammeSlot)
        .join(ProgrammeSlot, ProgrammeSlot.programme_id == Programme.id)
        .filter(Programme.active.is_(True), ProgrammeSlot.active.is_(True))
        .order_by(ProgrammeSlot.weekday, ProgrammeSlot.start_time)
        .all()
    )
    return [{
        "programme": programme.name,
        "description": programme.description,
        "weekday": slot.weekday,
        "start_time": slot.start_time.strftime("%H:%M"),
        "duration_minutes": slot.duration_minutes,
        "presenter": slot.presenter,
    } for programme, slot in rows]


@router.get("/api/operator/live-candidates", dependencies=[Depends(require_operator)])
def operator_live_candidates(db: Session = Depends(get_db)):
    now = utc_now()
    rows = db.query(Story).order_by(Story.updated_at.desc()).limit(100).all()
    output = []
    for story in rows:
        evidence, has_primary, groups = _fresh_evidence(db, story, now)
        status = db.query(StoryLiveStatus).filter(
            StoryLiveStatus.story_id == story.id
        ).first()
        verified = story.verification_status in VERIFIED_STATES
        approved = story.editorial_status == "approved"
        evidence_ready = bool(evidence) and (has_primary or len(groups) >= 2)
        output.append({
            "id": story.id,
            "headline": story.headline,
            "summary": story.summary,
            "category": story.category,
            "location": story.location,
            "event_at": as_utc(story.event_at).isoformat() if story.event_at else None,
            "verification_status": story.verification_status,
            "editorial_status": story.editorial_status,
            "evidence_ready": evidence_ready,
            "can_publish_live": verified and approved and evidence_ready,
            "live_state": status.state if status else "not_live",
            "live_expires_at": as_utc(status.expires_at).isoformat() if status else None,
            "evidence": evidence[:4],
        })
    return {"as_of": now.isoformat(), "stories": output}


@router.get("/api/operator/live-status", dependencies=[Depends(require_operator)])
def operator_live_status(db: Session = Depends(get_db)):
    now = utc_now()
    rows = db.query(StoryLiveStatus).order_by(StoryLiveStatus.checked_at.desc()).limit(100).all()
    output = []
    for status in rows:
        story = db.query(Story).filter(Story.id == status.story_id).first()
        if story is None:
            continue
        output.append({
            "story_id": story.id,
            "headline": story.headline,
            "state": status.state,
            "editor_name": status.editor_name,
            "checked_at": as_utc(status.checked_at).isoformat(),
            "expires_at": as_utc(status.expires_at).isoformat(),
            "active": _status_active(status, now),
        })
    return {"as_of": now.isoformat(), "statuses": output}


@router.post("/api/operator/stories/{story_id}/live-status", dependencies=[Depends(require_operator)])
def update_live_status(
    story_id: str,
    payload: LiveStatusPayload,
    db: Session = Depends(get_db),
):
    now = utc_now()
    story = db.query(Story).filter(Story.id == story_id).first()
    if story is None:
        raise HTTPException(404, "Story not found")

    status = db.query(StoryLiveStatus).filter(
        StoryLiveStatus.story_id == story_id
    ).first()
    previous_state = status.state if status else None
    evidence_url = payload.evidence_url.strip() if payload.evidence_url else None
    live_video_url = payload.live_video_url.strip() if payload.live_video_url else None
    if live_video_url:
        parsed_video_url = urlsplit(live_video_url)
        if parsed_video_url.scheme != "https" or not parsed_video_url.hostname or parsed_video_url.username or parsed_video_url.password:
            raise HTTPException(422, "Live video links must be valid HTTPS URLs.")

    if payload.state == "ongoing":
        if payload.event_started_at is None or payload.event_started_at.tzinfo is None:
            raise HTTPException(422, "A timezone-aware event start time is required.")
        event_started_at = payload.event_started_at.astimezone(timezone.utc)
        if event_started_at > now + timedelta(minutes=5):
            raise HTTPException(422, "The event start time cannot be in the future.")
        if not evidence_url:
            raise HTTPException(422, "Provide the current source article used for the live check.")
        valid, _evidence, reason = _live_gate(
            db, story, now, evidence_url=evidence_url, event_started_at=event_started_at
        )
        if not valid:
            raise HTTPException(409, reason)
        story.event_at = event_started_at
        expires_at = now + timedelta(minutes=LIVE_RECHECK_MINUTES)
    else:
        expires_at = now

    if status is None:
        status = StoryLiveStatus(
            story_id=story_id,
            state=payload.state,
            editor_name=payload.editor_name.strip(),
            evidence_url=evidence_url,
            live_video_url=live_video_url,
            note=payload.note.strip(),
            checked_at=now,
            expires_at=expires_at,
        )
        db.add(status)
    else:
        status.state = payload.state
        status.editor_name = payload.editor_name.strip()
        status.evidence_url = evidence_url
        status.live_video_url = live_video_url
        status.note = payload.note.strip()
        status.checked_at = now
        status.expires_at = expires_at

    story.updated_at = now
    db.add(StoryLiveStatusAudit(
        story_id=story_id,
        previous_state=previous_state,
        new_state=payload.state,
        editor_name=payload.editor_name.strip(),
        evidence_url=evidence_url,
        live_video_url=live_video_url,
        note=payload.note.strip(),
        checked_at=now,
        expires_at=expires_at,
    ))
    db.commit()
    return {
        "updated": True,
        "story_id": story_id,
        "state": payload.state,
        "checked_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "recheck_minutes": LIVE_RECHECK_MINUTES,
    }
