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
    Article, Evidence, EditorialDecision, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment,
    ResearchBrief, ResearchFinding, Rundown, RundownSegment, Source, SourceObservation,
    Story, VisualAsset, StoryLinkCandidate,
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
from app.services.verification import (
    independent_article_groups, has_primary_source_evidence,
    shares_reporting_group, canonical_publisher_host,
)
from app.services.observation_review import (
    normalized_observation_value, normalized_host, observation_url_matches_source,
)
from app.orchestration_models import BroadcastMaster, BroadcastPublication, BroadcastRelease
from app.orchestration_seed import refresh_agent_availability
from app.services.social_publisher import configured_social_destinations, publish_release_to_social
from app.services.youtube import youtube_oauth_configured
from app.services.agent_reach import AgentReachError, scan_public_channels

logger = logging.getLogger(__name__)

JOB_AGENT_MAP = {
    "occurrence_research_refresh": "news-discovery",
    "desk_research_occurrence": "desk-research",
    "visual_research_occurrence": "visual-rights",
    "draft_occurrence_rundown": "rundown-producer",
    "story_verification_packet": "story-verification",
    "source_data_review_packet": "source-data",
    "assemble_broadcast_master": "broadcast-director",
    "publish_release_website": "web-publisher",
    "publish_release_youtube": "youtube-publisher",
    "publish_release_facebook": "social-distribution",
    "publish_release_instagram": "social-distribution",
    "publish_release_tiktok": "social-distribution",
    "operations_health_check": "engineering-operations",
    "social_intelligence_scan": "social-intelligence",
}
JOB_LEASE_MINUTES = 20
WORKER_ID = os.getenv("AGENT_WORKER_ID", f"newsroom-agent-{uuid4().hex[:8]}")
PUBLISH_JOB_DESTINATIONS = {
    "publish_release_website": "website",
    "publish_release_youtube": "youtube",
    "publish_release_facebook": "facebook",
    "publish_release_instagram": "instagram",
    "publish_release_tiktok": "tiktok",
}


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


def _workflow_step_id(db, workflow_run_id: str | None, step_key: str) -> str | None:
    if not workflow_run_id:
        return None
    step = db.query(AgentWorkflowStep).filter(
        AgentWorkflowStep.workflow_run_id == workflow_run_id,
        AgentWorkflowStep.step_key == step_key,
    ).first()
    return step.id if step else None


def _queue_occurrence_child(db, *, job_type: str, occurrence_id: str, workflow_run_id: str | None, step_key: str, priority: int) -> str:
    step_id = _workflow_step_id(db, workflow_run_id, step_key)
    job = enqueue_agent_job(
        db,
        job_type=job_type,
        target_type="programme_occurrence",
        target_id=occurrence_id,
        payload={
            "workflow_run_id": workflow_run_id,
            "workflow_step_id": step_id,
        },
        idempotency_key=f"{job_type}:{occurrence_id}",
        priority=priority,
    )
    if step_id:
        step = db.query(AgentWorkflowStep).filter(AgentWorkflowStep.id == step_id).first()
        if step:
            step.agent_job_id = job.id
            step.status = job.status
    return job.id


async def _run_news_discovery(occurrence_id: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    workflow_run_id = payload.get("workflow_run_id")
    with SessionLocal() as db:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == occurrence_id
        ).first()
        if occurrence is None:
            raise PermanentJobError("Programme occurrence not found")
        before_articles = db.query(Article).count()
        before_assignments = db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrence.id
        ).count()
        await run_ingestion(db, limit_sources=12, force=True)
        assign_occurrence_desks(db, occurrence)
        db.flush()
        desk_job = _queue_occurrence_child(
            db, job_type="desk_research_occurrence",
            occurrence_id=occurrence.id, workflow_run_id=workflow_run_id,
            step_key="desk_research", priority=15,
        )
        db.commit()
        return {
            "department": "news-discovery",
            "occurrence_id": occurrence.id,
            "articles_added": max(0, db.query(Article).count() - before_articles),
            "assignments_created_or_present": db.query(ResearchAssignment).filter(
                ResearchAssignment.occurrence_id == occurrence.id
            ).count(),
            "assignments_before": before_assignments,
            "downstream_jobs": {
                "desk_research": desk_job,
            },
            "editorial_claim": "Discovery and assignment only; no story was verified or published by this job.",
        }


async def _run_desk_research(occurrence_id: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    workflow_run_id = payload.get("workflow_run_id")
    with SessionLocal() as db:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == occurrence_id
        ).first()
        if occurrence is None:
            raise PermanentJobError("Programme occurrence not found")
        before_findings = db.query(ResearchFinding).join(
            ResearchAssignment, ResearchAssignment.id == ResearchFinding.assignment_id
        ).filter(ResearchAssignment.occurrence_id == occurrence.id).count()
        before_briefs = db.query(ResearchBrief).filter(
            ResearchBrief.occurrence_id == occurrence.id
        ).count()
        finding_result = process_occurrence_assignments(db, occurrence.id)
        brief_result = await generate_occurrence_briefs(db, occurrence.id)
        slot = db.query(ProgrammeSlot).filter(
            ProgrammeSlot.id == occurrence.slot_id
        ).first()
        verification_job_ids: list[str] = []
        if slot:
            candidate_stories = db.query(Story).filter(
                Story.programme_id == slot.programme_id,
                Story.requires_editorial_review.is_(True),
            ).order_by(Story.updated_at.desc()).limit(20).all()
            for story in candidate_stories:
                verify_job = enqueue_agent_job(
                    db, job_type="story_verification_packet",
                    target_type="story", target_id=story.id,
                    payload={"requested_by": "desk-research-agent", "workflow_run_id": workflow_run_id},
                    idempotency_key=f"story-verification-packet:{story.id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
                    priority=12,
                )
                verification_job_ids.append(verify_job.id)
        observation_job_ids: list[str] = []
        recent_observations = db.query(SourceObservation).filter(
            SourceObservation.verified_at.is_(None),
            SourceObservation.retrieved_at >= datetime.now(timezone.utc) - timedelta(days=7),
        ).order_by(SourceObservation.retrieved_at.desc()).limit(5).all()
        for observation in recent_observations:
            data_job = enqueue_agent_job(
                db, job_type="source_data_review_packet",
                target_type="source_observation", target_id=observation.id,
                payload={"requested_by": "desk-research-agent", "workflow_run_id": workflow_run_id},
                idempotency_key=f"source-data-review-packet:{observation.id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
                priority=18,
            )
            observation_job_ids.append(data_job.id)
        if workflow_run_id:
            story_step = db.query(AgentWorkflowStep).filter(
                AgentWorkflowStep.workflow_run_id == workflow_run_id,
                AgentWorkflowStep.step_key == "story_verification",
            ).first()
            if story_step:
                story_step.result = {
                    **(story_step.result or {}),
                    "packet_job_ids": verification_job_ids,
                }
            data_step = db.query(AgentWorkflowStep).filter(
                AgentWorkflowStep.workflow_run_id == workflow_run_id,
                AgentWorkflowStep.step_key == "source_data_verification",
            ).first()
            if data_step:
                data_step.result = {
                    **(data_step.result or {}),
                    "packet_job_ids": observation_job_ids,
                }
        db.flush()
        visual_job = _queue_occurrence_child(
            db, job_type="visual_research_occurrence",
            occurrence_id=occurrence.id, workflow_run_id=workflow_run_id,
            step_key="visual_research", priority=22,
        )
        db.commit()
        after_findings = db.query(ResearchFinding).join(
            ResearchAssignment, ResearchAssignment.id == ResearchFinding.assignment_id
        ).filter(ResearchAssignment.occurrence_id == occurrence.id).count()
        after_briefs = db.query(ResearchBrief).filter(
            ResearchBrief.occurrence_id == occurrence.id
        ).count()
        return {
            "department": "desk-research",
            "occurrence_id": occurrence.id,
            "finding_result": finding_result,
            "brief_result": brief_result,
            "findings_added": max(0, after_findings - before_findings),
            "briefs_added": max(0, after_briefs - before_briefs),
            "downstream_jobs": {"visual_research": visual_job, "story_verification_packets": verification_job_ids, "source_data_review_packets": observation_job_ids},
            "editorial_claim": "Research briefs remain draft evidence products and require editorial review.",
        }


async def _run_visual_research(occurrence_id: str, payload: dict | None = None) -> dict:
    with SessionLocal() as db:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == occurrence_id
        ).first()
        if occurrence is None:
            raise PermanentJobError("Programme occurrence not found")
        result = await research_occurrence_visuals(db, occurrence.id)
        workflow_run_id = (payload or {}).get("workflow_run_id")
        rundown_job = _queue_occurrence_child(
            db, job_type="draft_occurrence_rundown",
            occurrence_id=occurrence.id, workflow_run_id=workflow_run_id,
            step_key="rundown_generation", priority=25,
        )
        db.commit()
        return {
            "department": "visual-rights",
            "occurrence_id": occurrence.id,
            **(result if isinstance(result, dict) else {}),
            "downstream_jobs": {"rundown_generation": rundown_job},
            "editorial_claim": "Every saved candidate remains uncleared until an authorised reviewer checks its licence and event relevance.",
        }


async def _run_rundown_production(occurrence_id: str) -> dict:
    with SessionLocal() as db:
        occurrence = db.query(ProgrammeOccurrence).filter(
            ProgrammeOccurrence.id == occurrence_id
        ).first()
        if occurrence is None:
            raise PermanentJobError("Programme occurrence not found")
        briefs = db.query(ResearchBrief).filter(
            ResearchBrief.occurrence_id == occurrence.id
        ).all()
        if not briefs:
            raise PermanentJobError("Desk Research has not produced any programme research briefs yet.")
        generated = generate_draft_rundown(db, occurrence)
        narration = await generate_rundown_narration(db, occurrence.id)
        db.flush()
        rundown = db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).first()
        segments = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == rundown.id
        ).order_by(RundownSegment.position).all() if rundown else []
        db.commit()
        return {
            "department": "rundown-producer",
            "occurrence_id": occurrence.id,
            "draft_rundown": generated,
            "narration": narration,
            "rundown_id": rundown.id if rundown else None,
            "segment_count": len(segments),
            "segments_with_draft_narration": sum(bool((segment.narration or "").strip()) for segment in segments),
            "editorial_approval_required": True,
        }


def _build_story_verification_packet(story_id: str) -> dict:
    with SessionLocal() as db:
        story = db.query(Story).filter(Story.id == story_id).first()
        if story is None:
            raise PermanentJobError("Story not found")
        rows = db.query(Evidence, Article, Source).join(
            Article, Article.id == Evidence.article_id
        ).join(
            Source, Source.id == Article.source_id
        ).filter(Evidence.story_id == story.id).order_by(
            Article.published_at.desc().nullslast(), Article.retrieved_at.desc()
        ).all()
        evidence = [row[0] for row in rows]
        articles_by_id = {str(article.id): article for _evidence, article, _source in rows}
        sources_by_id = {str(source.id): source for _evidence, _article, source in rows}
        groups = independent_article_groups(evidence, articles_by_id)
        primary = has_primary_source_evidence(evidence, articles_by_id, sources_by_id)
        details = []
        for item, article, source in rows:
            independent_of = [
                str(other.id) for _other_ev, other, _other_source in rows
                if other.id != article.id and shares_reporting_group(article, other)
            ]
            details.append({
                "evidence_id": item.id,
                "article_id": article.id,
                "headline": article.title,
                "publisher": article.publisher or source.name,
                "publisher_host": canonical_publisher_host(article),
                "source_name": source.name,
                "source_authority": source.authority_level,
                "source_type": source.source_type,
                "published_at": article.published_at.isoformat() if article.published_at else None,
                "retrieved_at": article.retrieved_at.isoformat() if article.retrieved_at else None,
                "full_text_word_count": len((article.text or "").split()),
                "feed_summary_only": bool(article.feed_summary),
                "syndication_group": article.syndication_group,
                "evidence_role": item.evidence_role,
                "shares_reporting_group_with_article_ids": independent_of,
            })
        conflicts = [
            row for row in details if row["evidence_role"] == "contradictory"
        ]
        return {
            "agent": "story-verification",
            "story_id": story.id,
            "headline": story.headline,
            "existing_verification_status": story.verification_status,
            "editorial_status": story.editorial_status,
            "independent_reporting_groups": len(groups),
            "primary_source_evidence_present": bool(primary),
            "evidence_count": len(details),
            "contradictory_evidence_count": len(conflicts),
            "evidence": details[:40],
            "review_checklist": [
                "Read the original article/source page.",
                "Confirm the outlet is independent original reporting, not syndicated or copied.",
                "Check event date/time and the distinction between newly published and newly occurred.",
                "Compare exact claim, number, quote and geographic scope.",
                "Review contradictory evidence and unresolved gaps.",
                "Only a named editor can accept evidence or change the story verification state.",
            ],
            "decision": "human_editor_review_required",
            "automatic_verification": False,
        }


def _build_source_data_packet(observation_id: str) -> dict:
    with SessionLocal() as db:
        row = db.query(SourceObservation).filter(SourceObservation.id == observation_id).first()
        if row is None:
            raise PermanentJobError("Source data observation not found")
        source = db.query(Source).filter(Source.id == row.source_id).first()
        if source is None:
            raise PermanentJobError("The observation's registered source no longer exists")
        numeric = normalized_observation_value(row.value_text)
        url_matches = observation_url_matches_source(row, source)
        host = normalized_host(row.source_url)
        comparable = db.query(SourceObservation).filter(
            SourceObservation.id != row.id,
            SourceObservation.metric_name == row.metric_name,
            SourceObservation.unit == row.unit,
            SourceObservation.reference_period == row.reference_period,
        ).order_by(SourceObservation.published_at.desc().nullslast()).limit(100).all()
        independent = []
        for other in comparable:
            other_source = db.query(Source).filter(Source.id == other.source_id).first()
            if other_source and other.source_id != row.source_id and normalized_host(other.source_url) != host:
                independent.append({
                    "observation_id": other.id,
                    "source_name": other_source.name,
                    "publisher_host": normalized_host(other.source_url),
                    "value": other.value_text,
                    "unit": other.unit,
                    "reference_period": other.reference_period,
                    "published_at": other.published_at.isoformat() if other.published_at else None,
                    "verified": bool(other.verified_at),
                })
        return {
            "agent": "source-data",
            "observation_id": row.id,
            "source": {
                "id": source.id, "name": source.name,
                "authority_level": source.authority_level,
                "source_type": source.source_type,
                "registered_domain": normalized_host(source.url),
                "observed_domain": host,
                "url_matches_registered_source": bool(url_matches),
                "is_primary": source.authority_level in {"primary", "regulator"} or source.source_type in {"primary_institution", "regulator"},
            },
            "observation": {
                "metric_name": row.metric_name, "value_text": row.value_text,
                "normalized_numeric_value": str(numeric) if numeric is not None else None,
                "unit": row.unit, "reference_period": row.reference_period,
                "published_at": row.published_at.isoformat() if row.published_at else None,
                "retrieved_at": row.retrieved_at.isoformat() if row.retrieved_at else None,
                "freshness_window_minutes": row.freshness_window_minutes,
                "reported_delay_minutes": row.reported_delay_minutes,
                "freshness_classification": row.freshness_classification,
                "appears_stale": str(row.freshness_classification or "").casefold() in {"stale", "expired", "outside_window"},
                "already_verified": bool(row.verified_at),
            },
            "independent_comparable_observations": independent[:20],
            "corroboration_count": len(independent),
            "data_conflicts": [item for item in independent if normalized_observation_value(item["value"]) != numeric],
            "review_checklist": [
                "Open the original source page and confirm the source URL.",
                "Check the exact metric label and what is being measured.",
                "Check the numeric value, unit/currency and signs/scale.",
                "Check the reference period and geographic scope.",
                "For non-primary sources, compare a matching independently registered publisher.",
                "Only a named editor can mark the observation verified.",
            ],
            "automatic_verification": False,
        }



async def _run_social_intelligence_scan(scan_id: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    query = str(payload.get("query") or "").strip()
    channels = payload.get("channels") or ["reddit", "youtube", "web"]
    try:
        result = await asyncio.to_thread(scan_public_channels, query, channels)
    except AgentReachError as exc:
        raise PermanentJobError(str(exc)) from exc
    return {
        "department": "social-intelligence",
        "scan_id": scan_id,
        "requested_by": payload.get("requested_by"),
        **result,
        "publishing_performed": False,
        "private_messages_sent": False,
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
    required_destinations = {"website"} | ({"youtube"} if youtube_oauth_configured() else set()) | set(configured_social_destinations())
    if required_destinations.issubset(successful):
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


def _publish_social_release(release_id: str, destination: str) -> dict:
    with SessionLocal() as db:
        release = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
        if not release or release.status not in {"approved", "publishing", "partial"} or not release.approved_by:
            raise PermanentJobError("Only a named-editor-approved broadcast release can be published")
        master = db.query(BroadcastMaster).filter(BroadcastMaster.id == release.master_id).first()
        if not master or master.status != "ready" or not master.asset_uri:
            raise PermanentJobError("A completed broadcast master is required for social publication")
        website = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release.id,
            BroadcastPublication.destination == "website",
            BroadcastPublication.status == "published",
        ).first()
        if not website or not website.public_url:
            raise PermanentJobError("Publish the approved master to the 234 News website before social distribution")
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release.id,
            BroadcastPublication.destination == destination,
        ).first()
        if publication and publication.status == "published" and publication.public_url:
            return {
                "destination": destination, "status": "published",
                "public_url": publication.public_url, "already_published": True,
            }
        if publication is None:
            publication = BroadcastPublication(release_id=release.id, destination=destination)
            db.add(publication)
            db.flush()
        publication.status = "publishing"
        publication.attempts = (publication.attempts or 0) + 1
        publication.last_error = None
        db.commit()
        title = release.title
        description = release.description
        public_url = website.public_url

    result = publish_release_to_social(
        destination, title=title, description=description, public_url=public_url
    )

    with SessionLocal() as db:
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release_id,
            BroadcastPublication.destination == destination,
        ).first()
        release = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
        if publication is None or release is None:
            raise PermanentJobError("Social publication record disappeared after provider acceptance")
        publication.status = "published"
        publication.external_id = result.get("external_id")
        publication.public_url = result.get("url") or public_url
        publication.published_at = datetime.now(timezone.utc)
        publication.last_error = None
        publication.result_metadata = result
        _sync_release_status(db, release)
        db.commit()
    return {"destination": destination, **result, "status": "published"}


async def _execute_job(job: AgentJob) -> dict:
    if job.job_type == "occurrence_research_refresh":
        return await _run_news_discovery(str(job.target_id), job.payload or {})
    if job.job_type == "desk_research_occurrence":
        return await _run_desk_research(str(job.target_id), job.payload or {})
    if job.job_type == "visual_research_occurrence":
        return await _run_visual_research(str(job.target_id), job.payload or {})
    if job.job_type == "draft_occurrence_rundown":
        return await _run_rundown_production(str(job.target_id))
    if job.job_type == "story_verification_packet":
        return _build_story_verification_packet(str(job.target_id))
    if job.job_type == "source_data_review_packet":
        return _build_source_data_packet(str(job.target_id))
    if job.job_type == "assemble_broadcast_master":
        with SessionLocal() as db:
            return assemble_programme_master(db, str(job.target_id))
    if job.job_type == "operations_health_check":
        return await _operations_health_check()
    if job.job_type == "social_intelligence_scan":
        return await _run_social_intelligence_scan(str(job.target_id), job.payload or {})
    if job.job_type == "publish_release_website":
        return await asyncio.to_thread(_publish_website, str(job.target_id))
    if job.job_type == "publish_release_youtube":
        return await asyncio.to_thread(_publish_youtube, str(job.target_id))
    if job.job_type in {"publish_release_facebook", "publish_release_instagram", "publish_release_tiktok"}:
        destination = PUBLISH_JOB_DESTINATIONS[job.job_type]
        return await asyncio.to_thread(_publish_social_release, str(job.target_id), destination)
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
                if job.job_type in PUBLISH_JOB_DESTINATIONS:
                    destination = PUBLISH_JOB_DESTINATIONS[job.job_type]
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
                    if job.job_type in PUBLISH_JOB_DESTINATIONS:
                        destination = PUBLISH_JOB_DESTINATIONS[job.job_type]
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
                    if job.job_type in PUBLISH_JOB_DESTINATIONS:
                        destination = PUBLISH_JOB_DESTINATIONS[job.job_type]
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
    affected_agent_slugs: set[str] = set()
    with SessionLocal() as db:
        # Reclaim leases abandoned by a stopped or crashed agent worker.
        expired = db.query(AgentJob).filter(
            AgentJob.status == "running",
            AgentJob.lease_expires_at.is_not(None),
            AgentJob.lease_expires_at <= now,
        ).all()
        for job in expired:
            affected_agent_slugs.add(job.agent_slug)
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
            affected_agent_slugs.add(job.agent_slug)
            job.status = "running"
            job.attempts += 1
            job.started_at = now
            job.locked_by = WORKER_ID
            job.locked_at = now
            job.lease_expires_at = now + timedelta(minutes=JOB_LEASE_MINUTES)
            claimed.append(job.id)
            db.add(AgentJobEvent(job_id=job.id, event_type="claimed", actor=WORKER_ID, details={"attempt": job.attempts}))
        if affected_agent_slugs:
            refresh_agent_availability(db, affected_agent_slugs, now)
        if expired or claimed:
            db.commit()
    if claimed:
        await asyncio.gather(*(_process_agent_job(job_id) for job_id in claimed))
    return len(claimed)
