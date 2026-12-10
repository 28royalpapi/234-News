from __future__ import annotations

import logging
from uuid import uuid4
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError

from app.config import NEWSROOM_TZ, REDIS_URL, SCHEDULER_INTERVAL_SECONDS
from app.db import SessionLocal
from app.models import ProgrammeOccurrence, ProgrammeSlot, ResearchTask
from app.services.ingestion import run_ingestion
from app.services.director import assign_occurrence_desks
from app.services.rundown import generate_draft_rundown
from app.services.research import refresh_occurrence_research

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone=NEWSROOM_TZ)
STAGES = [
    ("T_MINUS_24H", timedelta(hours=24)),
    ("T_MINUS_6H", timedelta(hours=6)),
    ("T_MINUS_2H", timedelta(hours=2)),
    ("T_MINUS_30M", timedelta(minutes=30)),
    ("ON_AIR", timedelta(0)),
]


def _require_ingestion_progress(result: dict) -> None:
    """Raise on total collection failure so the durable task enters retry handling.

    Partial failures remain visible in CrawlEvent/Source status while successful
    publishers are retained; a full outage is not silently marked as completed.
    """
    attempted = int(result.get("sources_attempted", 0))
    rows = result.get("results", [])
    if attempted == 0:
        raise RuntimeError("Research collection found no active sources to process")
    if not rows or all(row.get("status") == "failed" for row in rows):
        raise RuntimeError("All attempted source collections failed; scheduled task must retry")


def sync_upcoming_occurrences(db, horizon_days: int = 8) -> int:
    now_local = datetime.now(NEWSROOM_TZ)
    created = 0
    slots = db.query(ProgrammeSlot).filter(ProgrammeSlot.active.is_(True)).all()
    for offset in range(horizon_days):
        day = (now_local.date() + timedelta(days=offset))
        for slot in slots:
            if slot.weekday != day.weekday():
                continue
            start_local = datetime.combine(day, slot.start_time, NEWSROOM_TZ)
            end_local = start_local + timedelta(minutes=slot.duration_minutes)
            if end_local < now_local:
                continue
            start_utc = start_local.astimezone(timezone.utc)
            end_utc = end_local.astimezone(timezone.utc)
            occurrence = (
                db.query(ProgrammeOccurrence)
                .filter(
                    ProgrammeOccurrence.slot_id == slot.id,
                    ProgrammeOccurrence.start_at == start_utc,
                )
                .first()
            )
            if occurrence is None:
                occurrence = ProgrammeOccurrence(
                    slot_id=slot.id,
                    start_at=start_utc,
                    end_at=end_utc,
                    timezone_name="Africa/Lagos",
                    status="scheduled",
                )
                db.add(occurrence)
                try:
                    db.flush()
                    created += 1
                except IntegrityError:
                    db.rollback()
                    continue

            for stage, offset_delta in STAGES:
                scheduled_at = start_utc - offset_delta
                task = (
                    db.query(ResearchTask)
                    .filter(
                        ResearchTask.occurrence_id == occurrence.id,
                        ResearchTask.stage == stage,
                    )
                    .first()
                )
                if task is None:
                    db.add(ResearchTask(
                        occurrence_id=occurrence.id,
                        stage=stage,
                        scheduled_at=scheduled_at,
                        status="queued",
                    ))
            after_task = (
                db.query(ResearchTask)
                .filter(
                    ResearchTask.occurrence_id == occurrence.id,
                    ResearchTask.stage == "AFTER_BROADCAST",
                )
                .first()
            )
            if after_task is None:
                db.add(ResearchTask(
                    occurrence_id=occurrence.id,
                    stage="AFTER_BROADCAST",
                    scheduled_at=end_utc,
                    status="queued",
                ))
            assign_occurrence_desks(db, occurrence)
    db.commit()
    return created


async def _run_task(db, task: ResearchTask) -> None:
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == task.occurrence_id
    ).first()
    if not occurrence:
        task.status = "failed"
        task.last_error = "Programme occurrence no longer exists"
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        return

    if task.stage == "T_MINUS_24H":
        result = await run_ingestion(db, limit_sources=8)
        _require_ingestion_progress(result)
        refresh_occurrence_research(db, occurrence)
    elif task.stage == "T_MINUS_6H":
        result = await run_ingestion(db, limit_sources=6)
        _require_ingestion_progress(result)
        refresh_occurrence_research(db, occurrence)
    elif task.stage == "T_MINUS_2H":
        refresh_occurrence_research(db, occurrence)
        generate_draft_rundown(db, occurrence)
    elif task.stage == "T_MINUS_30M":
        refresh_occurrence_research(db, occurrence)
        generate_draft_rundown(db, occurrence)
        occurrence.status = "ready_for_editorial_review"
    elif task.stage == "ON_AIR":
        occurrence.status = "monitoring"
        result = await run_ingestion(db, limit_sources=4)
        _require_ingestion_progress(result)
        refresh_occurrence_research(db, occurrence)
    elif task.stage == "AFTER_BROADCAST":
        # A scheduled end is not proof that a programme actually aired.
        occurrence.status = "awaiting_archive_confirmation"
    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    task.last_error = None
    db.commit()


async def scheduler_tick() -> None:
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    lock_acquired = False
    lock_key = "234-newsroom:scheduler-lock"
    lock_token = str(uuid4())
    try:
        try:
            # Long ingestion windows can exceed one scheduler interval. A lease
            # prevents competing replicas; token-checked release cannot delete a
            # lease that has expired and been acquired by another worker.
            lock_acquired = bool(await redis.set(
                lock_key, lock_token, nx=True, ex=900
            ))
        except Exception as exc:
            logger.warning("Redis lock unavailable; using single-process scheduler: %s", exc)
            lock_acquired = True
        if not lock_acquired:
            return

        with SessionLocal() as db:
            sync_upcoming_occurrences(db)
            now = datetime.now(timezone.utc)
            due = (
                db.query(ResearchTask)
                .filter(ResearchTask.status.in_(["queued", "retry"]),
                        ResearchTask.scheduled_at <= now)
                .order_by(ResearchTask.scheduled_at.asc())
                .limit(3)
                .all()
            )
            for task in due:
                task.status = "running"
                task.started_at = datetime.now(timezone.utc)
                task.attempts += 1
                db.commit()
                try:
                    await _run_task(db, task)
                except Exception as exc:
                    db.rollback()
                    current = db.query(ResearchTask).filter(ResearchTask.id == task.id).first()
                    if current:
                        current.last_error = str(exc)[:3000]
                        if current.attempts < 3:
                            current.status = "retry"
                            current.scheduled_at = datetime.now(timezone.utc) + timedelta(
                                minutes=2 ** current.attempts
                            )
                        else:
                            current.status = "failed"
                            current.completed_at = datetime.now(timezone.utc)
                        db.commit()
                    logger.exception("Research task %s failed", task.id)
    finally:
        if lock_acquired:
            try:
                await redis.eval(
                    "if redis.call('get', KEYS[1]) == ARGV[1] then "
                    "return redis.call('del', KEYS[1]) else return 0 end",
                    1, lock_key, lock_token,
                )
            except Exception:
                logger.warning("Could not release scheduler lock safely")
        await redis.aclose()


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(
        scheduler_tick,
        "interval",
        seconds=max(15, SCHEDULER_INTERVAL_SECONDS),
        id="newsroom-scheduler-tick",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
