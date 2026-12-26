from __future__ import annotations

import asyncio
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from redis.asyncio import Redis

from app.config import (
    OLLAMA_BASE_URL, OLLAMA_MODEL, PRESENTER_AVATAR_URL, PRESENTER_TTS_URL,
    REDIS_URL,
)
from app.db import SessionLocal
from app.models import (
    Article, ProgrammeOccurrence, ResearchAssignment, ResearchBrief, ResearchFinding,
    Rundown, RundownSegment,
)
from app.orchestration_models import (
    AgentJob, AgentJobEvent, AgentWorkflowRun, AgentWorkflowStep, NewsroomAgent,
)
from app.services.broadcast_master import assemble_programme_master
from app.services.director import assign_occurrence_desks
from app.services.ingestion import run_ingestion
from app.services.ollama import generate_occurrence_briefs, generate_rundown_narration
from app.services.research import process_occurrence_assignments
from app.services.rundown import generate_draft_rundown
from app.services.visual_pipeline import research_occurrence_visuals
from app.orchestration_models import BroadcastMaster, BroadcastPublication, BroadcastRelease

logger = logging.getLogger(__name__)

JOB_AGENT_MAP = {
    "occurrence_research_refresh": "news-discovery",
    "assemble_broadcast_master": "broadcast-director",
    "publish_release_website": "web-publisher",
    "publish_release_youtube": "youtube-publisher",
    "operations_health_check": "engineering-operations",
}
JOB_LEASE_MINUTES = 20
WORKER_ID = os.getenv("AGENT_WORKER_ID", f"newsroom-agent-{uuid4().hex[:8]}")


class PermanentJobError(RuntimeError):
    pass


def enqueue_agent_job(
    db,
    *,
    job_type: str,
    target_type: str,
    target_id: str,
    payload: dict | None = None,
    idempotency_key: str,
    priority: int = 50,
    max_attempts: int = 4,
) -> AgentJob:
    agent_slug = JOB_AGENT_MAP.get(job_type)
    if not agent_slug:
        raise ValueError(f"Unsupported autonomous job type: {job_type}")
    agent = db.query(NewsroomAgent).filter(
        NewsroomAgent.slug == agent_slug, NewsroomAgent.enabled.is_(True)
    ).first()
    if agent is None:
        raise ValueError(f"The {agent_slug} agent is disabled or not registered")
    existing = db.query(AgentJob).filter(AgentJob.idempotency_key == idempotency_key).first()
    if existing:
        if existing.status in {"blocked", "failed"}:
            previous_status = existing.status
            existing.status = "queued"
            existing.attempts = 0
            existing.scheduled_at = datetime.now(timezone.utc)
            existing.locked_by = None
            existing.locked_at = None
            existing.lease_expires_at = None
            existing.started_at = None
            existing.completed_at = None
            existing.last_error = None
            db.add(AgentJobEvent(
                job_id=existing.id, event_type="manually_requeued",
                actor="operator-orchestrator",
                details={"previous_status": previous_status},
            ))
        return existing
    row = AgentJob(
        agent_slug=agent_slug,
        job_type=job_type,
        target_type=target_type,
        target_id=target_id,
        idempotency_key=idempotency_key[:220],
        payload=payload or {},
        status="queued",
        priority=priority,
        max_attempts=max_attempts,
        scheduled_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    db.add(AgentJobEvent(
        job_id=row.id, event_type="queued", actor="operator-orchestrator",
        details={"job_type": job_type, "target_type": target_type, "target_id": target_id},
    ))
    return row


async def _refresh_occurrence(occurrence_id: str) -> dict:
    with SessionLocal() as db:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == occurrence_id
        ).first()
        if occurrence is None:
            raise PermanentJobError("Programme occurrence not found")
        before_articles = db.query(Article).count()
        before_findings = db.query(ResearchFinding).count()
        before_briefs = db.query(ResearchBrief).count()
        before_rundowns = db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).count()
        await run_ingestion(db, limit_sources=12, force=True)
        process_occurrence_assignments(db, occurrence.id)
        await research_occurrence_visuals(db, occurrence.id)
        await generate_occurrence_briefs(db, occurrence.id)
        generate_draft_rundown(db, occurrence)
        await generate_rundown_narration(db, occurrence.id)
        assign_occurrence_desks(db, occurrence)
        db.commit()
        return {
            "occurrence_id": occurrence.id,
            "articles_added": max(0, db.query(Article).count() - before_articles),
            "findings_added": max(0, db.query(ResearchFinding).count() - before_findings),
            "briefs_added": max(0, db.query(ResearchBrief).count() - before_briefs),
            "rundown_created": before_rundowns == 0 and db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).count() > 0,
            "assignment_count": db.query(ResearchAssignment).filter(ResearchAssignment.occurrence_id == occurrence.id).count(),
            "segment_count": db.query(RundownSegment).join(
                Rundown, Rundown.id == RundownSegment.rundown_id
            ).filter(Rundown.occurrence_id == occurrence.id).count(),
        }


async def _operations_health_check() -> dict:
    checks: dict[str, dict] = {}
    with SessionLocal() as db:
        try:
            db.execute(__import__("sqlalchemy").text("SELECT 1"))
            checks["database"] = {"status": "healthy"}
        except Exception as exc:
            checks["database"] = {"status": "unavailable", "error": type(exc).__name__}
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    try:
        await redis.ping()
        checks["redis"] = {"status": "healthy"}
    except Exception as exc:
        checks["redis"] = {"status": "unavailable", "error": type(exc).__name__}
    finally:
        await redis.aclose()

    async with httpx.AsyncClient(timeout=3.0) as client:
        endpoints = {
            "ollama": f"{OLLAMA_BASE_URL}/api/tags" if OLLAMA_MODEL else "",
            "presenter_tts": f"{PRESENTER_TTS_URL.rstrip('/')}/health" if PRESENTER_TTS_URL else "",
            "presenter_avatar": f"{PRESENTER_AVATAR_URL.rstrip('/')}/health" if PRESENTER_AVATAR_URL else "",
            "playout_engine": f"{os.getenv('PLAYOUT_SERVICE_URL', '').rstrip('/')}/health" if os.getenv("PLAYOUT_SERVICE_URL") else "",
            "media_gateway": f"{os.getenv('MEDIAMTX_HEALTH_URL', '').rstrip('/')}" if os.getenv("MEDIAMTX_HEALTH_URL") else "",
        }
        for name, url in endpoints.items():
            if not url:
                checks[name] = {"status": "not_configured"}
                continue
            try:
                response = await client.get(url)
                checks[name] = {"status": "healthy" if response.status_code < 400 else "degraded", "http_status": response.status_code}
            except httpx.HTTPError as exc:
                checks[name] = {"status": "unavailable", "error": type(exc).__name__}
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "automatic_recovery": "delegated_to_allowlisted_ops_watchdog",
    }


def _sync_release_status(db, release: BroadcastRelease) -> None:
    publications = db.query(BroadcastPublication).filter(
        BroadcastPublication.release_id == release.id
    ).all()
    successful = {row.destination for row in publications if row.status == "published"}
    failures = {row.destination for row in publications if row.status in {"failed", "blocked_configuration"}}
    if {"website", "youtube"}.issubset(successful):
        release.status = "published"
        release.published_at = datetime.now(timezone.utc)
    elif successful or failures:
        release.status = "partial"
        if successful and release.published_at is None:
            release.published_at = datetime.now(timezone.utc)


def _publish_website(release_id: str) -> dict:
    with SessionLocal() as db:
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release_id,
            BroadcastPublication.destination == "website",
        ).first()
        release = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
        if not release or release.status not in {"approved", "publishing", "partial"}:
            raise PermanentJobError("Only an editor-approved broadcast release can be published")
        master = db.query(BroadcastMaster).filter(BroadcastMaster.id == release.master_id).first()
        if not master or master.status != "ready" or not master.asset_uri:
            raise PermanentJobError("A completed broadcast master is required")
        prefix = "private://broadcast/masters/"
        if not master.asset_uri.startswith(prefix):
            raise PermanentJobError("Broadcast master URI is outside the private master namespace")
        filename = master.asset_uri[len(prefix):]
        if "/" in filename or "\\" in filename or filename in {"", ".", ".."}:
            raise PermanentJobError("Broadcast master file reference is invalid")
        source_root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve() / "masters"
        source = (source_root / filename).resolve()
        if source.parent != source_root.resolve() or not source.is_file():
            raise PermanentJobError("Completed broadcast master is missing from private storage")
        public_root = Path(os.getenv("PUBLIC_MEDIA_DIR", "/var/lib/234-newsroom/public-media")).resolve()
        target_dir = public_root / "broadcasts"
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{release.id}.mp4"
        shutil.copy2(source, target)
        base = os.getenv("APP_PUBLIC_URL", "").rstrip("/")
        if not base:
            raise PermanentJobError("APP_PUBLIC_URL must be configured before public website media can be published")
        url = f"{base}/media/broadcasts/{release.id}.mp4"
        if publication is None:
            publication = BroadcastPublication(
                release_id=release.id, destination="website", attempts=0
            )
            db.add(publication)
            db.flush()
        publication.attempts = (publication.attempts or 0) + 1
        publication.status = "published"
        publication.public_url = url
        publication.external_id = release.id
        publication.attempts += 1
        publication.published_at = datetime.now(timezone.utc)
        publication.last_error = None
        publication.result_metadata = {"storage": "self_hosted_public_media", "bytes": target.stat().st_size}
        _sync_release_status(db, release)
        db.commit()
        return {"destination": "website", "status": "published", "public_url": url, "bytes": target.stat().st_size}


def _publish_youtube(release_id: str) -> dict:
    from app.services.youtube import upload_recording, youtube_oauth_configured

    with SessionLocal() as db:
        release = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
        if not release or release.status not in {"approved", "publishing", "partial"}:
            raise PermanentJobError("Only an editor-approved broadcast release can be published")
        master = db.query(BroadcastMaster).filter(BroadcastMaster.id == release.master_id).first()
        if not master or not master.asset_uri:
            raise PermanentJobError("A completed broadcast master is required")
        if not youtube_oauth_configured():
            raise PermanentJobError("YouTube OAuth is not connected; configure the authorised 234 News channel")
        prefix = "private://broadcast/masters/"
        if not master.asset_uri.startswith(prefix):
            raise PermanentJobError("Broadcast master URI is outside the private master namespace")
        filename = master.asset_uri[len(prefix):]
        if "/" in filename or "\\" in filename or filename in {"", ".", ".."}:
            raise PermanentJobError("Broadcast master file reference is invalid")
        source_root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve() / "masters"
        source = (source_root / filename).resolve()
        if source.parent != source_root.resolve() or not source.is_file():
            raise PermanentJobError("Completed broadcast master is missing from private storage")
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release.id,
            BroadcastPublication.destination == "youtube",
        ).first()
        if publication and publication.status == "published" and publication.public_url:
            return {"destination": "youtube", "status": "published", "public_url": publication.public_url, "already_published": True}
        if publication is None:
            publication = BroadcastPublication(release_id=release.id, destination="youtube")
            db.add(publication)
            db.flush()
        publication.status = "uploading"
        publication.attempts += 1
        db.commit()
        # The upload is performed outside the session transaction; no DB row lock is held during a large network transfer.
        title = release.title
        description = release.description
        tags = release.tags or []
    result = upload_recording(
        source,
        title=title,
        description=description,
        tags=tags,
        privacy_status="public",
        notify_subscribers=os.getenv("YOUTUBE_NOTIFY_SUBSCRIBERS", "false").strip().lower() == "true",
    )
    with SessionLocal() as db:
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release_id,
            BroadcastPublication.destination == "youtube",
        ).first()
        publication.status = "published"
        publication.external_id = result["video_id"]
        publication.public_url = result["url"]
        publication.published_at = datetime.now(timezone.utc)
        publication.last_error = None
        publication.result_metadata = result
        _sync_release_status(db, release)
        db.commit()
    return {"destination": "youtube", **result, "status": "published"}


async def _execute_job(job: AgentJob) -> dict:
    if job.job_type == "occurrence_research_refresh":
        return await _refresh_occurrence(str(job.target_id))
    if job.job_type == "assemble_broadcast_master":
        with SessionLocal() as db:
            return assemble_programme_master(db, str(job.target_id))
    if job.job_type == "operations_health_check":
        return await _operations_health_check()
    if job.job_type == "publish_release_website":
        return await asyncio.to_thread(_publish_website, str(job.target_id))
    if job.job_type == "publish_release_youtube":
        return await asyncio.to_thread(_publish_youtube, str(job.target_id))
    raise PermanentJobError("No executor is registered for this job type")


async def _process_agent_job_inner(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.query(AgentJob).filter(AgentJob.id == job_id).first()
        if job is None or job.status != "running":
            return
        job_id_value = job.id
        agent = db.query(NewsroomAgent).filter(NewsroomAgent.slug == job.agent_slug).first()
        if agent:
            agent.available = True
            agent.last_heartbeat_at = datetime.now(timezone.utc)
        db.add(AgentJobEvent(
            job_id=job.id, event_type="started", actor=WORKER_ID,
            details={"attempt": job.attempts, "job_type": job.job_type},
        ))
        db.commit()
        snapshot = job

    try:
        result = await _execute_job(snapshot)
        with SessionLocal() as db:
            job = db.query(AgentJob).filter(AgentJob.id == job_id_value).first()
            if job:
                job.status = "completed"
                job.result = result
                job.completed_at = datetime.now(timezone.utc)
                job.lease_expires_at = None
                job.locked_by = None
                job.last_error = None
                agent = db.query(NewsroomAgent).filter(NewsroomAgent.slug == job.agent_slug).first()
                if agent:
                    agent.available = False
                    agent.last_heartbeat_at = datetime.now(timezone.utc)
                db.add(AgentJobEvent(
                    job_id=job.id, event_type="completed", actor=WORKER_ID,
                    details={"result_summary": result},
                ))
                step_id = (job.payload or {}).get("workflow_step_id")
                if step_id:
                    step = db.query(AgentWorkflowStep).filter(AgentWorkflowStep.id == step_id).first()
                    if step:
                        step.status = "completed"
                        step.result = result
                        step.completed_at = datetime.now(timezone.utc)
                db.commit()
    except PermanentJobError as exc:
        with SessionLocal() as db:
            job = db.query(AgentJob).filter(AgentJob.id == job_id_value).first()
            if job:
                job.status = "blocked"
                job.last_error = str(exc)[:2500]
                job.lease_expires_at = None
                job.locked_by = None
                job.completed_at = datetime.now(timezone.utc)
                agent = db.query(NewsroomAgent).filter(NewsroomAgent.slug == job.agent_slug).first()
                if agent:
                    agent.available = False
                    agent.last_heartbeat_at = datetime.now(timezone.utc)
                if job.job_type in {"publish_release_website", "publish_release_youtube"}:
                    destination = "website" if job.job_type.endswith("website") else "youtube"
                    publication = db.query(BroadcastPublication).filter(
                        BroadcastPublication.release_id == job.target_id,
                        BroadcastPublication.destination == destination,
                    ).first()
                    if publication:
                        publication.status = "blocked_configuration"
                        publication.last_error = str(exc)[:1200]
                        release = db.query(BroadcastRelease).filter(
                            BroadcastRelease.id == job.target_id
                        ).first()
                        if release:
                            _sync_release_status(db, release)
                db.add(AgentJobEvent(job_id=job.id, event_type="blocked", actor=WORKER_ID, details={"reason": str(exc)[:1200]}))
                db.commit()
    except Exception as exc:
        logger.exception("Agent job %s failed", job_id_value)
        with SessionLocal() as db:
            job = db.query(AgentJob).filter(AgentJob.id == job_id_value).first()
            if job:
                job.last_error = f"{type(exc).__name__}: {exc}"[:2500]
                job.lease_expires_at = None
                job.locked_by = None
                agent = db.query(NewsroomAgent).filter(NewsroomAgent.slug == job.agent_slug).first()
                if agent:
                    agent.available = False
                    agent.last_heartbeat_at = datetime.now(timezone.utc)
                if job.attempts >= job.max_attempts:
                    job.status = "failed"
                    job.completed_at = datetime.now(timezone.utc)
                    if job.job_type in {"publish_release_website", "publish_release_youtube"}:
                        destination = "website" if job.job_type.endswith("website") else "youtube"
                        publication = db.query(BroadcastPublication).filter(
                            BroadcastPublication.release_id == job.target_id,
                            BroadcastPublication.destination == destination,
                        ).first()
                        if publication:
                            publication.status = "failed"
                            publication.last_error = job.last_error[:1200]
                            release = db.query(BroadcastRelease).filter(
                                BroadcastRelease.id == job.target_id
                            ).first()
                            if release:
                                _sync_release_status(db, release)
                else:
                    job.status = "retry"
                    job.scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=min(30, 2 ** job.attempts))
                    if job.job_type in {"publish_release_website", "publish_release_youtube"}:
                        destination = "website" if job.job_type.endswith("website") else "youtube"
                        publication = db.query(BroadcastPublication).filter(
                            BroadcastPublication.release_id == job.target_id,
                            BroadcastPublication.destination == destination,
                        ).first()
                        if publication:
                            publication.status = "retrying"
                            publication.last_error = job.last_error[:1200]
                db.add(AgentJobEvent(
                    job_id=job.id, event_type=job.status, actor=WORKER_ID,
                    details={"error_type": type(exc).__name__, "attempt": job.attempts},
                ))
                db.commit()


async def _renew_agent_job_lease(job_id: str) -> None:
    while True:
        await asyncio.sleep(240)
        with SessionLocal() as db:
            job = db.query(AgentJob).filter(
                AgentJob.id == job_id,
                AgentJob.status == "running",
                AgentJob.locked_by == WORKER_ID,
            ).first()
            if job is None:
                return
            now = datetime.now(timezone.utc)
            job.lease_expires_at = now + timedelta(minutes=JOB_LEASE_MINUTES)
            job.locked_at = now
            agent = db.query(NewsroomAgent).filter(
                NewsroomAgent.slug == job.agent_slug
            ).first()
            if agent:
                agent.available = True
                agent.last_heartbeat_at = now
            db.commit()


async def _process_agent_job(job_id: str) -> None:
    renewal = asyncio.create_task(_renew_agent_job_lease(job_id))
    try:
        await _process_agent_job_inner(job_id)
    finally:
        renewal.cancel()
        try:
            await renewal
        except asyncio.CancelledError:
            pass




async def run_agent_jobs(limit: int = 3) -> int:
    claimed: list[str] = []
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        # Reclaim leases abandoned by a stopped or crashed agent worker.
        expired = db.query(AgentJob).filter(
            AgentJob.status == "running",
            AgentJob.lease_expires_at.is_not(None),
            AgentJob.lease_expires_at <= now,
        ).all()
        for job in expired:
            if job.attempts >= job.max_attempts:
                job.status = "failed"
                job.completed_at = now
            else:
                job.status = "retry"
                job.scheduled_at = now + timedelta(minutes=min(30, 2 ** max(1, job.attempts)))
            job.lease_expires_at = None
            job.locked_by = None
            db.add(AgentJobEvent(job_id=job.id, event_type=job.status, actor=WORKER_ID, details={"reason": "worker_lease_expired"}))
        due = db.query(AgentJob).join(
            NewsroomAgent, NewsroomAgent.slug == AgentJob.agent_slug
        ).filter(
            AgentJob.status.in_(("queued", "retry")),
            AgentJob.scheduled_at <= now,
            NewsroomAgent.enabled.is_(True),
        ).order_by(AgentJob.priority.asc(), AgentJob.scheduled_at.asc()).with_for_update(skip_locked=True).limit(limit).all()
        for job in due:
            job.status = "running"
            job.attempts += 1
            job.started_at = now
            job.locked_by = WORKER_ID
            job.locked_at = now
            job.lease_expires_at = now + timedelta(minutes=JOB_LEASE_MINUTES)
            claimed.append(job.id)
            db.add(AgentJobEvent(job_id=job.id, event_type="claimed", actor=WORKER_ID, details={"attempt": job.attempts}))
        if expired or claimed:
            db.commit()
    if claimed:
        await asyncio.gather(*(_process_agent_job(job_id) for job_id in claimed))
    return len(claimed)
