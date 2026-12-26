from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError

from app.config import ENABLE_AGENT_WORKER_TICK, NEWSROOM_TZ, REDIS_URL, SCHEDULER_INTERVAL_SECONDS
from app.db import SessionLocal
from app.models import ProgrammeOccurrence, ProgrammeSlot, ResearchTask
from app.services.ingestion import run_ingestion
from app.services.director import assign_occurrence_desks
from app.services.rundown import generate_draft_rundown
from app.services.research import process_occurrence_assignments
from app.services.ollama import generate_occurrence_briefs, generate_rundown_narration
from app.services.visual_pipeline import research_occurrence_visuals

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone=NEWSROOM_TZ)
STAGES = [
    ("T_MINUS_24H", timedelta(hours=24)),
    ("T_MINUS_6H", timedelta(hours=6)),
    ("T_MINUS_2H", timedelta(hours=2)),
    ("T_MINUS_30M", timedelta(minutes=30)),
    ("ON_AIR", timedelta(0)),
]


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

            stage_schedule = list(STAGES)
            for minute in range(10, slot.duration_minutes, 10):
                stage_schedule.append((f"ON_AIR_UPDATE_{minute:03d}", timedelta(minutes=-minute)))
            for stage, offset_delta in stage_schedule:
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
        await run_ingestion(db, limit_sources=8)
        process_occurrence_assignments(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
    elif task.stage == "T_MINUS_6H":
        await run_ingestion(db, limit_sources=6)
        process_occurrence_assignments(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
    elif task.stage == "T_MINUS_2H":
        await run_ingestion(db, limit_sources=6, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await research_occurrence_visuals(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
        generate_draft_rundown(db, occurrence)
        await generate_rundown_narration(db, occurrence.id)
    elif task.stage == "T_MINUS_30M":
        await run_ingestion(db, limit_sources=6, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await research_occurrence_visuals(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
        generate_draft_rundown(db, occurrence)
        await generate_rundown_narration(db, occurrence.id)
        occurrence.status = "ready_for_editorial_review"
    elif task.stage == "ON_AIR":
        occurrence.status = "monitoring"
        await run_ingestion(db, limit_sources=6, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
    elif task.stage.startswith("ON_AIR_UPDATE_"):
        occurrence.status = "monitoring"
        await run_ingestion(db, limit_sources=6, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
    elif task.stage == "BREAKING_NEWS_OVERRIDE":
        if occurrence.start_at <= datetime.now(timezone.utc) <= occurrence.end_at:
            occurrence.status = "monitoring"
        await run_ingestion(db, limit_sources=12, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await research_occurrence_visuals(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
        generate_draft_rundown(db, occurrence)
        await generate_rundown_narration(db, occurrence.id)
    elif task.stage == "AFTER_BROADCAST":
        # A scheduled end is not proof that a programme actually aired.
        occurrence.status = "awaiting_archive_confirmation"
    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    task.last_error = None
    db.commit()




SCHEDULER_LOCK_KEY = "234-newsroom:scheduler-lock"
SCHEDULER_HEARTBEAT_KEY = "234-newsroom:scheduler-heartbeat"
SCHEDULER_HEARTBEAT_TTL_SECONDS = 120
SCHEDULER_LOCK_TTL_SECONDS = 300
SCHEDULER_LOCK_RENEW_SECONDS = 30
STALE_TASK_MINUTES = 15


async def _renew_scheduler_lock(redis: Redis, token: str) -> None:
    renew_script = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('expire', KEYS[1], ARGV[2]) else return 0 end"
    )
    while True:
        await asyncio.sleep(SCHEDULER_LOCK_RENEW_SECONDS)
        renewed = await redis.eval(
            renew_script, 1, SCHEDULER_LOCK_KEY, token,
            SCHEDULER_LOCK_TTL_SECONDS,
        )
        if not renewed:
            logger.error("Scheduler lease was lost; this worker must not claim additional tasks.")
            return
        await redis.set(
            SCHEDULER_HEARTBEAT_KEY,
            datetime.now(timezone.utc).isoformat(),
            ex=SCHEDULER_HEARTBEAT_TTL_SECONDS,
        )


def reclaim_stale_running_tasks(db, now: datetime | None = None) -> int:
    """Recover tasks abandoned by a worker crash after a bounded processing lease."""
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(minutes=STALE_TASK_MINUTES)
    stale = db.query(ResearchTask).filter(
        ResearchTask.status == "running",
        ResearchTask.started_at.is_not(None),
        ResearchTask.started_at <= cutoff,
    ).all()
    for task in stale:
        task.last_error = (
            (task.last_error + "\\n") if task.last_error else ""
        ) + "Recovered after the worker stopped updating its processing lease."
        apply_retry_policy(task, current)
    if stale:
        db.commit()
    return len(stale)


def apply_retry_policy(task: ResearchTask, now: datetime | None = None) -> str:
    """Apply bounded exponential retry delays to a failed persisted task."""
    current = now or datetime.now(timezone.utc)
    if task.attempts < 3:
        task.status = "retry"
        task.scheduled_at = current + timedelta(minutes=2 ** max(1, task.attempts))
        return "retry"
    task.status = "failed"
    task.completed_at = current
    return "failed"


async def _process_claimed_task(task_id: str) -> None:
    """Run one persisted task in its own session so programme tasks can overlap."""
    with SessionLocal() as db:
        task = db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
        if task is None or task.status != "running":
            return
        try:
            await _run_task(db, task)
        except Exception as exc:
            db.rollback()
            current = db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
            if current:
                current.last_error = str(exc)[:3000]
                apply_retry_policy(current)
                db.commit()
            logger.exception("Research task %s failed", task_id)


async def run_due_tasks_concurrently(
    task_ids: list[str],
    processor=_process_claimed_task,
    concurrency: int = 3,
) -> None:
    """Run a bounded number of independent programme jobs at the same time."""
    if not task_ids:
        return
    semaphore = asyncio.Semaphore(max(1, min(concurrency, 12)))

    async def guarded(task_id: str) -> None:
        async with semaphore:
            await processor(task_id)

    await asyncio.gather(*(guarded(task_id) for task_id in task_ids))


async def scheduler_tick() -> None:
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    lock_token = str(uuid4())
    lock_acquired = False
    heartbeat: asyncio.Task | None = None
    release_script = (
        "if redis.call('get', KEYS[1]) == ARGV[1] "
        "then return redis.call('del', KEYS[1]) else return 0 end"
    )
    try:
        try:
            lock_acquired = bool(await redis.set(
                SCHEDULER_LOCK_KEY, lock_token, nx=True,
                ex=SCHEDULER_LOCK_TTL_SECONDS,
            ))
        except Exception as exc:
            logger.error("Redis lock unavailable; skipping scheduler tick to prevent concurrent workers: %s", exc)
            return
        if not lock_acquired:
            return

        await redis.set(
            SCHEDULER_HEARTBEAT_KEY,
            datetime.now(timezone.utc).isoformat(),
            ex=SCHEDULER_HEARTBEAT_TTL_SECONDS,
        )
        heartbeat = asyncio.create_task(_renew_scheduler_lock(redis, lock_token))
        claimed_ids = []
        with SessionLocal() as db:
            sync_upcoming_occurrences(db)
            reclaim_stale_running_tasks(db)
            if not heartbeat.done():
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
                    if heartbeat.done():
                        logger.error("Scheduler lease heartbeat stopped; remaining tasks are left queued.")
                        break
                    task.status = "running"
                    task.started_at = datetime.now(timezone.utc)
                    task.attempts += 1
                    claimed_ids.append(task.id)
                if claimed_ids:
                    db.commit()

        # Separate sessions allow the next programme's research to run while
        # the current programme's on-air monitoring or rundown preparation runs.
        if claimed_ids and not heartbeat.done():
            await run_due_tasks_concurrently(
                claimed_ids,
                processor=_process_claimed_task,
                concurrency=3,
            )
        elif claimed_ids:
            with SessionLocal() as db:
                for task_id in claimed_ids:
                    task = db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
                    if task and task.status == "running":
                        task.last_error = "Scheduler lease heartbeat stopped before task execution."
                        apply_retry_policy(task)
                db.commit()
    finally:
        if heartbeat:
            heartbeat.cancel()
            try:
                await heartbeat
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("Scheduler lease renewal stopped: %s", exc)
        if lock_acquired:
            try:
                await redis.eval(release_script, 1, SCHEDULER_LOCK_KEY, lock_token)
            except Exception as exc:
                logger.warning("Could not release scheduler lease cleanly: %s", exc)
        await redis.aclose()


async def continuous_news_scan_tick() -> None:
    """Run Agent Rich independently of programme T-minus research tasks."""
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    token = str(uuid4())
    key = "234-newsroom:agent-rich-scan-lock"
    release_script = (
        "if redis.call('get', KEYS[1]) == ARGV[1] "
        "then return redis.call('del', KEYS[1]) else return 0 end"
    )
    acquired = False
    try:
        acquired = bool(await redis.set(key, token, nx=True, ex=240))
        if not acquired:
            return
        from app.services.agent_rich import run_agent_rich
        with SessionLocal() as db:
            result = await run_agent_rich(db, source_limit=6)
            logger.info(
                "Agent Rich scan complete: attempted=%s saved=%s urgent_leads=%s",
                result["ingestion"]["sources_attempted"],
                result["ingestion"]["articles_saved"],
                len(result["urgent_editorial_leads"]),
            )
    except Exception:
        logger.exception("Agent Rich continuous news scan failed")
    finally:
        if acquired:
            try:
                await redis.eval(release_script, 1, key, token)
            except Exception as exc:
                logger.warning("Could not release Agent Rich scan lock: %s", exc)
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
    scheduler.add_job(
        continuous_news_scan_tick,
        "interval",
        seconds=60,
        id="agent-rich-continuous-news-scan",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    if ENABLE_AGENT_WORKER_TICK:
        scheduler.add_job(
            agent_jobs_tick,
            "interval",
            seconds=10,
            id="newsroom-agent-jobs-tick",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
    scheduler.start()


async def agent_jobs_tick() -> None:
    from app.agent_runtime import run_agent_jobs
    try:
        await run_agent_jobs(limit=3)
    except Exception:
        logger.exception("Autonomous agent job tick failed")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
