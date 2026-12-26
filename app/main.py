from __future__ import annotations

import secrets
import re
import httpx
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from redis.asyncio import Redis
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, text
from sqlalchemy.orm import Session

from app.config import (
    APP_ENV, ENABLE_SCHEDULER, ENABLE_AGENT_WORKER, DB_INIT_ON_STARTUP, PUBLIC_DATA_PROVIDER, NEWSROOM_API_KEY, NEWSROOM_TZ, PUBLIC_MEDIA_DIR,
    OLLAMA_BASE_URL, OLLAMA_MODEL, REDIS_URL,
)
from app.data import DESKS, PROGRAMMES, SOURCES, WEEKLY_THEMES
from app.db import Base, SessionLocal, engine, get_db
from app.models import (
    Article, CrawlEvent, EditorialTheme, Evidence, Programme, ProgrammeOccurrence, ProgrammeArchive,
    ProgrammeSlot, ResearchDesk, ResearchTask, Rundown, RundownSegment, Source, Story,
    VisualAsset, VisualAssetRightsReview, ResearchAssignment, ResearchFinding, ResearchBrief, StoryCorrection, EditorialDecision, SourceObservation, SourceObservationFeedState, SourceObservationReview, StoryLinkCandidate, RundownEditorialReview,
)
from app.services.public_data import call_public_rpc, PublicDataError
from app.services.news_priority import score_news_urgency
from app.services.editorial import resolve_theme
from app.services.director import assign_occurrence_desks
from app.services.evidence import article_evidence_matches
from app.services.freshness import classify_freshness, classify_source_freshness
from app.services.observation_review import latest_observation_review_summary
from app.services.media_research import search_commons
from app.services.ingestion import crawl_source, run_ingestion
from app.services.ollama import generate_occurrence_briefs, generate_rundown_narration
from app.services.verification import (
    approval_allowed, shares_reporting_group, canonical_publisher_host,
    independent_article_groups, has_primary_source_evidence, derive_story_verification_status,
    has_contradictory_evidence, require_editorial_independence_confirmation,
)
from app.services.rundown import generate_draft_rundown
from app.services.rundown_review import assess_rundown_readiness
from app.services.visual_rights import validate_visual_clearance
from app.guest_relations import router as guest_relations_router
from app import presenter_models as _presenter_models  # register presenter tables before create_all
from app import commercial_models as _commercial_models  # register commercial tables before create_all
from app import orchestration_models as _orchestration_models  # register agent and broadcast tables before create_all
from app.commercial_api import router as commercial_router
from app.commercial_seed import seed_commercial_packages
from app.orchestration_seed import seed_agent_registry
from app.orchestration_api import router as orchestration_router
from app.broadcast_api import router as broadcast_router
from app.public_site_api import router as public_site_router
from app.interview_host_api import router as interview_host_router
from app.interview_host_seed import seed_interview_engine_candidates
from app.presenter_api import router as presenter_router
from app.presenter_seed import seed_presenter_foundation, ensure_default_playout_channel
from app.services.scheduler import (
    SCHEDULER_HEARTBEAT_KEY, start_scheduler, stop_scheduler, sync_upcoming_occurrences, scheduler,
)

STATIC_DIR = Path(__file__).parent / "static"


def require_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Operator access key is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


def seed_database(db: Session) -> None:
    for slug, name, minutes, start_time, theme_aware, description in PROGRAMMES:
        programme = db.query(Programme).filter(Programme.slug == slug).first()
        if programme is None:
            programme = Programme(
                slug=slug, name=name, description=description,
                default_duration_minutes=minutes, theme_aware=theme_aware, active=True,
            )
            db.add(programme)
            db.flush()
        hh, mm = (int(part) for part in start_time.split(":"))
        for weekday in range(7):
            notes = ""
            if slug == "markets-money" and weekday >= 5:
                notes = "Weekend format: weekly market wrap, explainers and economic context; do not imply live trading."
            slot = db.query(ProgrammeSlot).filter(
                ProgrammeSlot.programme_id == programme.id,
                ProgrammeSlot.weekday == weekday,
                ProgrammeSlot.start_time == time(hh, mm),
            ).first()
            if slot is None:
                db.add(ProgrammeSlot(
                    programme_id=programme.id, weekday=weekday, start_time=time(hh, mm),
                    duration_minutes=minutes, format_notes=notes, active=True,
                ))

    for weekday, slug, name, description, topics in WEEKLY_THEMES:
        if not db.query(EditorialTheme).filter(EditorialTheme.weekday == weekday).first():
            db.add(EditorialTheme(
                weekday=weekday, slug=slug, name=name, description=description, topics=topics
            ))

    for slug, name, remit, keywords, scope in DESKS:
        if not db.query(ResearchDesk).filter(ResearchDesk.slug == slug).first():
            db.add(ResearchDesk(
                slug=slug, name=name, remit=remit, keywords=keywords, scope=scope, active=True
            ))

    for name, url, source_type, category, authority, description in SOURCES:
        if not db.query(Source).filter(Source.url == url).first():
            db.add(Source(
                name=name, url=url, source_type=source_type, category=category,
                authority_level=authority, description=description, active=True,
                crawl_interval_minutes=30 if authority == "primary" else 60,
                last_status="not_checked",
            ))
    commons_url = "https://commons.wikimedia.org/"
    if not db.query(Source).filter(Source.url == commons_url).first():
        db.add(Source(
            name="Wikimedia Commons",
            url=commons_url,
            source_type="visual_media_source",
            category="visual",
            authority_level="secondary",
            description="Open media catalogue. Individual file licences and attribution must be reviewed.",
            active=False,
            crawl_interval_minutes=1440,
            last_status="api_search_only",
        ))
    db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Vercel is a stateless serverless runtime. In that environment, public data
    # is read through narrowly scoped Supabase RPCs; do not create a second,
    # ephemeral SQLite copy of the newsroom schema on every cold start.
    if DB_INIT_ON_STARTUP:
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_database(db)
            seed_presenter_foundation(db)
            ensure_default_playout_channel(db)
            seed_commercial_packages(db)
            seed_agent_registry(db)
            seed_interview_engine_candidates(db)
            sync_upcoming_occurrences(db)
    if ENABLE_SCHEDULER:
        start_scheduler()
    yield
    if ENABLE_SCHEDULER:
        stop_scheduler()


app = FastAPI(
    title="234 Newsroom API",
    version="0.1.0",
    description="Evidence-backed newsroom scheduling, research and media provenance.",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/media", StaticFiles(directory=PUBLIC_MEDIA_DIR, check_dir=False), name="media")
app.include_router(guest_relations_router)
app.include_router(presenter_router)
app.include_router(commercial_router)
app.include_router(orchestration_router)
app.include_router(broadcast_router)
app.include_router(public_site_router)
app.include_router(interview_host_router)


@app.get("/")
def public_home_page():
    return FileResponse(STATIC_DIR / "public-home.html")
@app.get("/news")
def public_news_page():
    return FileResponse(STATIC_DIR / "public-news.html")


@app.get("/category/{category}")
def public_category_page(category: str):
    return FileResponse(STATIC_DIR / "public-news.html")


@app.get("/article/{story_id}")
def public_article_page(story_id: str):
    return FileResponse(STATIC_DIR / "public-article.html")


@app.get("/operator")
def dashboard():
    return FileResponse(STATIC_DIR / "index.html")
@app.get("/operator/presenters")
def presenter_workspace():
    return FileResponse(STATIC_DIR / "presenters.html")


@app.get("/operator/commercial")
def commercial_workspace():
    return FileResponse(STATIC_DIR / "commercial.html")


@app.get("/operator/orchestration")
def orchestration_workspace():
    return FileResponse(STATIC_DIR / "orchestration.html")


@app.get("/operator/broadcast")
def broadcast_workspace():
    return FileResponse(STATIC_DIR / "broadcast.html")


@app.get("/operator/whatsapp")
def whatsapp_channel_workspace():
    return FileResponse(STATIC_DIR / "whatsapp-channel.html")


@app.get("/operator/interview-host")
def interview_host_workspace():
    return FileResponse(STATIC_DIR / "interview-host.html")


@app.get("/watch")
def public_watch_page():
    return FileResponse(STATIC_DIR / "watch.html")


@app.get("/schedule")
def public_schedule_page():
    return FileResponse(STATIC_DIR / "schedule.html")


@app.get("/api/health")
async def health(db: Session = Depends(get_db)):
    if PUBLIC_DATA_PROVIDER != "supabase_rpc":
        db.execute(text("SELECT 1"))
    worker = {
        "enabled": ENABLE_SCHEDULER,
        "scheduler_running": bool(scheduler.running) if ENABLE_SCHEDULER else False,
        "redis": "disabled" if not ENABLE_SCHEDULER else "unknown",
        "state": "disabled" if not ENABLE_SCHEDULER else "starting",
        "heartbeat_at": None,
        "heartbeat_age_seconds": None,
    }
    if ENABLE_SCHEDULER:
        redis = Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            await redis.ping()
            worker["redis"] = "connected"
            heartbeat_at = await redis.get(SCHEDULER_HEARTBEAT_KEY)
            worker["heartbeat_at"] = heartbeat_at
            if heartbeat_at:
                try:
                    heartbeat = datetime.fromisoformat(heartbeat_at)
                    if heartbeat.tzinfo is None:
                        heartbeat = heartbeat.replace(tzinfo=timezone.utc)
                    age = max(0, int((datetime.now(timezone.utc) - heartbeat).total_seconds()))
                    worker["heartbeat_age_seconds"] = age
                    worker["state"] = "healthy" if age <= 90 and scheduler.running else "stale"
                except ValueError:
                    worker["state"] = "invalid_heartbeat"
            elif not scheduler.running:
                worker["state"] = "not_running"
        except Exception:
            worker["redis"] = "unavailable"
            worker["state"] = "unavailable"
        finally:
            await redis.aclose()
    agent_worker = {
        "enabled": ENABLE_AGENT_WORKER,
        "state": "starting" if ENABLE_AGENT_WORKER else "disabled",
        "heartbeat_at": None,
        "heartbeat_age_seconds": None,
    }
    if ENABLE_AGENT_WORKER:
        agent_redis = Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            await agent_redis.ping()
            heartbeat = await agent_redis.get("234-newsroom:agent-worker-heartbeat")
            if heartbeat and "|" in heartbeat:
                _worker_id, heartbeat_value = heartbeat.split("|", 1)
                agent_worker["heartbeat_at"] = heartbeat_value
                heartbeat_time = datetime.fromisoformat(heartbeat_value)
                if heartbeat_time.tzinfo is None:
                    heartbeat_time = heartbeat_time.replace(tzinfo=timezone.utc)
                heartbeat_age = max(0, int((datetime.now(timezone.utc) - heartbeat_time).total_seconds()))
                agent_worker["heartbeat_age_seconds"] = heartbeat_age
                agent_worker["state"] = "healthy" if heartbeat_age <= 60 else "stale"
            else:
                agent_worker["state"] = "not_running"
        except Exception:
            agent_worker["state"] = "unavailable"
        finally:
            await agent_redis.aclose()

    autonomous_worker = {
        "enabled": False,
        "scheduled": False,
        "state": "not_configured",
        "last_run_id": None,
        "last_run_status": None,
        "last_run_at": None,
        "last_run_age_seconds": None,
        "tasks_claimed": 0,
        "tasks_completed": 0,
        "tasks_failed": 0,
        "articles_saved": 0,
        "findings_created": 0,
        "briefs_written": 0,
        "backfill_articles_checked": 0,
        "backfill_story_links_processed": 0,
        "backfill_observations_processed": 0,
        "backfill_skipped_inconsistent": 0,
        "backfill_failures": 0,
        "structured_feeds_checked": 0,
        "structured_observations_created": 0,
        "structured_feed_errors": 0,
    }
    try:
        cron_row = db.execute(text(
            "select exists (select 1 from cron.job where jobname = "
            "'234-newsroom-autonomous-worker' and active) as scheduled"
        )).mappings().first()
        autonomous_worker["scheduled"] = bool(cron_row["scheduled"]) if cron_row else False
        latest_run = db.execute(text(
            "select id, started_at, completed_at, status, tasks_claimed, "
            "tasks_completed, tasks_failed, articles_saved, findings_created, briefs_written, "
            "backfill_articles_checked, backfill_story_links_processed, "
            "backfill_observations_processed, backfill_skipped_inconsistent, backfill_failures, "
            "structured_feeds_checked, structured_observations_created, structured_feed_errors "
            "from public.newsroom_worker_runs order by started_at desc limit 1"
        )).mappings().first()
        if latest_run:
            autonomous_worker["enabled"] = autonomous_worker["scheduled"]
            autonomous_worker["last_run_id"] = str(latest_run["id"])
            autonomous_worker["last_run_status"] = latest_run["status"]
            autonomous_worker["last_run_at"] = (
                latest_run["completed_at"] or latest_run["started_at"]
            ).isoformat()
            last_activity = latest_run["completed_at"] or latest_run["started_at"]
            if last_activity.tzinfo is None:
                last_activity = last_activity.replace(tzinfo=timezone.utc)
            age = max(0, int((datetime.now(timezone.utc) - last_activity).total_seconds()))
            autonomous_worker["last_run_age_seconds"] = age
            for key in (
                "tasks_claimed", "tasks_completed", "tasks_failed",
                "articles_saved", "findings_created", "briefs_written",
                "backfill_articles_checked", "backfill_story_links_processed",
                "backfill_observations_processed", "backfill_skipped_inconsistent",
                "backfill_failures", "structured_feeds_checked",
                "structured_observations_created", "structured_feed_errors",
            ):
                autonomous_worker[key] = int(latest_run[key] or 0)
            if latest_run["completed_at"] is None:
                autonomous_worker["state"] = "running" if age <= 120 else "stale"
            elif latest_run["status"] == "healthy" and autonomous_worker["scheduled"] and age <= 180:
                autonomous_worker["state"] = "healthy"
            elif latest_run["status"] == "failed":
                autonomous_worker["state"] = "failed"
            elif latest_run["status"] == "completed_with_errors":
                autonomous_worker["state"] = "degraded"
            else:
                autonomous_worker["state"] = "stale"
        elif autonomous_worker["scheduled"]:
            autonomous_worker["enabled"] = True
            autonomous_worker["state"] = "waiting_for_first_run"
    except Exception:
        # Local test/dev databases may not have the cloud worker migration installed.
        autonomous_worker["state"] = "not_configured"

    public_data_status = "local_database"
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        try:
            schedule_check = call_public_rpc("api_public_schedule", {})
            if not isinstance(schedule_check, list) or len(schedule_check) != 7:
                raise PublicDataError("Public schedule RPC returned an invalid shape.")
            public_data_status = "healthy"
        except PublicDataError as exc:
            raise HTTPException(503, "Public newsroom data service is unavailable.") from exc
    return {
        "status": "ok",
        "database": "supabase_rpc" if PUBLIC_DATA_PROVIDER == "supabase_rpc" else "connected",
        "public_data": public_data_status,
        "timezone": "Africa/Lagos",
        "local_time": datetime.now(NEWSROOM_TZ).isoformat(),
        "scheduler_enabled": ENABLE_SCHEDULER,
        "worker": worker,
        "agent_worker": agent_worker,
        "autonomous_worker": autonomous_worker,
    }


@app.get("/api/dashboard", dependencies=[Depends(require_operator)])
def dashboard_data(db: Session = Depends(get_db)):
    now = datetime.now(NEWSROOM_TZ)
    today = now.date()
    slots = (
        db.query(ProgrammeSlot, Programme)
        .join(Programme, Programme.id == ProgrammeSlot.programme_id)
        .filter(ProgrammeSlot.weekday == today.weekday(), ProgrammeSlot.active.is_(True))
        .order_by(ProgrammeSlot.start_time)
        .all()
    )
    schedule = []
    for slot, programme in slots:
        start_local = datetime.combine(today, slot.start_time, NEWSROOM_TZ)
        end_local = start_local + timedelta(minutes=slot.duration_minutes)
        schedule.append({
            "slot_id": slot.id, "programme_id": programme.id, "name": programme.name,
            "slug": programme.slug, "start": start_local.isoformat(), "end": end_local.isoformat(),
            "duration_minutes": slot.duration_minutes, "format_notes": slot.format_notes,
            "status": "upcoming" if end_local > now else "past",
            "theme": resolve_theme(today.weekday()) if programme.theme_aware else None,
        })
    counts = {
        "desks": db.query(ResearchDesk).filter(ResearchDesk.active.is_(True)).count(),
        "sources": db.query(Source).filter(Source.active.is_(True)).count(),
        "articles": db.query(Article).count(),
        "stories": db.query(Story).count(),
        "queued_tasks": db.query(ResearchTask).filter(ResearchTask.status == "queued").count(),
        "desk_assignments": db.query(ResearchAssignment).count(),
        "research_findings": db.query(ResearchFinding).count(),
        "research_briefs": db.query(ResearchBrief).count(),
        "briefs_for_editorial_review": db.query(ResearchBrief).filter(
            ResearchBrief.status.in_(["needs_editorial_review", "extractive_review_required"])
        ).count(),
        "briefs_awaiting_ai_model": db.query(ResearchBrief).filter(
            ResearchBrief.status == "awaiting_ai_model"
        ).count(),
        "assignments_ready": db.query(ResearchAssignment).filter(ResearchAssignment.status == "ready_for_review").count(),
        "failed_sources": db.query(Source).filter(Source.last_status == "failed").count(),
    }
    recent = db.query(Article).order_by(Article.retrieved_at.desc()).limit(8).all()
    return {
        "local_date": today.isoformat(),
        "local_time": now.isoformat(),
        "timezone": "Africa/Lagos",
        "theme": resolve_theme(today.weekday()),
        "counts": counts,
        "today_schedule": schedule,
        "recent_articles": [
            {"id": a.id, "title": a.title, "publisher": a.publisher, "url": a.original_url,
             "published_at": a.published_at.isoformat() if a.published_at else None,
             "retrieved_at": a.retrieved_at.isoformat(), "feed_summary": a.feed_summary}
            for a in recent
        ],
    }


@app.get("/api/programmes", dependencies=[Depends(require_operator)])
def list_programmes(db: Session = Depends(get_db)):
    rows = db.query(ProgrammeSlot, Programme).join(
        Programme, Programme.id == ProgrammeSlot.programme_id
    ).filter(ProgrammeSlot.active.is_(True)).order_by(
        ProgrammeSlot.weekday, ProgrammeSlot.start_time
    ).all()
    return [{
        "slot_id": slot.id, "programme_id": programme.id, "programme": programme.name,
        "slug": programme.slug, "weekday": slot.weekday,
        "day": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][slot.weekday],
        "start_time": slot.start_time.strftime("%H:%M"),
        "duration_minutes": slot.duration_minutes,
        "presenter": slot.presenter, "format_notes": slot.format_notes,
        "theme": resolve_theme(slot.weekday) if programme.theme_aware else None,
    } for slot, programme in rows]


@app.get("/api/programme-catalog", dependencies=[Depends(require_operator)])
def programme_catalog(db: Session = Depends(get_db)):
    rows = db.query(Programme).filter(Programme.active.is_(True)).order_by(Programme.name).all()
    return [{
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "default_duration_minutes": row.default_duration_minutes,
        "theme_aware": row.theme_aware,
    } for row in rows]


class SlotCreate(BaseModel):
    programme_id: str
    weekday: int = Field(ge=0, le=6)
    start_time: time
    duration_minutes: int = Field(ge=1, le=240)
    presenter: str | None = None
    format_notes: str = ""
    active: bool = True


@app.post("/api/slots", dependencies=[Depends(require_operator)])
def create_slot(payload: SlotCreate, db: Session = Depends(get_db)):
    programme = db.query(Programme).filter(
        Programme.id == payload.programme_id, Programme.active.is_(True)
    ).first()
    if not programme:
        raise HTTPException(404, "Active programme not found")
    duplicate = db.query(ProgrammeSlot).filter(
        ProgrammeSlot.programme_id == payload.programme_id,
        ProgrammeSlot.weekday == payload.weekday,
        ProgrammeSlot.start_time == payload.start_time,
    ).first()
    if duplicate:
        raise HTTPException(409, "That programme already has a slot at that weekday and time")
    slot = ProgrammeSlot(**payload.model_dump())
    db.add(slot)
    db.commit()
    return {"created": True, "slot_id": slot.id}


class SlotUpdate(BaseModel):
    programme_id: str | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=240)
    presenter: str | None = None
    format_notes: str | None = None
    active: bool | None = None


@app.patch("/api/slots/{slot_id}", dependencies=[Depends(require_operator)])
def update_slot(slot_id: str, payload: SlotUpdate, db: Session = Depends(get_db)):
    slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Programme slot not found")
    updates = payload.model_dump(exclude_unset=True)
    if "programme_id" in updates:
        if not updates["programme_id"]:
            raise HTTPException(422, "A programme must be selected")
        programme = db.query(Programme).filter(
            Programme.id == updates["programme_id"], Programme.active.is_(True)
        ).first()
        if not programme:
            raise HTTPException(404, "Active programme not found")
    new_programme_id = updates.get("programme_id", slot.programme_id)
    new_weekday = updates.get("weekday", slot.weekday)
    new_start_time = updates.get("start_time", slot.start_time)
    duplicate = db.query(ProgrammeSlot).filter(
        ProgrammeSlot.id != slot.id,
        ProgrammeSlot.programme_id == new_programme_id,
        ProgrammeSlot.weekday == new_weekday,
        ProgrammeSlot.start_time == new_start_time,
        ProgrammeSlot.active.is_(True),
    ).first()
    if duplicate and updates.get("active", slot.active):
        raise HTTPException(409, "Another active slot already uses that programme, weekday and start time")
    for key, value in updates.items():
        setattr(slot, key, value)
    db.commit()
    return {"updated": True, "slot_id": slot.id, "programme_id": slot.programme_id,
            "weekday": slot.weekday, "start_time": slot.start_time.strftime("%H:%M"),
            "duration_minutes": slot.duration_minutes, "presenter": slot.presenter}


@app.get("/api/themes", dependencies=[Depends(require_operator)])
def list_themes(db: Session = Depends(get_db)):
    rows = db.query(EditorialTheme).order_by(EditorialTheme.weekday).all()
    return [{"weekday": r.weekday, "name": r.name, "description": r.description, "topics": r.topics}
            for r in rows]


class ThemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    topics: list[str] | None = None


@app.patch("/api/themes/{weekday}", dependencies=[Depends(require_operator)])
def update_theme(weekday: int, payload: ThemeUpdate, db: Session = Depends(get_db)):
    if weekday < 0 or weekday > 6:
        raise HTTPException(422, "Weekday must be between 0 and 6")
    theme = db.query(EditorialTheme).filter(EditorialTheme.weekday == weekday).first()
    if not theme:
        raise HTTPException(404, "Editorial theme not found")
    updates = payload.model_dump(exclude_unset=True)
    if "topics" in updates:
        if updates["topics"] is None or len(updates["topics"]) > 80:
            raise HTTPException(422, "Provide between 0 and 80 editorial topics")
        updates["topics"] = [str(value).strip()[:120] for value in updates["topics"] if str(value).strip()]
    for key, value in updates.items():
        setattr(theme, key, value)
    db.commit()
    return {"updated": True, "weekday": theme.weekday, "slug": theme.slug, "name": theme.name}


class DeskUpdate(BaseModel):
    remit: str | None = Field(default=None, min_length=5, max_length=4000)
    keywords: list[str] | None = None
    scope: list[str] | None = None
    active: bool | None = None


@app.patch("/api/desks/{desk_slug}", dependencies=[Depends(require_operator)])
def update_research_desk(desk_slug: str, payload: DeskUpdate, db: Session = Depends(get_db)):
    desk = db.query(ResearchDesk).filter(ResearchDesk.slug == desk_slug).first()
    if not desk:
        raise HTTPException(404, "Research desk not found")
    updates = payload.model_dump(exclude_unset=True)
    for key in ("keywords", "scope"):
        if key in updates:
            values = updates[key]
            if values is None or len(values) > 120:
                raise HTTPException(422, f"{key} must contain at most 120 entries")
            updates[key] = list(dict.fromkeys(
                str(value).strip()[:160] for value in values if str(value).strip()
            ))
    for key, value in updates.items():
        setattr(desk, key, value)
    db.commit()
    return {
        "updated": True,
        "slug": desk.slug,
        "name": desk.name,
        "active": desk.active,
        "keyword_count": len(desk.keywords or []),
    }


@app.get("/api/desks", dependencies=[Depends(require_operator)])
def list_desks(db: Session = Depends(get_db)):
    rows = db.query(ResearchDesk).order_by(ResearchDesk.name).all()
    output = []
    for row in rows:
        assigned = db.query(ResearchAssignment).filter(
            ResearchAssignment.desk_slug == row.slug
        ).count()
        ready = db.query(ResearchAssignment).filter(
            ResearchAssignment.desk_slug == row.slug,
            ResearchAssignment.status == "ready_for_review",
        ).count()
        findings = db.query(ResearchFinding).filter(
            ResearchFinding.desk_slug == row.slug
        ).count()
        output.append({
            "slug": row.slug, "name": row.name, "remit": row.remit,
            "keywords": row.keywords, "scope": row.scope, "active": row.active,
            "assignments": assigned, "assignments_ready": ready, "findings": findings,
        })
    return output


@app.get("/api/sources", dependencies=[Depends(require_operator)])
def list_sources(db: Session = Depends(get_db)):
    rows = db.query(Source).order_by(Source.authority_level, Source.name).all()
    return [{
        "id": r.id, "name": r.name, "url": r.url, "source_type": r.source_type,
        "category": r.category, "authority_level": r.authority_level, "active": r.active,
        "description": r.description, "feed_url": r.feed_url,
        "crawl_interval_minutes": r.crawl_interval_minutes,
        "last_status": r.last_status,
        "last_checked_at": r.last_checked_at.isoformat() if r.last_checked_at else None,
        "last_success_at": r.last_success_at.isoformat() if r.last_success_at else None,
        "last_error": r.last_error,
    } for r in rows]


class SourceUpdate(BaseModel):
    feed_url: str | None = None
    active: bool | None = None
    description: str | None = Field(default=None, max_length=4000)
    crawl_interval_minutes: int | None = Field(default=None, ge=5, le=10080)


@app.patch("/api/sources/{source_id}", dependencies=[Depends(require_operator)])
def update_source(source_id: str, payload: SourceUpdate, db: Session = Depends(get_db)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(404, "Source not found")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("feed_url"):
        parsed = urlsplit(updates["feed_url"].strip())
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(422, "Feed URL must be an absolute HTTP(S) URL")
        updates["feed_url"] = updates["feed_url"].strip()
    for key, value in updates.items():
        setattr(source, key, value)
    db.commit()
    return {
        "updated": True,
        "source_id": source.id,
        "feed_url": source.feed_url,
        "active": source.active,
        "crawl_interval_minutes": source.crawl_interval_minutes,
    }


@app.post("/api/ingestion/run", dependencies=[Depends(require_operator)])
async def manual_ingestion(
    limit_sources: int = Query(default=6, ge=1, le=24),
    db: Session = Depends(get_db),
):
    return await run_ingestion(db, limit_sources=limit_sources, force=True)


@app.post("/api/sources/{source_id}/crawl", dependencies=[Depends(require_operator)])
async def crawl_one_source(source_id: str, db: Session = Depends(get_db)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(404, "Source not found")
    return await crawl_source(db, source)


@app.get("/api/articles", dependencies=[Depends(require_operator)])
def list_articles(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    rows = db.query(Article).order_by(Article.retrieved_at.desc()).limit(limit).all()
    article_ids = [row.id for row in rows]
    evidence_rows = db.query(Evidence).filter(Evidence.article_id.in_(article_ids)).all() if article_ids else []
    story_by_article = {row.article_id: row.story_id for row in evidence_rows}
    return [{
        "id": r.id, "title": r.title, "publisher": r.publisher, "url": r.original_url,
        "published_at": r.published_at.isoformat() if r.published_at else None,
        "retrieved_at": r.retrieved_at.isoformat(), "extraction_method": r.extraction_method,
        "feed_summary": r.feed_summary, "syndication_group": r.syndication_group,
        "story_id": story_by_article.get(r.id),
    } for r in rows]


@app.get("/api/tasks", dependencies=[Depends(require_operator)])
def list_tasks(
    limit: int = Query(default=100, ge=1, le=500),
    occurrence_id: str | None = None,
    stage: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(ResearchTask)
    if occurrence_id:
        query = query.filter(ResearchTask.occurrence_id == occurrence_id)
    if stage:
        query = query.filter(ResearchTask.stage == stage)
    if status:
        query = query.filter(ResearchTask.status == status)
    rows = query.order_by(ResearchTask.scheduled_at.desc()).limit(limit).all()
    return [{
        "id": r.id, "occurrence_id": r.occurrence_id, "stage": r.stage,
        "scheduled_at": r.scheduled_at.isoformat(), "status": r.status,
        "attempts": r.attempts, "last_error": r.last_error,
    } for r in rows]


@app.get("/api/occurrences", dependencies=[Depends(require_operator)])
def list_occurrences(
    from_date: date | None = None, days: int = Query(default=7, ge=1, le=14),
    db: Session = Depends(get_db),
):
    start_day = from_date or datetime.now(NEWSROOM_TZ).date()
    start = datetime.combine(start_day, time.min, NEWSROOM_TZ).astimezone(timezone.utc)
    end = start + timedelta(days=days)
    rows = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.start_at >= start,
        ProgrammeOccurrence.start_at < end,
    ).order_by(ProgrammeOccurrence.start_at).all()
    output = []
    for row in rows:
        slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == row.slot_id).first()
        programme = db.query(Programme).filter(Programme.id == slot.programme_id).first() if slot else None
        output.append({
            "id": row.id, "programme": programme.name if programme else "Unknown",
            "start_at": row.start_at.isoformat(), "end_at": row.end_at.isoformat(),
            "status": row.status, "duration_minutes": slot.duration_minutes if slot else 0,
        })
    return output


@app.get("/api/occurrences/{occurrence_id}/research-status", dependencies=[Depends(require_operator)])
def occurrence_research_status(occurrence_id: str, db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")

    tasks = db.query(ResearchTask).filter(
        ResearchTask.occurrence_id == occurrence_id
    ).order_by(ResearchTask.scheduled_at).all()
    assignments = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id
    ).all()
    assignment_ids = [row.id for row in assignments]
    findings_count = db.query(ResearchFinding).filter(
        ResearchFinding.assignment_id.in_(assignment_ids)
    ).count() if assignment_ids else 0
    briefs = db.query(ResearchBrief).filter(
        ResearchBrief.occurrence_id == occurrence_id
    ).all()
    rundown = db.query(Rundown).filter(Rundown.occurrence_id == occurrence_id).first()
    programme_id = db.query(ProgrammeSlot.programme_id).filter(
        ProgrammeSlot.id == occurrence.slot_id
    ).scalar()
    stories_count = db.query(Story).filter(Story.programme_id == programme_id).count() if programme_id else 0

    running = next((task for task in tasks if task.status == "running"), None)
    if occurrence.status == "completed":
        research_status = "completed"
    elif occurrence.status == "awaiting_archive_confirmation":
        research_status = "awaiting_archive_confirmation"
    elif occurrence.status == "ready_for_editorial_review":
        research_status = "ready_for_editorial_review"
    elif occurrence.status == "monitoring":
        research_status = "monitoring_breaking_developments"
    elif running:
        research_status = {
            "T_MINUS_24H": "discovering_stories",
            "T_MINUS_6H": "discovering_stories",
            "T_MINUS_2H": "visual_research_in_progress",
            "T_MINUS_30M": "verification_in_progress",
        }.get(running.stage, "monitoring_breaking_developments")
    elif briefs:
        research_status = "script_preparation"
    elif findings_count:
        research_status = "gathering_evidence"
    elif any(task.status == "completed" for task in tasks):
        research_status = "discovering_stories"
    elif tasks:
        research_status = "research_scheduled"
    else:
        research_status = "not_started"

    due_tasks = [task for task in tasks if task.status in {"queued", "retry"}]
    return {
        "occurrence_id": occurrence.id,
        "programme_status": occurrence.status,
        "breaking_news_override": occurrence.breaking_news_override,
        "breaking_news_headline": occurrence.breaking_news_headline,
        "breaking_news_reason": occurrence.breaking_news_reason,
        "research_status": research_status,
        "scheduled_start": occurrence.start_at.isoformat(),
        "scheduled_end": occurrence.end_at.isoformat(),
        "tasks": {
            "total": len(tasks),
            "queued": sum(task.status == "queued" for task in tasks),
            "running": sum(task.status == "running" for task in tasks),
            "completed": sum(task.status == "completed" for task in tasks),
            "retry": sum(task.status == "retry" for task in tasks),
            "failed": sum(task.status == "failed" for task in tasks),
            "next_due_at": min((task.scheduled_at for task in due_tasks), default=None).isoformat() if due_tasks else None,
        },
        "assignments": {
            "total": len(assignments),
            "assigned": sum(row.status == "assigned" for row in assignments),
            "in_progress": sum(row.status == "in_progress" for row in assignments),
            "ready_for_review": sum(row.status == "ready_for_review" for row in assignments),
            "no_candidates": sum(row.status == "no_candidates" for row in assignments),
            "blocked": sum(row.status == "blocked" for row in assignments),
        },
        "findings": findings_count,
        "briefs": {
            "total": len(briefs),
            "requiring_editorial_review": sum(row.requires_editorial_review for row in briefs),
            "failed": sum(row.status == "failed" for row in briefs),
        },
        "rundown": {
            "exists": rundown is not None,
            "status": rundown.status if rundown else None,
            "target_minutes": rundown.target_duration_minutes if rundown else None,
            "shortage_minutes": rundown.shortage_minutes if rundown else None,
        },
        "stories_linked": stories_count,
        "approved": False,
        "broadcast_ready": False,
        "note": "Approval and broadcast readiness are never inferred from automated research activity.",
    }


@app.get("/api/research-pipeline", dependencies=[Depends(require_operator)])
def research_pipeline(
    limit: int = Query(default=16, ge=1, le=40),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=7)
    rows = db.query(ProgrammeOccurrence).filter(
        or_(
            (ProgrammeOccurrence.end_at >= now) & (ProgrammeOccurrence.start_at < end),
            ProgrammeOccurrence.status == "awaiting_archive_confirmation",
        )
    ).order_by(
        case(
            (ProgrammeOccurrence.status == "awaiting_archive_confirmation", 0),
            else_=1,
        ),
        ProgrammeOccurrence.start_at.asc(),
    ).limit(limit).all()
    output = []
    for occurrence in rows:
        slot = db.query(ProgrammeSlot).filter(
            ProgrammeSlot.id == occurrence.slot_id
        ).first()
        programme = db.query(Programme).filter(
            Programme.id == slot.programme_id
        ).first() if slot else None
        tasks = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == occurrence.id
        ).all()
        assignments = db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrence.id
        ).all()
        assignment_ids = [item.id for item in assignments]
        findings = db.query(ResearchFinding).filter(
            ResearchFinding.assignment_id.in_(assignment_ids)
        ).count() if assignment_ids else 0
        briefs = db.query(ResearchBrief).filter(
            ResearchBrief.occurrence_id == occurrence.id
        ).count()
        running = next((task for task in tasks if task.status == "running"), None)
        if occurrence.status == "completed":
            status = "completed"
        elif occurrence.status == "awaiting_archive_confirmation":
            status = "awaiting_archive_confirmation"
        elif occurrence.status == "ready_for_editorial_review":
            status = "ready_for_editorial_review"
        elif occurrence.status == "monitoring":
            status = "monitoring_breaking_developments"
        elif running:
            status = {
                "T_MINUS_24H": "discovering_stories",
                "T_MINUS_6H": "discovering_stories",
                "T_MINUS_2H": "visual_research_in_progress",
                "T_MINUS_30M": "verification_in_progress",
            }.get(running.stage, "monitoring_breaking_developments")
        elif briefs:
            status = "script_preparation"
        elif findings:
            status = "gathering_evidence"
        elif any(task.status == "completed" for task in tasks):
            status = "discovering_stories"
        else:
            status = "research_scheduled" if tasks else "not_started"
        pending = [task.scheduled_at for task in tasks if task.status in {"queued", "retry"}]
        output.append({
            "occurrence_id": occurrence.id,
            "programme": programme.name if programme else "Unknown programme",
            "weekday": slot.weekday if slot else None,
            "start_at": occurrence.start_at.isoformat(),
            "end_at": occurrence.end_at.isoformat(),
            "programme_status": occurrence.status,
            "archive_ready": occurrence.status == "awaiting_archive_confirmation",
            "breaking_news_override": occurrence.breaking_news_override,
            "breaking_news_headline": occurrence.breaking_news_headline,
            "breaking_news_reason": occurrence.breaking_news_reason,
            "research_status": status,
            "assignments_total": len(assignments),
            "assignments_ready": sum(item.status == "ready_for_review" for item in assignments),
            "assignments_no_candidates": sum(item.status == "no_candidates" for item in assignments),
            "findings": findings,
            "briefs": briefs,
            "tasks_failed": sum(task.status == "failed" for task in tasks),
            "next_due_at": min(pending).isoformat() if pending else None,
            "approved": False,
            "broadcast_ready": False,
        })
    return output


class StoryCreate(BaseModel):
    headline: str = Field(min_length=8, max_length=1000)
    summary: str = ""
    category: str = "general"
    location: str | None = None
    programme_id: str | None = None
    requires_editorial_review: bool = True


class DossierFromArticle(BaseModel):
    programme_id: str | None = None
    location: str | None = Field(default=None, max_length=180)
    recommended_duration_minutes: int = Field(default=2, ge=1, le=60)


class EvidenceCreate(BaseModel):
    claim_text: str = Field(min_length=5, max_length=4000)
    evidence_excerpt: str = Field(min_length=5, max_length=8000)
    source_url: str = Field(min_length=8, max_length=1500)
    independent_source_key: str | None = None
    evidence_role: str = "supporting"
    article_id: str | None = None


class EvidenceCandidateReview(BaseModel):
    decision: str = Field(pattern=r"^(accept|reject)$")
    evidence_role: str = Field(default="supporting", pattern=r"^(primary|supporting|context|contradictory)$")
    editor_name: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=8, max_length=2000)
    publisher_independence_confirmed: bool = False


class EvidenceContradictionResolution(BaseModel):
    resolution: str = Field(pattern=r"^(retain_as_context|reject_evidence)$")
    editor_name: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=10, max_length=2000)


class StoryLinkCandidateReview(BaseModel):
    decision: str = Field(pattern=r"^(accept|reject)$")
    reviewed_by: str = Field(min_length=2, max_length=180)
    review_note: str = Field(min_length=10, max_length=1500)
    evidence_role: str = Field(default="supporting", pattern=r"^(primary|supporting|context|contradictory)$")
    publisher_independence_confirmed: bool = False


@app.get("/api/story-link-candidates", dependencies=[Depends(require_operator)])
def list_story_link_candidates(
    status: str = Query(default="pending_review", pattern=r"^(pending_review|accepted|rejected|all)$"),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
):
    query = (
        db.query(StoryLinkCandidate, Story, Article, Source)
        .join(Story, Story.id == StoryLinkCandidate.candidate_story_id)
        .join(Article, Article.id == StoryLinkCandidate.candidate_article_id)
        .join(Source, Source.id == Article.source_id)
    )
    if status != "all":
        query = query.filter(StoryLinkCandidate.status == status)
    rows = query.order_by(StoryLinkCandidate.created_at.desc()).limit(limit).all()

    # Load the reports already attached to all visible dossiers in two queries,
    # so editors can compare the proposed article with its existing evidence
    # without creating an N+1 query for every candidate card.
    story_ids = {story.id for _, story, _, _ in rows}
    reports_by_story: dict[str, list] = {}
    if story_ids:
        existing_rows = (
            db.query(Evidence, Article, Source)
            .join(Article, Article.id == Evidence.article_id)
            .join(Source, Source.id == Article.source_id)
            .filter(
                Evidence.story_id.in_(story_ids),
                Evidence.evidence_role.in_(["supporting", "primary"]),
            )
            .order_by(Evidence.created_at.asc())
            .all()
        )
        for evidence, existing_article, existing_source in existing_rows:
            reports_by_story.setdefault(evidence.story_id, []).append(
                (evidence, existing_article, existing_source)
            )

    output = []
    for candidate, story, article, source in rows:
        existing_reporting = []
        for evidence, existing_article, existing_source in reports_by_story.get(story.id, []):
            existing_reporting.append({
                "title": existing_article.title,
                "source_name": existing_source.name,
                "publisher": existing_article.publisher,
                "publisher_host": canonical_publisher_host(
                    existing_article.original_url or existing_article.canonical_url
                ),
                "original_publisher_host": canonical_publisher_host(
                    existing_article.original_publisher_url
                ),
                "original_url": existing_article.original_url,
                "published_at": (
                    existing_article.published_at.isoformat()
                    if existing_article.published_at else None
                ),
                "evidence_role": evidence.evidence_role,
                "feed_summary": existing_article.feed_summary,
                "same_reporting_group": shares_reporting_group(article, existing_article),
            })
        output.append({
            "id": candidate.id,
            "candidate_story_id": candidate.candidate_story_id,
            "candidate_article_id": candidate.candidate_article_id,
            "match_score": float(candidate.match_score or 0),
            "match_reason": candidate.match_reason,
            "status": candidate.status,
            "reviewed_by": candidate.reviewed_by,
            "reviewed_at": candidate.reviewed_at.isoformat() if candidate.reviewed_at else None,
            "review_note": candidate.review_note,
            "created_at": candidate.created_at.isoformat() if candidate.created_at else None,
            "candidate_story_headline": story.headline,
            "candidate_article_title": article.title,
            "publisher": article.publisher,
            "original_url": article.original_url,
            "published_at": article.published_at.isoformat() if article.published_at else None,
            "retrieved_at": article.retrieved_at.isoformat() if article.retrieved_at else None,
            "feed_summary": article.feed_summary,
            "candidate_is_full_text": not article.feed_summary and len((article.text or "").split()) >= 60,
            "syndication_group": article.syndication_group,
            "candidate_publisher_host": canonical_publisher_host(
                article.original_url or article.canonical_url
            ),
            "candidate_original_publisher_host": canonical_publisher_host(
                article.original_publisher_url
            ),
            "source_name": source.name,
            "authority_level": source.authority_level,
            "existing_reporting": existing_reporting,
        })
    return output

@app.post("/api/story-link-candidates/{candidate_id}/review", dependencies=[Depends(require_operator)])
def review_story_link_candidate(
    candidate_id: str,
    payload: StoryLinkCandidateReview,
    db: Session = Depends(get_db),
):
    try:
        require_editorial_independence_confirmation(
            payload.decision,
            payload.evidence_role,
            payload.publisher_independence_confirmed,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc))

    candidate = (
        db.query(StoryLinkCandidate)
        .filter(StoryLinkCandidate.id == candidate_id)
        .with_for_update()
        .first()
    )
    if not candidate:
        raise HTTPException(404, "Story link candidate not found")
    if candidate.status != "pending_review":
        raise HTTPException(409, "This story link candidate has already been reviewed.")
    story = db.query(Story).filter(Story.id == candidate.candidate_story_id).first()
    article = db.query(Article).filter(Article.id == candidate.candidate_article_id).first()
    source = db.query(Source).filter(Source.id == article.source_id).first() if article else None
    if not story or not article or not source:
        raise HTTPException(409, "The story, article or registered source for this candidate is unavailable.")

    # Candidate evidence and review queue are one editorial object. Reuse the
    # evidence row created by the worker instead of creating duplicate evidence.
    candidate_evidence = db.query(Evidence).filter(
        Evidence.story_id == story.id,
        Evidence.article_id == article.id,
        Evidence.evidence_role == "candidate_link",
    ).first()

    separate_dossier_story_id = None
    if payload.decision == "reject":
        if candidate_evidence:
            candidate_evidence.evidence_role = "rejected_candidate"
            candidate_evidence.claim_text = "EDITOR REJECTED CANDIDATE LINK: " + candidate_evidence.claim_text
        existing_own_evidence = db.query(Evidence).filter(
            Evidence.article_id == article.id,
            Evidence.evidence_role.in_(["supporting","primary"]),
        ).first()
        if existing_own_evidence:
            separate_dossier_story_id = existing_own_evidence.story_id
        elif not article.feed_summary and len((article.text or "").split()) >= 60:
            new_story = Story(
                headline=article.title,
                summary=(
                    "Unverified source-derived candidate. An editor rejected an earlier "
                    "association with another dossier; this report is retained separately "
                    "for independent review."
                ),
                category=source.category or "general",
                verification_status="unverified",
                editorial_status="needs_review",
                requires_editorial_review=True,
            )
            db.add(new_story)
            db.flush()
            db.add(Evidence(
                story_id=new_story.id,
                article_id=article.id,
                claim_text="Source-reported headline: " + article.title,
                evidence_excerpt=(article.text or "")[:4000],
                source_url=article.original_url,
                evidence_role="supporting",
                independent_source_key=article.syndication_group or article.content_hash or ("article:" + article.id),
            ))
            separate_dossier_story_id = new_story.id
        candidate.status = "rejected"
        candidate.reviewed_by = payload.reviewed_by.strip()
        candidate.reviewed_at = datetime.now(timezone.utc)
        candidate.review_note = payload.review_note.strip()
        db.add(EditorialDecision(
            story_id=story.id,
            decision="story_link_reject",
            editor_name=payload.reviewed_by.strip(),
            reason="Candidate " + candidate_id + ": " + payload.review_note.strip(),
        ))
        db.commit()
        return {
            "reviewed": True,
            "decision": "rejected",
            "verification_status_unchanged": True,
            "separate_dossier_story_id": separate_dossier_story_id,
        }

    if article.feed_summary or len((article.text or "").split()) < 60:
        raise HTTPException(409, "A feed summary or incomplete article cannot corroborate a story.")
    existing_rows = db.query(Evidence).filter(
        Evidence.story_id == story.id,
        Evidence.evidence_role.in_(["supporting","primary"]),
    ).all()
    existing_article_ids = [row.article_id for row in existing_rows if row.article_id]
    if article.id in existing_article_ids:
        raise HTTPException(409, "This article is already linked to the story.")
    existing_articles = db.query(Article).filter(Article.id.in_(existing_article_ids)).all() if existing_article_ids else []
    new_group = article.syndication_group or article.content_hash or ("article:" + article.id)
    if any(shares_reporting_group(article, existing_article) for existing_article in existing_articles):
        raise HTTPException(
            409,
            "This report shares a publisher host or syndication family with existing evidence and cannot count as independent corroboration.",
        )
    if payload.evidence_role == "primary" and not (
        source.authority_level in {"primary", "regulator"}
        or source.source_type in {"primary_institution", "regulator"}
    ):
        raise HTTPException(409, "Only a registered primary institution or regulator can be linked as primary evidence.")

    if candidate_evidence:
        evidence = candidate_evidence
        evidence.evidence_role = payload.evidence_role
        evidence.claim_text = (
            "EDITOR ACCEPTED CANDIDATE LINK as " + payload.evidence_role + ": " +
            evidence.claim_text
        )
    else:
        evidence = Evidence(
            story_id=story.id,
            article_id=article.id,
            claim_text="Editorially linked independent report: " + article.title,
            evidence_excerpt=(article.text or "")[:4000],
            source_url=article.original_url,
            evidence_role=payload.evidence_role,
            independent_source_key=new_group,
        )
        db.add(evidence)
    candidate.status = "accepted"
    candidate.reviewed_by = payload.reviewed_by.strip()
    candidate.reviewed_at = datetime.now(timezone.utc)
    candidate.review_note = payload.review_note.strip()
    db.flush()
    all_evidence = db.query(Evidence).filter(Evidence.story_id == story.id).all()
    all_ids = [row.article_id for row in all_evidence if row.article_id]
    all_articles = db.query(Article).filter(Article.id.in_(all_ids)).all() if all_ids else []
    articles_by_id = {item.id: item for item in all_articles}
    sources_by_id = {
        item.id: item
        for item in db.query(Source).filter(Source.id.in_([item.source_id for item in all_articles])).all()
    } if all_articles else {}
    groups = independent_article_groups(all_evidence, articles_by_id)
    has_primary = has_primary_source_evidence(all_evidence, articles_by_id, sources_by_id)
    if payload.evidence_role == "contradictory":
        story.verification_status = "disputed"
    elif payload.evidence_role in {"supporting","primary"}:
        if has_primary:
            story.verification_status = "confirmed_by_primary_evidence"
        elif len(groups) >= 2:
            story.verification_status = "corroborated"
        else:
            story.verification_status = "developing"
    story.editorial_status = "needs_review"
    story.requires_editorial_review = True
    db.add(EditorialDecision(
        story_id=story.id,
        decision="story_link_accept",
        editor_name=payload.reviewed_by.strip(),
        reason=(
            "Candidate " + candidate_id + " accepted as " + payload.evidence_role +
            (
                "; editor confirmed the original reporting is not copied or syndicated."
                if payload.publisher_independence_confirmed
                else "; no independence acknowledgement required for this evidence role."
            ) +
            " Editorial note: " + payload.review_note.strip()
        ),
    ))
    db.commit()
    return {
        "reviewed": True,
        "decision": "accepted",
        "evidence_linked": True,
        "independent_source_groups": len(groups),
        "primary_evidence_present": has_primary,
        "verification_status": story.verification_status,
        "editorial_approval_still_required": True,
    }


@app.get("/api/stories", dependencies=[Depends(require_operator)])
def list_stories(db: Session = Depends(get_db)):
    rows = db.query(Story).order_by(Story.updated_at.desc()).limit(250).all()
    output = []
    for story in rows:
        programme = db.query(Programme).filter(
            Programme.id == story.programme_id
        ).first() if story.programme_id else None
        presenter_slot = db.query(ProgrammeSlot).filter(
            ProgrammeSlot.programme_id == story.programme_id,
            ProgrammeSlot.active.is_(True),
        ).order_by(ProgrammeSlot.weekday, ProgrammeSlot.start_time).first() if story.programme_id else None
        urgency = score_news_urgency(story.headline, story.summary, story.category)
        output.append({
            "id": story.id,
            "priority_score": urgency["score"],
            "priority_tier": urgency["tier"],
            "priority_reason": urgency["reason"],
            "headline": story.headline,
            "summary": story.summary,
            "category": story.category,
            "location": story.location,
            "event_at": story.event_at.isoformat() if story.event_at else None,
            "verification_status": story.verification_status,
            "editorial_status": story.editorial_status,
            "requires_editorial_review": story.requires_editorial_review,
            "programme_id": story.programme_id,
            "programme": programme.name if programme else None,
            "recommended_presenter": presenter_slot.presenter if presenter_slot else None,
            "recommended_duration_minutes": story.recommended_duration_minutes,
            "created_at": story.created_at.isoformat(),
            "evidence_count": db.query(Evidence).filter(Evidence.story_id == story.id).count(),
        })
    output.sort(key=lambda row: (row["priority_score"], row["created_at"]), reverse=True)
    return output


@app.post("/api/articles/{article_id}/dossier", dependencies=[Depends(require_operator)])
def create_dossier_from_article(
    article_id: str, payload: DossierFromArticle, db: Session = Depends(get_db)
):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "Article not found")

    existing_evidence = db.query(Evidence).filter(Evidence.article_id == article.id).first()
    if existing_evidence:
        existing_story = db.query(Story).filter(Story.id == existing_evidence.story_id).first()
        if existing_story:
            return {
                "id": existing_story.id,
                "headline": existing_story.headline,
                "verification_status": existing_story.verification_status,
                "existing": True,
            }

    programme_id = payload.programme_id
    best_finding = db.query(ResearchFinding).filter(
        ResearchFinding.article_id == article.id
    ).order_by(ResearchFinding.relevance_score.desc()).first()
    category = "general"
    if best_finding:
        category = best_finding.desk_slug
        assignment = db.query(ResearchAssignment).filter(
            ResearchAssignment.id == best_finding.assignment_id
        ).first()
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == assignment.occurrence_id
        ).first() if assignment else None
        slot = db.query(ProgrammeSlot).filter(
            ProgrammeSlot.id == occurrence.slot_id
        ).first() if occurrence else None
        if programme_id is None and slot:
            programme_id = slot.programme_id

    if programme_id and not db.query(Programme).filter(Programme.id == programme_id).first():
        raise HTTPException(404, "Programme not found")

    body = (article.text or "").strip()
    if not body:
        raise HTTPException(409, "This article has no stored text to attach as dossier evidence")
    excerpt = body.split("\n\n", 1)[0].strip()
    if len(excerpt) < 10:
        excerpt = body[:1000].strip()
    excerpt = excerpt[:4000]

    story = Story(
        headline=article.title,
        summary=(
            "Unverified source-derived candidate. Write an editorial summary and confirm "
            "the event date and material claims against the original source before use."
        ),
        category=category,
        location=payload.location,
        event_at=None,
        verification_status="unverified",
        editorial_status="needs_review",
        programme_id=programme_id,
        recommended_duration_minutes=payload.recommended_duration_minutes,
        requires_editorial_review=True,
    )
    db.add(story)
    db.flush()
    evidence = Evidence(
        story_id=story.id,
        article_id=article.id,
        claim_text=f"Publisher headline recorded: {article.title}",
        evidence_excerpt=excerpt,
        source_url=article.original_url,
        evidence_role="supporting",
        independent_source_key=article.syndication_group or article.content_hash,
    )
    db.add(evidence)
    db.commit()
    return {
        "id": story.id,
        "headline": story.headline,
        "verification_status": story.verification_status,
        "editorial_status": story.editorial_status,
        "evidence_count": 1,
        "existing": False,
    }


@app.post("/api/stories", dependencies=[Depends(require_operator)])
def create_story(payload: StoryCreate, db: Session = Depends(get_db)):
    if payload.programme_id and not db.query(Programme).filter(
        Programme.id == payload.programme_id
    ).first():
        raise HTTPException(404, "Programme not found")
    story = Story(**payload.model_dump())
    db.add(story)
    db.commit()
    db.refresh(story)
    return {"id": story.id, "headline": story.headline, "verification_status": story.verification_status}


@app.post("/api/stories/{story_id}/evidence", dependencies=[Depends(require_operator)])
def add_evidence(story_id: str, payload: EvidenceCreate, db: Session = Depends(get_db)):
    story = db.query(Story).filter(Story.id == story_id).first()
    if not story:
        raise HTTPException(404, "Story not found")
    allowed_roles = {"primary", "supporting", "context", "contradictory"}
    if payload.evidence_role not in allowed_roles:
        raise HTTPException(422, "Unsupported evidence role")
    article = None
    if payload.article_id:
        article = db.query(Article).filter(Article.id == payload.article_id).first()
        if not article:
            raise HTTPException(404, "Article not found")
        if not article_evidence_matches(article, payload.source_url, payload.evidence_excerpt):
            raise HTTPException(
                409,
                "Evidence URL or quoted excerpt does not match the retrieved article. "
                "Use the exact source URL and a passage present in the stored article text.",
            )
        independence_key = article.syndication_group or article.content_hash
    else:
        from app.services.dedup import canonicalize_url
        try:
            canonical_source_url = canonicalize_url(payload.source_url)
        except ValueError as exc:
            raise HTTPException(422, "Evidence source URL must be absolute HTTP(S)") from exc
        independence_key = f"external:{urlsplit(canonical_source_url).netloc.lower()}"
    evidence_data = payload.model_dump(exclude={"independent_source_key"})
    evidence = Evidence(
        story_id=story_id,
        **evidence_data,
        independent_source_key=independence_key,
    )
    db.add(evidence)
    story.verification_status = "developing"
    story.editorial_status = "needs_review"
    db.commit()
    return {"id": evidence.id, "evidence_linked": True}


@app.post("/api/evidence/{evidence_id}/review", dependencies=[Depends(require_operator)])
def review_candidate_evidence(
    evidence_id: str,
    payload: EvidenceCandidateReview,
    db: Session = Depends(get_db),
):
    evidence = db.query(Evidence).filter(Evidence.id == evidence_id).first()
    if not evidence:
        raise HTTPException(404, "Evidence record not found")
    if evidence.evidence_role != "candidate_link":
        raise HTTPException(409, "This evidence record is not awaiting candidate-link review")

    separate_dossier_story_id = None
    independent_groups = set()
    primary_evidence_present = False
    if payload.decision == "accept":
        article = db.query(Article).filter(Article.id == evidence.article_id).first() if evidence.article_id else None
        if article is None or article.feed_summary or len((article.text or "").split()) < 60:
            raise HTTPException(409, "A feed summary or incomplete article cannot be accepted as story evidence.")

        if payload.evidence_role in {"supporting", "primary"}:
            try:
                require_editorial_independence_confirmation(
                    "accept", payload.evidence_role,
                    payload.publisher_independence_confirmed,
                )
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc

            existing_support = db.query(Evidence).filter(
                Evidence.story_id == evidence.story_id,
                Evidence.evidence_role.in_(["supporting", "primary"]),
            ).all()
            existing_ids = [row.article_id for row in existing_support if row.article_id]
            existing_articles = db.query(Article).filter(
                Article.id.in_(existing_ids)
            ).all() if existing_ids else []
            if any(shares_reporting_group(article, existing_article) for existing_article in existing_articles):
                raise HTTPException(
                    409,
                    "This report shares a registered source, publisher identity, publisher host or syndication/content fingerprint with existing evidence and cannot count as independent corroboration.",
                )

        if payload.evidence_role == "primary":
            source = db.query(Source).filter(Source.id == article.source_id).first()
            if source is None or not (
                source.authority_level in {"primary", "regulator"}
                or source.source_type in {"primary_institution", "regulator"}
            ):
                raise HTTPException(422, "Primary evidence requires a registered primary institution or regulator")

        evidence.evidence_role = payload.evidence_role
        evidence.claim_text = "EDITOR ACCEPTED CANDIDATE LINK as " + payload.evidence_role + ": " + evidence.claim_text
        db.flush()
        all_evidence = db.query(Evidence).filter(Evidence.story_id == evidence.story_id).all()
        all_ids = [row.article_id for row in all_evidence if row.article_id]
        all_articles = db.query(Article).filter(Article.id.in_(all_ids)).all() if all_ids else []
        articles_by_id = {row.id: row for row in all_articles}
        sources_by_id = {
            row.id: row for row in db.query(Source)
            .filter(Source.id.in_([article_row.source_id for article_row in all_articles])).all()
        } if all_articles else {}
        independent_groups = independent_article_groups(all_evidence, articles_by_id)
        primary_evidence_present = has_primary_source_evidence(
            all_evidence, articles_by_id, sources_by_id
        )
        story = db.query(Story).filter(Story.id == evidence.story_id).first()
        if has_contradictory_evidence(all_evidence):
            story.verification_status = "disputed"
        elif payload.evidence_role == "contradictory":
            story.verification_status = "disputed"
        elif payload.evidence_role in {"supporting", "primary"}:
            if primary_evidence_present:
                story.verification_status = "confirmed_by_primary_evidence"
            elif len(independent_groups) >= 2:
                story.verification_status = "corroborated"
            else:
                story.verification_status = "developing"
        story.editorial_status = "needs_review"
        story.requires_editorial_review = True
    else:
        evidence.evidence_role = "rejected_candidate"
        evidence.claim_text = "EDITOR REJECTED CANDIDATE LINK: " + evidence.claim_text
        article = db.query(Article).filter(Article.id == evidence.article_id).first() if evidence.article_id else None
        if article and not article.feed_summary and len((article.text or "").split()) >= 60:
            already_dossier_evidence = db.query(Evidence).filter(
                Evidence.article_id == article.id,
                Evidence.evidence_role.in_(["supporting", "primary"]),
            ).first()
            if already_dossier_evidence:
                separate_dossier_story_id = already_dossier_evidence.story_id
            else:
                source = db.query(Source).filter(Source.id == article.source_id).first()
                new_story = Story(
                    headline=article.title,
                    summary=(
                        "Unverified source-derived candidate. An editor rejected an earlier "
                        "association with another dossier; this report is retained separately "
                        "for independent review."
                    ),
                    category=source.category if source and source.category else "general",
                    verification_status="unverified",
                    editorial_status="needs_review",
                    requires_editorial_review=True,
                )
                db.add(new_story)
                db.flush()
                db.add(Evidence(
                    story_id=new_story.id,
                    article_id=article.id,
                    claim_text="Source-reported headline: " + article.title,
                    evidence_excerpt=(article.text or "")[:4000],
                    source_url=article.original_url,
                    evidence_role="supporting",
                    independent_source_key=article.syndication_group or article.content_hash or ("article:" + article.id),
                ))
                separate_dossier_story_id = new_story.id

    audit_reason = "Evidence " + evidence.id + ": " + payload.reason.strip()
    if payload.decision == "accept" and payload.evidence_role in {"supporting", "primary"}:
        audit_reason += "; editor confirmed original reporting was checked for copied or syndicated material."
    audit = EditorialDecision(
        story_id=evidence.story_id,
        decision="evidence_accept" if payload.decision == "accept" else "evidence_reject",
        editor_name=payload.editor_name.strip(),
        reason=audit_reason,
    )
    queued_candidate = db.query(StoryLinkCandidate).filter(
        StoryLinkCandidate.candidate_story_id == evidence.story_id,
        StoryLinkCandidate.candidate_article_id == evidence.article_id,
        StoryLinkCandidate.status == "pending_review",
    ).first()
    if queued_candidate:
        queued_candidate.status = "accepted" if payload.decision == "accept" else "rejected"
        queued_candidate.reviewed_by = payload.editor_name.strip()
        queued_candidate.reviewed_at = datetime.now(timezone.utc)
        queued_candidate.review_note = payload.reason.strip()
    db.add(audit)
    db.commit()
    db.refresh(evidence)
    return {
        "evidence_id": evidence.id,
        "decision": payload.decision,
        "evidence_role": evidence.evidence_role,
        "story_verification_status": db.query(Story.verification_status)
            .filter(Story.id == evidence.story_id).scalar(),
        "independent_source_groups": len(independent_groups),
        "primary_evidence_present": primary_evidence_present,
        "separate_dossier_story_id": separate_dossier_story_id,
    }


@app.post("/api/evidence/{evidence_id}/resolve-contradiction", dependencies=[Depends(require_operator)])
def resolve_contradictory_evidence(
    evidence_id: str,
    payload: EvidenceContradictionResolution,
    db: Session = Depends(get_db),
):
    evidence = db.query(Evidence).filter(Evidence.id == evidence_id).first()
    if not evidence:
        raise HTTPException(404, "Evidence record not found")
    if evidence.evidence_role != "contradictory":
        raise HTTPException(409, "Only evidence currently marked contradictory can be resolved.")

    previous_claim = evidence.claim_text
    evidence.evidence_role = (
        "context" if payload.resolution == "retain_as_context" else "rejected_candidate"
    )
    evidence.claim_text = (
        "EDITOR RESOLVED CONTRADICTION (" + payload.resolution + "): " + previous_claim
    )

    story = db.query(Story).filter(Story.id == evidence.story_id).first()
    if story is None:
        raise HTTPException(404, "Story dossier not found")
    evidence_rows = db.query(Evidence).filter(Evidence.story_id == story.id).all()
    article_ids = {row.article_id for row in evidence_rows if row.article_id}
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    articles_by_id = {row.id: row for row in articles}
    source_ids = {row.source_id for row in articles if row.source_id}
    sources = db.query(Source).filter(Source.id.in_(source_ids)).all() if source_ids else []
    sources_by_id = {row.id: row for row in sources}
    story.verification_status = derive_story_verification_status(
        evidence_rows, articles_by_id, sources_by_id
    )
    story.editorial_status = "needs_review"
    story.requires_editorial_review = True
    story.updated_at = datetime.now(timezone.utc)
    db.add(EditorialDecision(
        story_id=story.id,
        decision="contradiction_resolved",
        editor_name=payload.editor_name.strip(),
        reason=(
            "Evidence " + evidence.id + " reclassified as " + evidence.evidence_role +
            ". Editorial resolution: " + payload.reason.strip()
        ),
    ))
    db.commit()
    return {
        "resolved": True,
        "evidence_id": evidence.id,
        "evidence_role": evidence.evidence_role,
        "verification_status": story.verification_status,
        "other_contradictions_remain": has_contradictory_evidence(evidence_rows),
        "editorial_approval_required": True,
    }


@app.get("/api/visual-assets", dependencies=[Depends(require_operator)])
def list_visual_assets(db: Session = Depends(get_db)):
    rows = db.query(VisualAsset).order_by(VisualAsset.created_at.desc()).limit(100).all()
    return [{
        "id": a.id,
        "story_id": a.story_id,
        "story_headline": db.query(Story.headline).filter(Story.id == a.story_id).scalar() if a.story_id else None,
        "media_type": a.media_type,
        "source_url": a.source_url,
        "source_page_url": a.source_page_url,
        "license_url": a.license_url,
        "creator": a.creator,
        "uploaded_at": a.uploaded_at.isoformat() if a.uploaded_at else None,
        "description": a.description,
        "relevance": a.relevance,
        "location": a.location,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "attribution_requirements": a.attribution_requirements,
        "licence_status": a.licence_status,
        "reuse_approved": a.reuse_approved,
        "illustrative_only": a.illustrative_only,
    } for a in rows]


@app.get("/api/rundowns", dependencies=[Depends(require_operator)])
def list_rundowns(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = db.query(Rundown).order_by(Rundown.generated_at.desc()).limit(limit).all()
    output = []
    for rundown in rows:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == rundown.occurrence_id
        ).first()
        slot = db.query(ProgrammeSlot).filter(
            ProgrammeSlot.id == occurrence.slot_id
        ).first() if occurrence else None
        programme = db.query(Programme).filter(
            Programme.id == slot.programme_id
        ).first() if slot else None
        segments = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == rundown.id
        ).order_by(RundownSegment.position).all()
        output.append({
            "id": rundown.id,
            "occurrence_id": rundown.occurrence_id,
            "programme": programme.name if programme else "Unknown programme",
            "programme_slug": programme.slug if programme else None,
            "start_at": occurrence.start_at.isoformat() if occurrence else None,
            "end_at": occurrence.end_at.isoformat() if occurrence else None,
            "timezone": occurrence.timezone_name if occurrence else "Africa/Lagos",
            "target_duration_minutes": rundown.target_duration_minutes,
            "segment_total_minutes": sum(segment.duration_minutes for segment in segments),
            "shortage_minutes": rundown.shortage_minutes,
            "status": rundown.status,
            "generated_at": rundown.generated_at.isoformat(),
            "segments": [{
                "id": segment.id,
                "position": segment.position,
                "title": segment.title,
                "duration_minutes": segment.duration_minutes,
                "narration": segment.narration,
                "target_narration_words": segment.target_narration_words,
                "speaking_rate_wpm": segment.speaking_rate_wpm,
                "transition_instructions": segment.transition_instructions,
                "facts": segment.facts,
                "evidence_refs": segment.evidence_refs,
                "visual_cues": segment.visual_cues,
                "editorial_status": segment.editorial_status,
            } for segment in segments],
        })
    return output


class RundownEditorialReviewRequest(BaseModel):
    decision: str = Field(pattern=r"^(approve|hold|reject)$")
    reviewer_name: str = Field(min_length=2, max_length=180)
    timing_checked: bool = False
    script_checked: bool = False
    source_evidence_checked: bool = False
    visual_rights_checked: bool = False
    guest_booking_checked: bool = False
    review_note: str = Field(min_length=10, max_length=2000)


def _assess_rundown_in_database(db: Session, rundown: Rundown, segments: list[RundownSegment]) -> dict:
    article_ids = {str(v) for s in segments for v in (s.evidence_refs or []) if v}
    verified_article_ids: set[str] = set()
    full_text_article_ids: set[str] = set()
    if article_ids:
        verified_rows = (
            db.query(Evidence.article_id).join(Story, Story.id == Evidence.story_id)
            .filter(Evidence.article_id.in_(article_ids),
                    Evidence.evidence_role.in_(["supporting","primary"]),
                    Story.verification_status.in_(["corroborated","confirmed_by_primary_evidence"]))
            .distinct().all()
        )
        verified_article_ids = {str(r[0]) for r in verified_rows if r[0]}
        articles = db.query(Article).filter(Article.id.in_(article_ids)).all()
        full_text_article_ids = {str(a.id) for a in articles if not a.feed_summary and len((a.text or "").split()) >= 60}

    visual_ids = {str(c.get("asset_id")) for s in segments for c in (s.visual_cues or [])
                  if isinstance(c,dict) and c.get("asset_id")}
    cleared_visual_ids: set[str] = set()
    if visual_ids:
        cleared = (
            db.query(VisualAssetRightsReview.visual_asset_id)
            .join(VisualAsset, VisualAsset.id == VisualAssetRightsReview.visual_asset_id)
            .filter(VisualAsset.id.in_(visual_ids), VisualAsset.reuse_approved.is_(True),
                    VisualAsset.illustrative_only.is_(False),
                    VisualAssetRightsReview.decision == "cleared",
                    VisualAssetRightsReview.illustrative_only.is_(False),
                    VisualAssetRightsReview.source_page_checked.is_(True),
                    VisualAssetRightsReview.licence_checked.is_(True),
                    VisualAssetRightsReview.attribution_checked.is_(True),
                    VisualAssetRightsReview.event_relevance_checked.is_(True),
                    VisualAssetRightsReview.event_date_checked_or_unavailable.is_(True))
            .distinct().all()
        )
        cleared_visual_ids = {str(r[0]) for r in cleared if r[0]}

    needs_guest = any("interview" in (s.title or "").casefold() or "discussion" in (s.title or "").casefold()
                      for s in segments)
    interview_ready = False
    if needs_guest:
        interview_ready = bool(db.execute(text("""
            select exists (
              select 1 from interviews i
              where i.occurrence_id=:occurrence_id and i.status='confirmed'
                and i.editorial_approved is true and i.technical_ready is true
                and exists (
                  select 1 from interview_guests ig
                  join recording_consents rc on rc.interview_id=ig.interview_id
                    and rc.guest_id=ig.guest_id and rc.consent_status='granted'
                  where ig.interview_id=i.id and ig.confirmation_status='confirmed'
                )
            )
        """), {"occurrence_id":rundown.occurrence_id}).scalar())
    return assess_rundown_readiness(rundown,segments,verified_article_ids=verified_article_ids,
        full_text_article_ids=full_text_article_ids,cleared_visual_ids=cleared_visual_ids,interview_ready=interview_ready)


@app.get("/api/rundowns/{rundown_id}/readiness", dependencies=[Depends(require_operator)])
def rundown_readiness(rundown_id: str, db: Session = Depends(get_db)):
    rundown = db.query(Rundown).filter(Rundown.id==rundown_id).first()
    if not rundown: raise HTTPException(404,"Rundown not found")
    segments = db.query(RundownSegment).filter(RundownSegment.rundown_id==rundown.id).order_by(RundownSegment.position).all()
    readiness = _assess_rundown_in_database(db,rundown,segments)
    latest = db.query(RundownEditorialReview).filter(RundownEditorialReview.rundown_id==rundown.id).order_by(RundownEditorialReview.created_at.desc()).first()
    return {"rundown_id":rundown.id,"status":rundown.status,"readiness":readiness,
        "latest_review":({"decision":latest.decision,"reviewer_name":latest.reviewer_name,
          "review_note":latest.review_note,"created_at":latest.created_at.isoformat() if latest.created_at else None,
          "blockers":latest.blockers or []} if latest else None)}


@app.post("/api/rundowns/{rundown_id}/review", dependencies=[Depends(require_operator)])
def review_rundown(rundown_id: str, payload: RundownEditorialReviewRequest, db: Session = Depends(get_db)):
    rundown = db.query(Rundown).filter(Rundown.id==rundown_id).first()
    if not rundown: raise HTTPException(404,"Rundown not found")
    blockers: list[str] = []
    if payload.decision=="approve":
        segments = db.query(RundownSegment).filter(RundownSegment.rundown_id==rundown.id).order_by(RundownSegment.position).all()
        readiness = _assess_rundown_in_database(db,rundown,segments)
        blockers.extend(readiness["blockers"])
        required = {"timing_checked":payload.timing_checked,"script_checked":payload.script_checked,
            "source_evidence_checked":payload.source_evidence_checked,"visual_rights_checked":payload.visual_rights_checked,
            "guest_booking_checked":payload.guest_booking_checked}
        blockers.extend("Editor checklist not completed: "+name.replace("_"," ")+"."
                        for name,checked in required.items() if not checked)
        rundown.shortage_minutes = readiness["shortage_minutes"]
    audit_decision = "approval_blocked" if payload.decision=="approve" and blockers else {
        "approve":"approved","hold":"hold","reject":"rejected"}[payload.decision]
    audit = RundownEditorialReview(rundown_id=rundown.id,reviewer_name=payload.reviewer_name.strip(),
        decision=audit_decision,timing_checked=payload.timing_checked,script_checked=payload.script_checked,
        source_evidence_checked=payload.source_evidence_checked,visual_rights_checked=payload.visual_rights_checked,
        guest_booking_checked=payload.guest_booking_checked,review_note=payload.review_note.strip(),blockers=blockers)
    db.add(audit)
    if audit_decision=="approved":
        rundown.status="editorially_approved"; rundown.shortage_minutes=0
    elif audit_decision=="hold": rundown.status="editorial_hold"
    elif audit_decision=="rejected": rundown.status="editorial_rejected"
    db.commit(); db.refresh(audit)
    if blockers:
        raise HTTPException(409,detail={"message":"Rundown approval is blocked until every editorial and production requirement is satisfied.",
            "blockers":blockers,"shortage_minutes":rundown.shortage_minutes,"review_id":audit.id})
    return {"review_id":audit.id,"decision":audit_decision,"rundown_status":rundown.status,
        "editorially_approved":rundown.status=="editorially_approved","broadcast_ready":False,"blockers":[]}


class RundownSegmentUpdate(BaseModel):
    narration: str = Field(max_length=16000)
    transition_instructions: str = Field(default="", max_length=4000)


@app.patch("/api/rundown-segments/{segment_id}", dependencies=[Depends(require_operator)])
def update_rundown_segment(
    segment_id: str,
    payload: RundownSegmentUpdate,
    db: Session = Depends(get_db),
):
    segment = db.query(RundownSegment).filter(
        RundownSegment.id == segment_id
    ).first()
    if not segment:
        raise HTTPException(404, "Rundown segment not found")
    segment.narration = payload.narration.strip()
    segment.transition_instructions = payload.transition_instructions.strip()
    segment.editorial_status = "script_needs_editorial_review"
    rundown = db.query(Rundown).filter(Rundown.id == segment.rundown_id).first()
    if rundown:
        rundown.status = "draft_needs_editorial_content"
        rundown.shortage_minutes = rundown.target_duration_minutes
    db.commit()
    return {
        "updated": True,
        "segment_id": segment.id,
        "editorial_status": segment.editorial_status,
        "narration_words": len(segment.narration.split()),
        "target_narration_words": segment.target_narration_words,
        "duration_minutes": segment.duration_minutes,
        "broadcast_ready": False,
    }


@app.post("/api/rundowns/{occurrence_id}/generate", dependencies=[Depends(require_operator)])
def generate_rundown(occurrence_id: str, db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    rundown = generate_draft_rundown(db, occurrence)
    segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).order_by(RundownSegment.position).all()
    return {
        "id": rundown.id, "status": rundown.status,
        "target_duration_minutes": rundown.target_duration_minutes,
        "shortage_minutes": rundown.shortage_minutes,
        "segment_total_minutes": sum(s.duration_minutes for s in segments),
        "segments": [{"title": s.title, "duration_minutes": s.duration_minutes} for s in segments],
    }



@app.post("/api/rundowns/{occurrence_id}/generate-scripts", dependencies=[Depends(require_operator)])
async def generate_rundown_scripts(occurrence_id: str, db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    if not db.query(Rundown).filter(Rundown.occurrence_id == occurrence_id).first():
        generate_draft_rundown(db, occurrence)
    result = await generate_rundown_narration(db, occurrence_id)
    if result.get("status") == "not_configured":
        raise HTTPException(
            409,
            "Local AI narration is not configured. Set OLLAMA_MODEL and connect the self-hosted Ollama service.",
        )
    return result


@app.get("/api/assignments", dependencies=[Depends(require_operator)])
def list_assignments(
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(ResearchAssignment, ResearchDesk, ProgrammeOccurrence).join(
        ResearchDesk, ResearchDesk.slug == ResearchAssignment.desk_slug
    ).join(
        ProgrammeOccurrence, ProgrammeOccurrence.id == ResearchAssignment.occurrence_id
    )
    if status:
        query = query.filter(ResearchAssignment.status == status)
    rows = query.order_by(ResearchAssignment.due_at.asc()).limit(limit).all()
    output = []
    for assignment, desk, occurrence in rows:
        slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == occurrence.slot_id).first()
        programme = db.query(Programme).filter(Programme.id == slot.programme_id).first() if slot else None
        output.append({
            "id": assignment.id,
            "desk_slug": desk.slug,
            "desk": desk.name,
            "programme": programme.name if programme else "Unknown",
            "occurrence_id": occurrence.id,
            "broadcast_start": occurrence.start_at.isoformat(),
            "due_at": assignment.due_at.isoformat(),
            "priority": assignment.priority,
            "instructions": assignment.instructions,
            "status": assignment.status,
        })
    return output


@app.get("/api/findings", dependencies=[Depends(require_operator)])
def list_findings(
    desk_slug: str | None = None,
    assignment_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = (
        db.query(ResearchFinding, Article, ResearchDesk)
        .join(Article, Article.id == ResearchFinding.article_id)
        .join(ResearchDesk, ResearchDesk.slug == ResearchFinding.desk_slug)
    )
    if desk_slug:
        query = query.filter(ResearchFinding.desk_slug == desk_slug)
    if assignment_id:
        query = query.filter(ResearchFinding.assignment_id == assignment_id)
    rows = query.order_by(
        ResearchFinding.relevance_score.desc(), ResearchFinding.created_at.desc()
    ).limit(limit).all()
    output = []
    for finding, article, desk in rows:
        urgency = score_news_urgency(article.title, article.text or "", desk.slug)
        output.append({
        "id": finding.id,
        "urgency_score": urgency["score"],
        "urgency_tier": urgency["tier"],
        "urgency_reason": urgency["reason"],
        "assignment_id": finding.assignment_id,
        "desk_slug": desk.slug,
        "desk": desk.name,
        "relevance_score": finding.relevance_score,
        "matched_terms": finding.matched_terms,
        "disposition": finding.disposition,
        "article_id": article.id,
        "title": article.title,
        "publisher": article.publisher,
        "url": article.original_url,
        "published_at": article.published_at.isoformat() if article.published_at else None,
        "retrieved_at": article.retrieved_at.isoformat(),
        "feed_summary": article.feed_summary,
        "excerpt": (article.text or "")[:420],
        "syndication_group": article.syndication_group,
    })
    output.sort(key=lambda row: (row["urgency_score"], row["relevance_score"], row["retrieved_at"]), reverse=True)
    return output


class AssignmentUpdate(BaseModel):
    status: str


@app.patch("/api/assignments/{assignment_id}", dependencies=[Depends(require_operator)])
def update_assignment(
    assignment_id: str, payload: AssignmentUpdate, db: Session = Depends(get_db)
):
    allowed = {"assigned", "in_progress", "ready_for_review", "no_candidates", "blocked", "completed"}
    if payload.status not in allowed:
        raise HTTPException(422, "Unsupported research assignment status")
    assignment = db.query(ResearchAssignment).filter(
        ResearchAssignment.id == assignment_id
    ).first()
    if not assignment:
        raise HTTPException(404, "Research assignment not found")
    assignment.status = payload.status
    db.commit()
    return {"updated": True, "id": assignment.id, "status": assignment.status}


@app.get("/api/briefs", dependencies=[Depends(require_operator)])
def list_research_briefs(
    occurrence_id: str | None = None,
    desk_slug: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(ResearchBrief, ResearchDesk).join(
        ResearchDesk, ResearchDesk.slug == ResearchBrief.desk_slug
    )
    if occurrence_id:
        query = query.filter(ResearchBrief.occurrence_id == occurrence_id)
    if desk_slug:
        query = query.filter(ResearchBrief.desk_slug == desk_slug)
    rows = query.order_by(
        ResearchBrief.generated_at.desc().nullslast(), ResearchBrief.created_at.desc()
    ).limit(limit).all()
    article_ids = {
        article_id
        for brief, _desk in rows
        for article_id in [*(brief.source_article_ids or []), *(brief.rewrite_source_ids or [])]
    }
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    article_map = {article.id: article for article in articles}
    output = []
    for brief, desk in rows:
        source_refs = []
        for article_id in dict.fromkeys([*(brief.source_article_ids or []), *(brief.rewrite_source_ids or [])]):
            article = article_map.get(article_id)
            if article is None:
                continue
            source_refs.append({
                "id": article.id,
                "title": article.title,
                "publisher": article.publisher or "Unknown publisher",
                "url": article.original_url,
                "published_at": article.published_at.isoformat() if article.published_at else None,
                "retrieved_at": article.retrieved_at.isoformat(),
                "feed_summary": article.feed_summary,
                "syndication_group": article.syndication_group,
            })
        output.append({
            "id": brief.id,
            "occurrence_id": brief.occurrence_id,
            "desk_slug": desk.slug,
            "desk": desk.name,
            "status": brief.status,
            "model_name": brief.model_name,
            "summary": brief.summary,
            "key_points": brief.key_points,
            "open_questions": brief.open_questions,
            "conflicts": brief.conflicts,
            "source_article_ids": brief.source_article_ids,
            "sources": source_refs,
            "editorial_draft": brief.editorial_draft,
            "rewrite_status": brief.rewrite_status,
            "rewrite_sources": [
                source for source in source_refs if source["id"] in set(brief.rewrite_source_ids or [])
            ],
            "requires_editorial_review": brief.requires_editorial_review,
            "error": brief.error,
            "generated_at": brief.generated_at.isoformat() if brief.generated_at else None,
        })
    return output


@app.post("/api/occurrences/{occurrence_id}/briefs/generate", dependencies=[Depends(require_operator)])
async def generate_research_briefs(occurrence_id: str, db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    result = await generate_occurrence_briefs(db, occurrence_id)
    if result.get("status") == "not_configured":
        raise HTTPException(
            409,
            "Local AI is not configured. Set OLLAMA_MODEL and make the self-hosted Ollama endpoint available.",
        )
    return result


@app.get("/api/dossiers/{story_id}", dependencies=[Depends(require_operator)])
def get_dossier(story_id: str, db: Session = Depends(get_db)):
    story = db.query(Story).filter(Story.id == story_id).first()
    if not story:
        raise HTTPException(404, "Story not found")
    evidence = db.query(Evidence).filter(Evidence.story_id == story_id).all()
    article_ids = {row.article_id for row in evidence if row.article_id}
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    article_map = {row.id: row for row in articles}
    source_ids = {row.source_id for row in articles if row.source_id}
    source_rows = db.query(Source).filter(Source.id.in_(source_ids)).all() if source_ids else []
    source_map = {row.id: row for row in source_rows}
    programme = db.query(Programme).filter(
        Programme.id == story.programme_id
    ).first() if story.programme_id else None
    presenter_slot = db.query(ProgrammeSlot).filter(
        ProgrammeSlot.programme_id == story.programme_id,
        ProgrammeSlot.active.is_(True),
    ).order_by(ProgrammeSlot.weekday, ProgrammeSlot.start_time).first() if story.programme_id else None
    corrections = db.query(StoryCorrection).filter(
        StoryCorrection.story_id == story_id
    ).order_by(StoryCorrection.created_at).all()
    decisions = db.query(EditorialDecision).filter(
        EditorialDecision.story_id == story_id
    ).order_by(EditorialDecision.created_at).all()
    return {
        "story": {
            "id": story.id,
            "headline": story.headline,
            "summary": story.summary,
            "category": story.category,
            "location": story.location,
            "event_at": story.event_at.isoformat() if story.event_at else None,
            "verification_status": story.verification_status,
            "editorial_status": story.editorial_status,
            "requires_editorial_review": story.requires_editorial_review,
            "programme_id": story.programme_id,
            "recommended_programme": programme.name if programme else None,
            "recommended_presenter": presenter_slot.presenter if presenter_slot else None,
            "recommended_duration_minutes": story.recommended_duration_minutes,
        },
        "evidence": [{
            "id": row.id,
            "claim_text": row.claim_text,
            "evidence_excerpt": row.evidence_excerpt,
            "source_url": row.source_url,
            "evidence_role": row.evidence_role,
            "independent_source_key": row.independent_source_key,
            "article_id": row.article_id,
            "publisher": article_map[row.article_id].publisher if row.article_id in article_map else None,
            "author": article_map[row.article_id].author if row.article_id in article_map else None,
            "published_at": article_map[row.article_id].published_at.isoformat() if row.article_id in article_map and article_map[row.article_id].published_at else None,
            "updated_at": article_map[row.article_id].updated_at.isoformat() if row.article_id in article_map and article_map[row.article_id].updated_at else None,
            "retrieved_at": article_map[row.article_id].retrieved_at.isoformat() if row.article_id in article_map else None,
            "feed_summary_only": article_map[row.article_id].feed_summary if row.article_id in article_map else None,
            "extraction_method": article_map[row.article_id].extraction_method if row.article_id in article_map else None,
            "syndication_group": article_map[row.article_id].syndication_group if row.article_id in article_map else None,
            "source_type": source_map[article_map[row.article_id].source_id].source_type if row.article_id in article_map and article_map[row.article_id].source_id in source_map else None,
            "source_authority": source_map[article_map[row.article_id].source_id].authority_level if row.article_id in article_map and article_map[row.article_id].source_id in source_map else None,
        } for row in evidence],
        "correction_history": [{
            "created_at": row.created_at.isoformat(),
            "previous_headline": row.previous_headline,
            "revised_headline": row.revised_headline,
            "previous_summary": row.previous_summary,
            "revised_summary": row.revised_summary,
            "reason": row.reason,
            "corrected_by": row.corrected_by,
        } for row in corrections],
        "editorial_decisions": [{
            "created_at": row.created_at.isoformat(),
            "decision": row.decision,
            "editor_name": row.editor_name,
            "reason": row.reason,
        } for row in decisions],
    }


class StoryVerify(BaseModel):
    status: str


@app.post("/api/stories/{story_id}/verify", dependencies=[Depends(require_operator)])
def verify_story(story_id: str, payload: StoryVerify, db: Session = Depends(get_db)):
    allowed = {"unverified", "developing", "corroborated", "confirmed_by_primary_evidence", "disputed"}
    if payload.status not in allowed:
        raise HTTPException(422, "Use the correction endpoint to record a correction")
    story = db.query(Story).filter(Story.id == story_id).first()
    if not story:
        raise HTTPException(404, "Story not found")
    evidence_rows = db.query(Evidence).filter(Evidence.story_id == story_id).all()
    article_ids = {item.article_id for item in evidence_rows if item.article_id}
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    articles_by_id = {article.id: article for article in articles}
    source_ids = {article.source_id for article in articles if article.source_id}
    sources = db.query(Source).filter(Source.id.in_(source_ids)).all() if source_ids else []
    sources_by_id = {source.id: source for source in sources}

    if payload.status in {"corroborated", "confirmed_by_primary_evidence"} and has_contradictory_evidence(evidence_rows):
        raise HTTPException(
            409,
            "Verification is blocked while contradictory evidence remains unresolved.",
        )

    if payload.status == "corroborated":
        independent_groups = independent_article_groups(evidence_rows, articles_by_id)
        if len(independent_groups) < 2:
            raise HTTPException(
                409,
                "Corroboration requires at least two independent full-article source groups. "
                "Syndicated copies and feed-summary-only records do not count.",
            )
    if payload.status == "confirmed_by_primary_evidence":
        if not has_primary_source_evidence(evidence_rows, articles_by_id, sources_by_id):
            raise HTTPException(
                409,
                "Primary confirmation requires full-article evidence from a registered primary source.",
            )
    story.verification_status = payload.status
    story.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"updated": True, "verification_status": story.verification_status,
            "evidence_records": len(evidence_rows)}








class BreakingNewsOverrideCreate(BaseModel):
    headline: str = Field(min_length=8, max_length=1000)
    reason: str = Field(min_length=8, max_length=4000)
    editor_name: str = Field(min_length=2, max_length=180)


@app.post("/api/occurrences/{occurrence_id}/breaking-news", dependencies=[Depends(require_operator)])
def activate_breaking_news_override(
    occurrence_id: str,
    payload: BreakingNewsOverrideCreate,
    db: Session = Depends(get_db),
):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    if occurrence.status == "completed":
        raise HTTPException(409, "A completed and archived programme cannot be re-prioritised.")
    occurrence.breaking_news_override = True
    occurrence.breaking_news_headline = payload.headline.strip()
    occurrence.breaking_news_reason = payload.reason.strip()
    occurrence.breaking_news_by = payload.editor_name.strip()
    occurrence.breaking_news_at = datetime.now(timezone.utc)
    assigned = assign_occurrence_desks(db, occurrence)
    db.flush()
    db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id
    ).update(
        {ResearchAssignment.priority: "high"},
        synchronize_session=False,
    )
    now = datetime.now(timezone.utc)
    urgent_task = db.query(ResearchTask).filter(
        ResearchTask.occurrence_id == occurrence_id,
        ResearchTask.stage == "BREAKING_NEWS_OVERRIDE",
    ).first()
    if urgent_task is None:
        db.add(ResearchTask(
            occurrence_id=occurrence_id,
            stage="BREAKING_NEWS_OVERRIDE",
            scheduled_at=now,
            status="queued",
        ))
    else:
        urgent_task.scheduled_at = now
        urgent_task.status = "queued"
        urgent_task.attempts = 0
        urgent_task.started_at = None
        urgent_task.completed_at = None
        urgent_task.last_error = None
    db.commit()
    active_assignments = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id,
        ResearchAssignment.priority == "high",
    ).count()
    return {
        "updated": True,
        "occurrence_id": occurrence.id,
        "breaking_news_override": True,
        "headline": occurrence.breaking_news_headline,
        "desks_created": assigned,
        "high_priority_desks": active_assignments,
    }


class ArchiveConfirmation(BaseModel):
    archived_by: str = Field(min_length=2, max_length=180)
    notes: str = Field(default="", max_length=4000)


@app.get("/api/archives", dependencies=[Depends(require_operator)])
def list_programme_archives(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = db.query(ProgrammeArchive).order_by(
        ProgrammeArchive.archived_at.desc()
    ).limit(limit).all()
    output = []
    for row in rows:
        snapshot = row.archive_snapshot or {}
        programme = snapshot.get("programme") or {}
        schedule = snapshot.get("schedule") or {}
        rundown = snapshot.get("rundown") or {}
        output.append({
            "id": row.id,
            "occurrence_id": row.occurrence_id,
            "programme": programme.get("name") or "Archived programme",
            "start_at": programme.get("start_at"),
            "end_at": programme.get("end_at"),
            "archived_by": row.archived_by,
            "notes": row.notes,
            "archived_at": row.archived_at.isoformat(),
            "duration_minutes": schedule.get("duration_minutes"),
            "rundown_status": rundown.get("status"),
            "snapshot_counts": {
                "articles": len(snapshot.get("articles") or []),
                "stories": len(snapshot.get("stories") or []),
                "evidence": len(snapshot.get("evidence") or []),
                "visual_assets": len(snapshot.get("visual_assets") or []),
                "research_briefs": len(snapshot.get("research_briefs") or []),
                "rundown_segments": len(rundown.get("segments") or []),
                "corrections": len(snapshot.get("corrections") or []),
            },
        })
    return output


@app.get("/api/archives/{archive_id}", dependencies=[Depends(require_operator)])
def get_programme_archive(archive_id: str, db: Session = Depends(get_db)):
    row = db.query(ProgrammeArchive).filter(ProgrammeArchive.id == archive_id).first()
    if not row:
        raise HTTPException(404, "Programme archive not found")
    return {
        "id": row.id,
        "occurrence_id": row.occurrence_id,
        "archived_by": row.archived_by,
        "notes": row.notes,
        "archived_at": row.archived_at.isoformat(),
        "snapshot": row.archive_snapshot,
    }


@app.post("/api/occurrences/{occurrence_id}/archive", dependencies=[Depends(require_operator)])
def archive_programme_occurrence(
    occurrence_id: str,
    payload: ArchiveConfirmation,
    db: Session = Depends(get_db),
):
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    existing = db.query(ProgrammeArchive).filter(
        ProgrammeArchive.occurrence_id == occurrence_id
    ).first()
    if existing:
        return {
            "archived": True, "existing": True,
            "archive_id": existing.id, "archived_at": existing.archived_at.isoformat(),
        }
    if occurrence.status != "awaiting_archive_confirmation":
        raise HTTPException(
            409,
            "The programme can only be archived after its after-broadcast checkpoint "
            "has placed it in awaiting_archive_confirmation.",
        )

    slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == occurrence.slot_id).first()
    programme = db.query(Programme).filter(Programme.id == slot.programme_id).first() if slot else None
    rundown = db.query(Rundown).filter(Rundown.occurrence_id == occurrence_id).first()
    segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).order_by(RundownSegment.position).all() if rundown else []
    assignments = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id
    ).all()
    assignment_ids = [row.id for row in assignments]
    findings = db.query(ResearchFinding).filter(
        ResearchFinding.assignment_id.in_(assignment_ids)
    ).all() if assignment_ids else []

    article_ids = {row.article_id for row in findings}
    evidence_rows = []
    story_ids = set()
    if programme:
        story_ids.update(row.id for row in db.query(Story).filter(
            Story.programme_id == programme.id
        ).all())
    if article_ids:
        evidence_rows = db.query(Evidence).filter(Evidence.article_id.in_(article_ids)).all()
        story_ids.update(row.story_id for row in evidence_rows)
    stories = db.query(Story).filter(Story.id.in_(story_ids)).all() if story_ids else []
    article_ids.update(row.article_id for row in evidence_rows if row.article_id)
    for story_id in story_ids:
        evidence_rows.extend(db.query(Evidence).filter(Evidence.story_id == story_id).all())
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    correction_rows = db.query(StoryCorrection).filter(
        StoryCorrection.story_id.in_(story_ids)
    ).all() if story_ids else []
    decision_rows = db.query(EditorialDecision).filter(
        EditorialDecision.story_id.in_(story_ids)
    ).all() if story_ids else []
    visual_rows = db.query(VisualAsset).filter(
        VisualAsset.story_id.in_(story_ids)
    ).all() if story_ids else []
    briefs = db.query(ResearchBrief).filter(
        ResearchBrief.occurrence_id == occurrence_id
    ).all()

    snapshot = {
        "programme": {
            "id": programme.id if programme else None,
            "slug": programme.slug if programme else None,
            "name": programme.name if programme else "Unknown programme",
            "timezone": occurrence.timezone_name,
            "start_at": occurrence.start_at.isoformat(),
            "end_at": occurrence.end_at.isoformat(),
            "breaking_news_override": occurrence.breaking_news_override,
            "breaking_news_headline": occurrence.breaking_news_headline,
            "breaking_news_reason": occurrence.breaking_news_reason,
            "breaking_news_by": occurrence.breaking_news_by,
            "breaking_news_at": occurrence.breaking_news_at.isoformat() if occurrence.breaking_news_at else None,
        },
        "schedule": {
            "weekday": slot.weekday if slot else None,
            "start_time": slot.start_time.isoformat() if slot else None,
            "duration_minutes": slot.duration_minutes if slot else None,
            "presenter": slot.presenter if slot else None,
            "format_notes": slot.format_notes if slot else "",
        },
        "research_tasks": [{
            "stage": row.stage, "status": row.status,
            "scheduled_at": row.scheduled_at.isoformat(),
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
            "attempts": row.attempts, "last_error": row.last_error,
        } for row in db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == occurrence_id
        ).all()],
        "assignments": [{
            "desk_slug": row.desk_slug, "priority": row.priority,
            "instructions": row.instructions, "due_at": row.due_at.isoformat(),
            "status": row.status,
        } for row in assignments],
        "findings": [{
            "article_id": row.article_id, "desk_slug": row.desk_slug,
            "relevance_score": row.relevance_score,
            "matched_terms": row.matched_terms, "disposition": row.disposition,
        } for row in findings],
        "articles": [{
            "id": row.id, "title": row.title, "publisher": row.publisher,
            "author": row.author, "canonical_url": row.canonical_url,
            "original_url": row.original_url,
            "published_at": row.published_at.isoformat() if row.published_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "retrieved_at": row.retrieved_at.isoformat(), "feed_summary_only": row.feed_summary,
            "extraction_method": row.extraction_method, "full_text": row.text,
            "content_hash": row.content_hash, "syndication_group": row.syndication_group,
        } for row in articles],
        "stories": [{
            "id": row.id, "headline": row.headline, "summary": row.summary,
            "category": row.category, "location": row.location,
            "event_at": row.event_at.isoformat() if row.event_at else None,
            "verification_status": row.verification_status,
            "editorial_status": row.editorial_status,
            "requires_editorial_review": row.requires_editorial_review,
        } for row in stories],
        "evidence": [{
            "story_id": row.story_id, "article_id": row.article_id,
            "claim_text": row.claim_text, "evidence_excerpt": row.evidence_excerpt,
            "source_url": row.source_url, "evidence_role": row.evidence_role,
            "independent_source_key": row.independent_source_key,
        } for row in evidence_rows],
        "corrections": [{
            "story_id": row.story_id, "previous_headline": row.previous_headline,
            "revised_headline": row.revised_headline, "previous_summary": row.previous_summary,
            "revised_summary": row.revised_summary, "reason": row.reason,
            "corrected_by": row.corrected_by, "created_at": row.created_at.isoformat(),
        } for row in correction_rows],
        "editorial_decisions": [{
            "story_id": row.story_id, "decision": row.decision,
            "editor_name": row.editor_name, "reason": row.reason,
            "created_at": row.created_at.isoformat(),
        } for row in decision_rows],
        "visual_assets": [{
            "id": row.id, "story_id": row.story_id, "media_type": row.media_type,
            "source_url": row.source_url, "source_page_url": row.source_page_url,
            "creator": row.creator, "description": row.description,
            "relevance": row.relevance, "licence_status": row.licence_status,
            "license_url": row.license_url,
            "attribution_requirements": row.attribution_requirements,
            "reuse_approved": row.reuse_approved, "illustrative_only": row.illustrative_only,
            "published_at": row.published_at.isoformat() if row.published_at else None,
            "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at else None,
        } for row in visual_rows],
        "research_briefs": [{
            "desk_slug": row.desk_slug, "status": row.status,
            "model_name": row.model_name, "summary": row.summary,
            "key_points": row.key_points, "open_questions": row.open_questions,
            "conflicts": row.conflicts, "source_article_ids": row.source_article_ids,
        } for row in briefs],
        "rundown": {
            "status": rundown.status if rundown else None,
            "target_duration_minutes": rundown.target_duration_minutes if rundown else None,
            "shortage_minutes": rundown.shortage_minutes if rundown else None,
            "segments": [{
                "position": row.position, "title": row.title,
                "duration_minutes": row.duration_minutes, "narration": row.narration,
                "target_narration_words": row.target_narration_words,
                "speaking_rate_wpm": row.speaking_rate_wpm,
                "facts": row.facts, "evidence_refs": row.evidence_refs,
                "visual_cues": row.visual_cues,
                "transition_instructions": row.transition_instructions,
                "editorial_status": row.editorial_status,
            } for row in segments],
        },
    }
    archive = ProgrammeArchive(
        occurrence_id=occurrence_id,
        archived_by=payload.archived_by,
        notes=payload.notes,
        archive_snapshot=snapshot,
    )
    db.add(archive)
    occurrence.status = "completed"
    db.commit()
    return {
        "archived": True, "existing": False,
        "archive_id": archive.id, "archived_at": archive.archived_at.isoformat(),
        "snapshot_counts": {
            "articles": len(articles), "stories": len(stories),
            "evidence": len(evidence_rows), "visual_assets": len(visual_rows),
            "research_briefs": len(briefs), "rundown_segments": len(segments),
        },
    }


class EditorialDecisionCreate(BaseModel):
    decision: str = Field(pattern="^(approve|reject|hold)$")
    editor_name: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=8, max_length=4000)


@app.post("/api/stories/{story_id}/editorial-decision", dependencies=[Depends(require_operator)])
def record_editorial_decision(
    story_id: str,
    payload: EditorialDecisionCreate,
    db: Session = Depends(get_db),
):
    story = db.query(Story).filter(Story.id == story_id).first()
    if not story:
        raise HTTPException(404, "Story not found")

    evidence_rows = db.query(Evidence).filter(Evidence.story_id == story_id).all()
    article_ids = {item.article_id for item in evidence_rows if item.article_id}
    articles = db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    articles_by_id = {article.id: article for article in articles}
    source_ids = {article.source_id for article in articles if article.source_id}
    sources = db.query(Source).filter(Source.id.in_(source_ids)).all() if source_ids else []
    sources_by_id = {source.id: source for source in sources}

    if payload.decision == "approve" and not approval_allowed(
        story.verification_status, evidence_rows, articles_by_id, sources_by_id
    ):
        raise HTTPException(
            409,
            "Approval is blocked. The story must first be corroborated by two independent "
            "full-article source groups or confirmed by full-article evidence from a registered primary source.",
        )

    decision = EditorialDecision(
        story_id=story.id,
        decision=payload.decision,
        editor_name=payload.editor_name,
        reason=payload.reason,
    )
    db.add(decision)
    if payload.decision == "approve":
        story.editorial_status = "approved"
        story.requires_editorial_review = False
    elif payload.decision == "reject":
        story.editorial_status = "rejected"
        story.requires_editorial_review = True
    else:
        story.editorial_status = "on_hold"
        story.requires_editorial_review = True
    story.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "recorded": True,
        "decision_id": decision.id,
        "decision": decision.decision,
        "editorial_status": story.editorial_status,
        "requires_editorial_review": story.requires_editorial_review,
    }


class StoryCorrectionCreate(BaseModel):
    revised_headline: str = Field(min_length=8, max_length=1000)
    revised_summary: str = ""
    reason: str = Field(min_length=8, max_length=4000)
    corrected_by: str = "editorial"


@app.post("/api/stories/{story_id}/corrections", dependencies=[Depends(require_operator)])
def correct_story(story_id: str, payload: StoryCorrectionCreate, db: Session = Depends(get_db)):
    story = db.query(Story).filter(Story.id == story_id).first()
    if not story:
        raise HTTPException(404, "Story not found")
    correction = StoryCorrection(
        story_id=story.id,
        previous_headline=story.headline,
        revised_headline=payload.revised_headline,
        previous_summary=story.summary,
        revised_summary=payload.revised_summary,
        reason=payload.reason,
        corrected_by=payload.corrected_by,
    )
    db.add(correction)
    story.headline = payload.revised_headline
    story.summary = payload.revised_summary
    story.verification_status = "corrected"
    story.editorial_status = "needs_review"
    story.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"correction_recorded": True, "correction_id": correction.id,
            "verification_status": story.verification_status}


class VisualAssetCreate(BaseModel):
    story_id: str | None = None
    media_type: str = "image"
    source_url: str = Field(min_length=8, max_length=1500)
    creator: str | None = None
    location: str | None = None
    source_page_url: str | None = None
    license_url: str | None = None
    uploaded_at: datetime | None = None
    published_at: datetime | None = None
    description: str = ""
    relevance: str = ""
    licence_status: str = "unknown"
    attribution_requirements: str = ""
    reuse_approved: bool = False
    illustrative_only: bool = True


@app.post("/api/visual-assets", dependencies=[Depends(require_operator)])
def create_visual_asset(payload: VisualAssetCreate, db: Session = Depends(get_db)):
    if payload.reuse_approved:
        raise HTTPException(
            409,
            "New media candidates cannot be pre-cleared. Save the candidate, then use the explicit editorial rights-review workflow.",
        )
    if payload.story_id and not db.query(Story).filter(Story.id == payload.story_id).first():
        raise HTTPException(404, "Story not found")
    asset = VisualAsset(**payload.model_dump())
    db.add(asset)
    db.commit()
    return {"id": asset.id, "reuse_approved": asset.reuse_approved,
            "licence_status": asset.licence_status}


class VisualAssetUpdate(BaseModel):
    story_id: str | None = None
    creator: str | None = None
    location: str | None = None
    published_at: datetime | None = None
    description: str | None = None
    relevance: str | None = None
    source_page_url: str | None = None
    license_url: str | None = None
    licence_status: str | None = None
    attribution_requirements: str | None = None
    reuse_approved: bool | None = None
    illustrative_only: bool | None = None
    reviewed_by: str | None = Field(default=None, min_length=2, max_length=180)
    review_note: str | None = Field(default=None, min_length=10, max_length=2000)


class VisualAssetReviewRequest(BaseModel):
    decision: str = Field(default="approve", pattern=r"^(approve|reject)$")
    reviewer_name: str = Field(min_length=2, max_length=180)
    source_page_checked: bool = False
    licence_checked: bool = False
    attribution_checked: bool = False
    event_relevance_checked: bool = False
    event_date_checked_or_unavailable: bool = False
    notes: str = Field(min_length=8, max_length=3000)


@app.get("/api/visual-assets/{asset_id}/rights-history", dependencies=[Depends(require_operator)])
def list_visual_asset_rights_history(asset_id: str, db: Session = Depends(get_db)):
    if not db.query(VisualAsset).filter(VisualAsset.id == asset_id).first():
        raise HTTPException(404, "Visual asset not found")
    rows = (
        db.query(VisualAssetRightsReview)
        .filter(VisualAssetRightsReview.visual_asset_id == asset_id)
        .order_by(VisualAssetRightsReview.created_at.desc())
        .all()
    )
    return [{
        "id": row.id,
        "reviewer": row.reviewer,
        "decision": row.decision,
        "licence_status": row.licence_status,
        "source_page_url": row.source_page_url,
        "license_url": row.license_url,
        "attribution_requirements": row.attribution_requirements,
        "illustrative_only": row.illustrative_only,
        "review_note": row.review_note,
        "source_page_checked": row.source_page_checked,
        "licence_checked": row.licence_checked,
        "attribution_checked": row.attribution_checked,
        "event_relevance_checked": row.event_relevance_checked,
        "event_date_checked_or_unavailable": row.event_date_checked_or_unavailable,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@app.post("/api/visual-assets/{asset_id}/review", dependencies=[Depends(require_operator)])
def review_visual_asset(
    asset_id: str,
    payload: VisualAssetReviewRequest,
    db: Session = Depends(get_db),
):
    asset = db.query(VisualAsset).filter(VisualAsset.id == asset_id).first()
    if not asset:
        raise HTTPException(404, "Visual asset not found")
    checks = {
        "source_page_checked": payload.source_page_checked,
        "licence_checked": payload.licence_checked,
        "attribution_checked": payload.attribution_checked,
        "event_relevance_checked": payload.event_relevance_checked,
        "event_date_checked_or_unavailable": payload.event_date_checked_or_unavailable,
    }
    if payload.decision == "approve":
        try:
            validate_visual_clearance(asset, checks)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        asset.reuse_approved = True
        decision = "cleared"
    else:
        asset.reuse_approved = False
        decision = "rejected"
    review_id = str(uuid4())
    db.add(VisualAssetRightsReview(
        id=review_id,
        visual_asset_id=asset.id,
        reviewer=payload.reviewer_name.strip(),
        decision=decision,
        licence_status=asset.licence_status,
        source_page_url=asset.source_page_url,
        license_url=asset.license_url,
        attribution_requirements=asset.attribution_requirements or "",
        illustrative_only=bool(asset.illustrative_only),
        review_note=payload.notes.strip(),
        **checks,
    ))
    db.commit()
    return {
        "review_id": review_id,
        "asset_id": asset.id,
        "decision": decision,
        "reuse_approved": asset.reuse_approved,
        "illustrative_only": asset.illustrative_only,
        "message": (
            "Reuse rights reviewed. Illustrative media remains labelled illustrative."
            if asset.reuse_approved and asset.illustrative_only
            else "Review recorded; no automatic event-authenticity claim is made."
        ),
    }


@app.patch("/api/visual-assets/{asset_id}", dependencies=[Depends(require_operator)])
def update_visual_asset(asset_id: str, payload: VisualAssetUpdate, db: Session = Depends(get_db)):
    asset = db.query(VisualAsset).filter(VisualAsset.id == asset_id).first()
    if not asset:
        raise HTTPException(404, "Visual asset not found")
    updates = payload.model_dump(exclude_unset=True)
    reviewer = updates.pop("reviewed_by", None)
    review_note = updates.pop("review_note", None)
    if updates.get("story_id") and not db.query(Story).filter(Story.id == updates["story_id"]).first():
        raise HTTPException(404, "Story not found")
    if updates.get("reuse_approved") is True:
        raise HTTPException(
            409,
            "Use the explicit visual review endpoint with named reviewer and all independent rights checks.",
        )
    rights_metadata_changed = any(
        key in updates
        for key in ("licence_status", "source_page_url", "license_url", "attribution_requirements", "creator")
    )
    revoking_clearance = bool(asset.reuse_approved and (
        rights_metadata_changed or updates.get("reuse_approved") is False
    ))
    if revoking_clearance and (not reviewer or not review_note):
        raise HTTPException(422, "Revoking a visual's broadcast clearance requires a named reviewer and written note.")
    if revoking_clearance:
        updates["reuse_approved"] = False
    if updates.get("illustrative_only") is False:
        creator = updates.get("creator", asset.creator)
        location = updates.get("location", asset.location)
        published_at = updates.get("published_at", asset.published_at)
        source_page = updates.get("source_page_url", asset.source_page_url)
        if not (creator and location and published_at and source_page):
            raise HTTPException(409, "Non-illustrative event media requires creator, location, event publication date and source-page provenance")
    for key, value in updates.items():
        setattr(asset, key, value)
    review_event_id = None
    if revoking_clearance:
        review_event_id = str(uuid4())
        db.add(VisualAssetRightsReview(
            id=review_event_id,
            visual_asset_id=asset.id,
            reviewer=reviewer,
            decision="revoked",
            licence_status=asset.licence_status,
            source_page_url=asset.source_page_url,
            license_url=asset.license_url,
            attribution_requirements=asset.attribution_requirements or "",
            illustrative_only=bool(asset.illustrative_only),
            review_note=review_note,
        ))
    db.commit()
    return {
        "updated": True,
        "id": asset.id,
        "reuse_approved": asset.reuse_approved,
        "illustrative_only": asset.illustrative_only,
        "licence_status": asset.licence_status,
        "rights_review_event_id": review_event_id,
        "reviewed_by": reviewer if revoking_clearance else None,
    }


class ObservationCreate(BaseModel):
    source_id: str
    metric_name: str = Field(min_length=2, max_length=240)
    value_text: str = Field(min_length=1, max_length=4000)
    unit: str | None = None
    reference_period: str | None = None
    source_url: str = Field(min_length=8, max_length=1500)
    published_at: datetime | None = None
    freshness_window_minutes: int = Field(default=1440, ge=1, le=525600)
    reported_delay_minutes: int = Field(default=0, ge=0, le=525600)


class ObservationReviewRequest(BaseModel):
    decision: str = Field(pattern=r"^(verify|reject)$")
    reviewer_name: str = Field(min_length=2, max_length=180)
    source_page_checked: bool = False
    metric_label_checked: bool = False
    unit_checked: bool = False
    reference_period_checked: bool = False
    corroborating_source_checked: bool = False
    corroborating_observation_id: str | None = None
    review_note: str = Field(min_length=10, max_length=3000)


def _normalized_observation_value(value: str) -> str:
    return str(value or "").replace(",", "").replace(" ", "").strip()


def _normalized_host(url: str | None) -> str:
    host = (urlsplit(url or "").hostname or "").lower().strip(".")
    return host[4:] if host.startswith("www.") else host


def _observation_url_matches_source(observation: SourceObservation, source: Source) -> bool:
    registered_host = _normalized_host(source.url)
    page_host = _normalized_host(observation.source_url)
    if not registered_host or not page_host:
        return False
    return page_host == registered_host or page_host.endswith("." + registered_host)


@app.get("/api/observation-feeds", dependencies=[Depends(require_operator)])
def list_observation_feeds(db: Session = Depends(get_db)):
    rows = (
        db.query(SourceObservationFeedState, Source)
        .join(Source, Source.id == SourceObservationFeedState.source_id)
        .order_by(
            case((SourceObservationFeedState.last_attempted_at.is_(None), 1), else_=0),
            SourceObservationFeedState.last_attempted_at.desc(),
            SourceObservationFeedState.feed_key,
        )
        .all()
    )
    now = datetime.now(timezone.utc)
    output = []

    def as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    for feed, source in rows:
        last_attempt = as_utc(feed.last_attempted_at)
        last_success = as_utc(feed.last_success_at)
        interval_minutes = max(15, int(feed.poll_interval_minutes or 60))
        next_poll = last_attempt + timedelta(minutes=interval_minutes) if last_attempt else None
        output.append({
            "id": feed.id,
            "source_id": feed.source_id,
            "source": source.name,
            "source_authority": source.authority_level,
            "source_type": source.source_type,
            "feed_key": feed.feed_key,
            "source_url": feed.source_url,
            "poll_interval_minutes": interval_minutes,
            "last_attempted_at": last_attempt.isoformat() if last_attempt else None,
            "last_success_at": last_success.isoformat() if last_success else None,
            "last_source_date": feed.last_source_date.isoformat() if feed.last_source_date else None,
            "records_received": int(feed.last_records_received or 0),
            "observations_inserted": int(feed.last_observations_inserted or 0),
            "last_error": feed.last_error,
            "next_poll_at": next_poll.isoformat() if next_poll else None,
            "poll_due": bool(next_poll is None or next_poll <= now),
            "status": "failed" if feed.last_error else (
                "success" if last_success else "not_yet_succeeded"
            ),
        })
    return output


@app.get("/api/observations", dependencies=[Depends(require_operator)])
def list_observations(limit: int = Query(default=250, ge=1, le=500), db: Session = Depends(get_db)):
    # Fetch source metadata in the same query. The review queue can contain
    # hundreds of observations; avoid one additional database round-trip per row.
    rows = (
        db.query(SourceObservation, Source)
        .join(Source, Source.id == SourceObservation.source_id)
        .order_by(SourceObservation.retrieved_at.desc())
        .limit(limit)
        .all()
    )
    observation_ids = [row.id for row, _ in rows]
    review_summary = {}
    if observation_ids:
        review_rows = (
            db.query(SourceObservationReview)
            .filter(SourceObservationReview.observation_id.in_(observation_ids))
            .order_by(SourceObservationReview.created_at.desc(), SourceObservationReview.id.desc())
            .all()
        )
        review_summary = latest_observation_review_summary(review_rows)

    output = []
    for row, source in rows:
        freshness = classify_freshness(
            row.published_at, row.freshness_window_minutes, row.reported_delay_minutes
        )
        if row.freshness_classification != freshness["classification"]:
            row.freshness_classification = freshness["classification"]
        audit = review_summary.get(row.id, {})
        latest = audit.get("latest_review")
        output.append({
            "id": row.id,
            "source_id": row.source_id,
            "source_authority": source.authority_level if source else "unknown",
            "source_type": source.source_type if source else "unknown",
            "is_primary_source": bool(source and (
                source.authority_level in {"primary","regulator"}
                or source.source_type in {"primary_institution","regulator"}
            )),
            "source_url_matches_registered_source": bool(
                source and _observation_url_matches_source(row, source)
            ),
            "publisher_host": _normalized_host(row.source_url),
            "metric_name": row.metric_name,
            "value": row.value_text,
            "unit": row.unit,
            "reference_period": row.reference_period,
            "source": source.name if source else "Unknown source",
            "source_url": row.source_url,
            "publication_timestamp": row.published_at.isoformat() if row.published_at else None,
            "publication_timestamp_precision": row.publication_timestamp_precision or "timestamp",
            "ingestion_method": row.ingestion_method or "unknown",
            "retrieval_timestamp": row.retrieved_at.isoformat(),
            "verification_timestamp": row.verified_at.isoformat() if row.verified_at else None,
            "review_status": (
                "verified" if row.verified_at else
                "review_recorded_not_verified" if latest else
                "awaiting_editorial_verification"
            ),
            "latest_review_decision": latest.decision if latest else None,
            "latest_reviewer": latest.reviewer_name if latest else None,
            "latest_review_note": latest.review_note if latest else None,
            "latest_review_timestamp": latest.created_at.isoformat() if latest and latest.created_at else None,
            "review_history_count": int(audit.get("review_count", 0)),
            "freshness_window_minutes": row.freshness_window_minutes,
            "reported_delay_minutes": row.reported_delay_minutes,
            "freshness_classification": row.freshness_classification,
            "freshness": freshness,
        })
    db.commit()
    return output

@app.post("/api/observations", dependencies=[Depends(require_operator)])
def create_observation(payload: ObservationCreate, db: Session = Depends(get_db)):
    source = db.query(Source).filter(Source.id == payload.source_id).first()
    if not source:
        raise HTTPException(404, "Source not found")
    retrieved_at = datetime.now(timezone.utc)
    freshness = classify_freshness(
        payload.published_at, payload.freshness_window_minutes, payload.reported_delay_minutes,
        now=retrieved_at,
    )
    row = SourceObservation(
        **payload.model_dump(),
        ingestion_method="editorial_entry",
        retrieved_at=retrieved_at,
        freshness_classification=freshness["classification"],
    )
    db.add(row)
    db.commit()
    return {
        "id": row.id,
        "freshness_classification": row.freshness_classification,
        "freshness": freshness,
        "publication_timestamp_precision": row.publication_timestamp_precision or "timestamp",
        "ingestion_method": row.ingestion_method or "unknown",
        "review_status": "awaiting_editorial_verification",
        "is_live": False,
    }


@app.post("/api/observations/{observation_id}/review", dependencies=[Depends(require_operator)])
def review_observation(
    observation_id: str,
    payload: ObservationReviewRequest,
    db: Session = Depends(get_db),
):
    row = db.query(SourceObservation).filter(SourceObservation.id == observation_id).first()
    if not row:
        raise HTTPException(404, "Observation not found")
    source = db.query(Source).filter(Source.id == row.source_id).first()
    if not source:
        raise HTTPException(409, "The observation's registered source no longer exists.")

    corroborating_id = None
    if payload.decision == "verify":
        normalized_value = _normalized_observation_value(row.value_text)
        if not normalized_value or not re.fullmatch(r"-?\d+(?:\.\d+)?", normalized_value):
            raise HTTPException(409, "Only an explicitly numeric observation can be verified.")
        if not row.unit or not row.unit.strip():
            raise HTTPException(409, "A unit is required before a structured observation can be verified.")
        if not row.reference_period or not row.reference_period.strip():
            raise HTTPException(409, "A reference period is required before a structured observation can be verified.")
        required_checks = {
            "source_page_checked": payload.source_page_checked,
            "metric_label_checked": payload.metric_label_checked,
            "unit_checked": payload.unit_checked,
            "reference_period_checked": payload.reference_period_checked,
        }
        missing = [name for name, checked in required_checks.items() if not checked]
        if missing:
            raise HTTPException(
                422,
                "Verification requires a human check of the source page, metric label, unit and reference period.",
            )
        if not _observation_url_matches_source(row, source):
            raise HTTPException(409, "The observation URL does not match the registered source domain.")
        is_primary = (
            source.authority_level in {"primary","regulator"}
            or source.source_type in {"primary_institution","regulator"}
        )
        if not is_primary:
            if not payload.corroborating_observation_id:
                raise HTTPException(
                    409,
                    "A secondary-source observation requires a matching observation from a different registered source.",
                )
            if not payload.corroborating_source_checked:
                raise HTTPException(
                    422,
                    "The corroborating source page and its matching metric, value, unit and period must also be checked.",
                )
            corroborating = db.query(SourceObservation).filter(
                SourceObservation.id == payload.corroborating_observation_id
            ).first()
            if not corroborating or corroborating.id == row.id:
                raise HTTPException(404, "Corroborating observation not found.")
            corroborating_value = _normalized_observation_value(corroborating.value_text)
            if (
                not corroborating_value
                or not re.fullmatch(r"-?\d+(?:\.\d+)?", corroborating_value)
                or not corroborating.unit
                or not corroborating.unit.strip()
                or not corroborating.reference_period
                or not corroborating.reference_period.strip()
            ):
                raise HTTPException(409, "The corroborating observation must also include a numeric value, unit and reference period.")
            corroborating_source = db.query(Source).filter(
                Source.id == corroborating.source_id
            ).first()
            if not corroborating_source:
                raise HTTPException(409, "The corroborating observation has no registered source.")
            if corroborating.source_id == row.source_id:
                raise HTTPException(409, "Corroboration must come from a different registered source.")
            if not _observation_url_matches_source(corroborating, corroborating_source):
                raise HTTPException(409, "The corroborating URL does not match its registered source domain.")
            if _normalized_host(row.source_url) == _normalized_host(corroborating.source_url):
                raise HTTPException(409, "Corroboration must come from a different publisher domain.")
            if corroborating.metric_name != row.metric_name:
                raise HTTPException(409, "The corroborating observation measures a different indicator.")
            if (corroborating.unit or "").strip().casefold() != (row.unit or "").strip().casefold():
                raise HTTPException(409, "The corroborating observation uses a different unit.")
            if (corroborating.reference_period or "").strip().casefold() != (row.reference_period or "").strip().casefold():
                raise HTTPException(409, "The corroborating observation uses a different reference period.")
            if _normalized_observation_value(corroborating.value_text) != _normalized_observation_value(row.value_text):
                raise HTTPException(409, "The corroborating observation reports a different value.")
            corroborating_id = corroborating.id

        now = datetime.now(timezone.utc)
        row.verified_at = now
    else:
        row.verified_at = None
        # If another observation relied on this record for corroboration,
        # revoke that dependent verification too unless it has a separate
        # independent verification path.
        dependent_reviews = db.query(SourceObservationReview).filter(
            SourceObservationReview.corroborating_observation_id == row.id,
            SourceObservationReview.decision == "verified",
        ).all()
        for dependent_review in dependent_reviews:
            dependent_observation = db.query(SourceObservation).filter(
                SourceObservation.id == dependent_review.observation_id
            ).first()
            if not dependent_observation or not dependent_observation.verified_at:
                continue
            other_support = db.query(SourceObservationReview).filter(
                SourceObservationReview.observation_id == dependent_observation.id,
                SourceObservationReview.decision == "verified",
                SourceObservationReview.corroborating_observation_id != row.id,
            ).first()
            if other_support:
                continue
            dependent_observation.verified_at = None
            db.add(SourceObservationReview(
                id=str(uuid4()),
                observation_id=dependent_observation.id,
                reviewer_name=payload.reviewer_name.strip(),
                decision="rejected",
                source_page_checked=payload.source_page_checked,
                metric_label_checked=payload.metric_label_checked,
                unit_checked=payload.unit_checked,
                reference_period_checked=payload.reference_period_checked,
                corroborating_source_checked=True,
                corroborating_observation_id=row.id,
                review_note=(
                    "Verification revoked because supporting observation " + row.id +
                    " was rejected. " + payload.review_note.strip()
                )[:3000],
            ))

    review = SourceObservationReview(
        id=str(uuid4()),
        observation_id=row.id,
        reviewer_name=payload.reviewer_name.strip(),
        decision="verified" if payload.decision == "verify" else "rejected",
        source_page_checked=payload.source_page_checked,
        metric_label_checked=payload.metric_label_checked,
        unit_checked=payload.unit_checked,
        reference_period_checked=payload.reference_period_checked,
        corroborating_source_checked=payload.corroborating_source_checked,
        corroborating_observation_id=corroborating_id,
        review_note=payload.review_note.strip(),
    )
    if row.verified_at:
        freshness = classify_freshness(
            row.published_at, row.freshness_window_minutes, row.reported_delay_minutes,
            now=row.verified_at,
        )
        row.freshness_classification = freshness["classification"]
    db.add(review)
    db.commit()
    return {
        "reviewed": True,
        "decision": review.decision,
        "observation_id": row.id,
        "verified": row.verified_at is not None,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
        "review_id": review.id,
        "corroborating_observation_id": corroborating_id,
        "freshness_classification": row.freshness_classification,
    }


@app.get("/api/observations/{observation_id}/review-history", dependencies=[Depends(require_operator)])
def observation_review_history(observation_id: str, db: Session = Depends(get_db)):
    if not db.query(SourceObservation).filter(SourceObservation.id == observation_id).first():
        raise HTTPException(404, "Observation not found")
    rows = db.query(SourceObservationReview).filter(
        SourceObservationReview.observation_id == observation_id
    ).order_by(SourceObservationReview.created_at.desc()).all()
    return [{
        "id": row.id,
        "reviewer_name": row.reviewer_name,
        "decision": row.decision,
        "source_page_checked": row.source_page_checked,
        "metric_label_checked": row.metric_label_checked,
        "unit_checked": row.unit_checked,
        "reference_period_checked": row.reference_period_checked,
        "corroborating_source_checked": row.corroborating_source_checked,
        "corroborating_observation_id": row.corroborating_observation_id,
        "review_note": row.review_note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@app.post("/api/visual-research/search", dependencies=[Depends(require_operator)])
async def visual_research_search(
    query: str = Query(min_length=2, max_length=180),
    limit: int = Query(default=8, ge=1, le=12),
    db: Session = Depends(get_db),
):
    try:
        candidates = await search_commons(query, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Wikimedia Commons search failed: {exc}") from exc
    saved = []
    for item in candidates:
        asset = db.query(VisualAsset).filter(VisualAsset.source_url == item["source_url"]).first()
        if asset is None:
            asset = VisualAsset(
                media_type=item["media_type"],
                source_url=item["source_url"],
                source_page_url=item["source_page_url"],
                license_url=item["licence_url"] or None,
                creator=item["creator"],
                uploaded_at=item["file_upload_timestamp"],
                description=item["description"],
                relevance=f"Search query: {query}",
                licence_status=item["licence_status"],
                attribution_requirements=item["attribution_requirements"],
                reuse_approved=False,
                illustrative_only=True,
            )
            db.add(asset)
            db.flush()
        saved.append({"asset_id": asset.id, **item, "reuse_approved": asset.reuse_approved, "licence_status": asset.licence_status, "illustrative_only": asset.illustrative_only})
    db.commit()
    return {
        "provider": "Wikimedia Commons",
        "query": query,
        "candidate_count": len(saved),
        "cleared_for_broadcast": 0,
        "candidates": saved,
        "warning": "Search results are candidates only. Review the file page, event/date relevance, individual licence and attribution before use.",
    }


@app.get("/api/source-health", dependencies=[Depends(require_operator)])
def source_health(db: Session = Depends(get_db)):
    rows = db.query(Source).all()
    sources = []
    for source in rows:
        freshness = classify_source_freshness(
            source.last_success_at,
            max(5, int(source.crawl_interval_minutes or 60)),
        )
        sources.append({
            "id": source.id,
            "name": source.name,
            "url": source.url,
            "status": source.last_status,
            "active": source.active,
            "crawl_interval_minutes": source.crawl_interval_minutes,
            "freshness": freshness["classification"],
            "freshness_age_minutes": freshness["age_minutes"],
            "crawl_due": freshness["due"],
            "outdated": freshness["outdated"],
            "last_checked_at": source.last_checked_at.isoformat() if source.last_checked_at else None,
            "last_success_at": source.last_success_at.isoformat() if source.last_success_at else None,
            "error": source.last_error,
        })
    return {
        "total": len(rows),
        "not_checked": sum(1 for source in rows if source.last_status == "not_checked"),
        "success": sum(1 for source in rows if source.last_status == "success"),
        "failed": sum(1 for source in rows if source.last_status == "failed"),
        "blocked": sum(1 for source in rows if source.last_status == "blocked"),
        "no_items": sum(1 for source in rows if source.last_status == "no_items"),
        "outdated": sum(1 for source in sources if source["outdated"]),
        "due": sum(1 for source in sources if source["crawl_due"]),
        "sources": sources,
    }


@app.get("/api/research-readiness", dependencies=[Depends(require_operator)])
async def research_readiness(db: Session = Depends(get_db)):
    llm = {
        "status": "not_configured" if not OLLAMA_MODEL else "checking",
        "provider": "self-hosted Ollama",
        "configured": bool(OLLAMA_MODEL),
        "model": OLLAMA_MODEL or None,
        "base_url": OLLAMA_BASE_URL if OLLAMA_MODEL else None,
        "reachable": False,
        "model_available": False,
        "ready": False,
        "detail": (
            "Research ingestion and evidence storage work without a model. Set OLLAMA_MODEL and connect a self-hosted Ollama endpoint to enable evidence-cited draft briefs."
            if not OLLAMA_MODEL else
            "Checking the configured self-hosted Ollama endpoint."
        ),
    }
    if OLLAMA_MODEL:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
                response.raise_for_status()
                payload = response.json()
            models = payload.get("models") if isinstance(payload, dict) else None
            if not isinstance(models, list):
                raise ValueError("Ollama /api/tags returned an unexpected response.")
            llm["reachable"] = True
            available_names = {
                str(item.get("name") or item.get("model") or "").strip()
                for item in models if isinstance(item, dict)
            }
            llm["model_available"] = OLLAMA_MODEL in available_names
            llm["ready"] = llm["model_available"]
            if llm["ready"]:
                llm["status"] = "ready"
                llm["detail"] = (
                    f"Self-hosted Ollama is reachable and model '{OLLAMA_MODEL}' is installed. "
                    "Generated briefs remain source-cited drafts and require editorial review."
                )
            else:
                llm["status"] = "model_missing"
                llm["detail"] = (
                    f"Ollama is reachable, but model '{OLLAMA_MODEL}' is not installed. "
                    "Pull the configured model on the Ollama host, then refresh this status."
                )
        except httpx.HTTPError:
            llm["status"] = "endpoint_unreachable"
            llm["detail"] = (
                f"Ollama is configured for model '{OLLAMA_MODEL}', but the local inference endpoint "
                "is not reachable. Check the host, network and Ollama service."
            )
        except (ValueError, TypeError):
            llm["status"] = "invalid_endpoint_response"
            llm["detail"] = "The Ollama endpoint responded, but its model-list response was invalid."

    return {
        "scheduler_enabled": ENABLE_SCHEDULER,
        "llm": llm,
        "crawler": {
            "primary": "RSS/Atom + HTTP/Trafilatura",
            "browser_fallback": "Crawl4AI, then Playwright",
            "paid_crawling_api_required": False,
        },
        "editorial_rule": "No story is treated as verified merely because multiple publishers repeat it.",
    }