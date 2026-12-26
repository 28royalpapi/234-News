from __future__ import annotations

import hashlib
import secrets
from uuid import uuid4
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import APP_ENV, NEWSROOM_API_KEY, OPS_WATCHDOG_TOKEN
from app.db import get_db
from app.models import (
    Programme, ProgrammeOccurrence, ProgrammeSlot, Rundown, RundownEditorialReview, RundownSegment, Story, SourceObservation,
    VisualAsset, VisualAssetRightsReview,
)
from app.orchestration_models import (
    AgentJob, AgentJobEvent, AgentWorkflowRun, AgentWorkflowStep, NewsroomAgent, OpsIncident, BroadcastMaster,
)
from app.presenter_models import PresenterProductionJob
from app.agent_runtime import enqueue_agent_job
from app.services.agent_reach import ALLOWED_PUBLIC_CHANNELS, agent_reach_status

router = APIRouter(prefix="/api/orchestration", tags=["multi-agent newsroom orchestration"])


def require_orchestration_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Newsroom operator access is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


def _agent(row: NewsroomAgent) -> dict:
    return {
        "slug": row.slug, "department": row.department, "display_name": row.display_name,
        "responsibility": row.responsibility, "execution_mode": row.execution_mode,
        "autonomy_scope": row.autonomy_scope, "mandatory_human_gates": row.mandatory_human_gates,
        "enabled": row.enabled, "available": row.available,
        "last_heartbeat_at": row.last_heartbeat_at.isoformat() if row.last_heartbeat_at else None,
        "last_error": row.last_error,
    }


def _sync_workflow(db: Session, run: AgentWorkflowRun) -> None:
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == run.occurrence_id
    ).first()
    if occurrence is None:
        run.status = "blocked"
        return
    rundown = db.query(Rundown).filter(
        Rundown.occurrence_id == occurrence.id
    ).first()
    segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).order_by(RundownSegment.position).all() if rundown else []
    latest_review = db.query(RundownEditorialReview).filter(
        RundownEditorialReview.rundown_id == rundown.id
    ).order_by(RundownEditorialReview.created_at.desc()).first() if rundown else None

    step_map = {step.step_key: step for step in db.query(AgentWorkflowStep).filter(
        AgentWorkflowStep.workflow_run_id == run.id
    ).all()}

    research_step = step_map.get("freshness_research")
    if research_step and research_step.agent_job_id:
        job = db.query(AgentJob).filter(AgentJob.id == research_step.agent_job_id).first()
        if job and job.status == "completed":
            research_step.status = "completed"
            research_step.result = job.result or {}
            research_step.completed_at = job.completed_at
        elif job and job.status in {"failed", "blocked"}:
            research_step.status = job.status
            research_step.blocker = job.last_error or "Research agent could not complete the refresh."
        else:
            research_step.status = job.status if job else "queued"

    for step_key in ("desk_research", "visual_research", "rundown_generation"):
        step = step_map.get(step_key)
        if not step:
            continue
        if not step.agent_job_id:
            step.status = "waiting"
            step.blocker = "Waiting for the preceding department agent to enqueue this job."
            continue
        child_job = db.query(AgentJob).filter(AgentJob.id == step.agent_job_id).first()
        if child_job is None:
            step.status = "blocked"
            step.blocker = "The linked agent job no longer exists."
        elif child_job.status == "completed":
            step.status = "completed"
            step.result = child_job.result or {}
            step.completed_at = child_job.completed_at
            step.blocker = ""
        elif child_job.status in {"failed", "blocked"}:
            step.status = child_job.status
            step.blocker = child_job.last_error or "The department agent could not complete its job."
        else:
            step.status = child_job.status
            step.blocker = "Department job is queued or running."

    for step_key, description in (
        ("story_verification", "Story-level corroboration and contradictions require a named editor; the AI agent cannot approve a story."),
        ("source_data_verification", "Structured numeric observations require source, metric, unit, period and independent corroboration checks by an editor."),
    ):
        review_step = step_map.get(step_key)
        if not review_step:
            continue
        packet_ids = (review_step.result or {}).get("packet_job_ids", [])
        packet_jobs = db.query(AgentJob).filter(AgentJob.id.in_(packet_ids)).all() if packet_ids else []
        packet_status = {job.id: job.status for job in packet_jobs}
        packets_complete = bool(packet_ids) and all(packet_status.get(job_id) == "completed" for job_id in packet_ids)
        packets_failed = any(packet_status.get(job_id) in {"failed", "blocked"} for job_id in packet_ids)
        if packets_failed:
            review_step.status = "packet_generation_blocked"
            review_step.blocker = "One or more review packets could not be generated. Retry the job; editorial verification is still required."
        elif packet_ids and not packets_complete:
            review_step.status = "generating_review_packets"
            review_step.blocker = "The AI department is assembling evidence packets; a named editor must still review them."
        else:
            review_step.status = "human_review_required"
            review_step.blocker = description
        review_step.result = {
            **(review_step.result or {}),
            "packet_jobs": [
                {"job_id": job_id, "status": packet_status.get(job_id, "missing")}
                for job_id in packet_ids
            ],
            "all_packets_ready": packets_complete,
            "automatic_approval": False,
        }
    if "visual_rights" in step_map:
        cue_ids = {
            str(cue.get("asset_id"))
            for segment in segments
            for cue in (segment.visual_cues or [])
            if isinstance(cue, dict) and cue.get("asset_id")
        }
        if not cue_ids:
            step_map["visual_rights"].status = "no_visuals_attached"
            step_map["visual_rights"].blocker = "No visual assets have been attached to the rundown."
        else:
            cleared = db.query(VisualAssetRightsReview.visual_asset_id).join(
                VisualAsset, VisualAsset.id == VisualAssetRightsReview.visual_asset_id
            ).filter(
                VisualAsset.id.in_(cue_ids), VisualAsset.reuse_approved.is_(True),
                VisualAssetRightsReview.decision == "cleared",
                VisualAssetRightsReview.source_page_checked.is_(True),
                VisualAssetRightsReview.licence_checked.is_(True),
                VisualAssetRightsReview.attribution_checked.is_(True),
                VisualAssetRightsReview.event_relevance_checked.is_(True),
                VisualAssetRightsReview.event_date_checked_or_unavailable.is_(True),
            ).distinct().all()
            cleared_ids = {str(row[0]) for row in cleared if row[0]}
            step_map["visual_rights"].status = "completed" if cleared_ids == cue_ids else "human_review_required"
            step_map["visual_rights"].blocker = "" if cleared_ids == cue_ids else f"{len(cue_ids - cleared_ids)} visual asset(s) still need rights clearance."

    rundown_step = step_map.get("rundown_approval")
    if rundown_step:
        if not rundown:
            rundown_step.status = "waiting_for_research"
            rundown_step.blocker = "The programme rundown has not been generated."
        elif latest_review and latest_review.decision == "approved" and all((
            latest_review.timing_checked, latest_review.script_checked,
            latest_review.source_evidence_checked, latest_review.visual_rights_checked,
            latest_review.guest_booking_checked,
        )):
            rundown_step.status = "completed"
            rundown_step.blocker = ""
            rundown_step.result = {"rundown_id": rundown.id, "segment_count": len(segments), "reviewer": latest_review.reviewer_name}
        else:
            rundown_step.status = "awaiting_editorial_approval"
            rundown_step.blocker = "Rundown must pass the complete editorial timing, script, evidence, visuals and guest checklist."

    guest_step = step_map.get("guest_relations")
    if guest_step:
        needs_guest = any(
            any(term in (segment.title or "").casefold() for term in ("interview", "guest discussion", "panel discussion"))
            for segment in segments
        )
        if not needs_guest:
            guest_step.status = "not_required"
            guest_step.blocker = ""
        else:
            guest_step.status = "human_booking_and_consent_required"
            guest_step.blocker = "Confirm the guest, meeting time, technical readiness and explicit recording consent."

    presenter_step = step_map.get("presenter_production")
    if presenter_step:
        if not segments:
            presenter_step.status = "waiting_for_rundown"
            presenter_step.blocker = "No rundown segments exist yet."
        else:
            segment_ids = [segment.id for segment in segments]
            rendered = db.query(PresenterProductionJob.rundown_segment_id).filter(
                PresenterProductionJob.rundown_segment_id.in_(segment_ids),
                PresenterProductionJob.status == "approved_for_playout",
                PresenterProductionJob.video_asset_uri.is_not(None),
            ).distinct().all()
            rendered_ids = {str(row[0]) for row in rendered}
            presenter_step.status = "completed" if rendered_ids == set(segment_ids) else "presenter_media_pending"
            presenter_step.blocker = "" if rendered_ids == set(segment_ids) else f"{len(set(segment_ids) - rendered_ids)} segment(s) need an approved presenter video."

    master_step = step_map.get("broadcast_master")
    master = db.query(BroadcastMaster).filter(BroadcastMaster.occurrence_id == occurrence.id).first()
    if master_step:
        if master and master.status == "ready":
            master_step.status = "completed"
            master_step.result = {"master_id": master.id, "asset_uri": master.asset_uri, "duration_seconds": master.duration_seconds}
            master_step.blocker = ""
        else:
            master_step.status = "waiting_for_presenter_media"
            master_step.blocker = "The approved rundown and all approved presenter videos are required before master assembly."

    run.status = "completed" if all(
        step.status in {"completed", "not_required"}
        for step in step_map.values()
    ) else "active"
    if run.status == "completed" and run.completed_at is None:
        run.completed_at = datetime.now(timezone.utc)


class OpsIncidentCreate(BaseModel):
    service: str = Field(min_length=2, max_length=80)
    incident_type: str = Field(min_length=2, max_length=80)
    severity: str = Field(default="warning", pattern=r"^(info|warning|critical)$")
    message: str = Field(min_length=4, max_length=3000)
    recovery_action: str = Field(default="none", max_length=80)
    container_id: str | None = Field(default=None, max_length=120)
    restart_count: int = Field(default=0, ge=0, le=100)
    observed_at: datetime
    metadata: dict = Field(default_factory=dict)


class OpsIncidentResolve(BaseModel):
    resolved_by: str = Field(min_length=2, max_length=180)
    resolution_note: str = Field(min_length=4, max_length=3000)


def require_ops_watchdog(authorization: str | None = Header(default=None)) -> None:
    if not OPS_WATCHDOG_TOKEN:
        raise HTTPException(503, "Operations watchdog reporting is not configured")
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not secrets.compare_digest(supplied, OPS_WATCHDOG_TOKEN):
        raise HTTPException(401, "Valid watchdog bearer token required")


@router.post("/operations/incidents", dependencies=[Depends(require_ops_watchdog)], status_code=201)
def record_operations_incident(payload: OpsIncidentCreate, db: Session = Depends(get_db)):
    if payload.service != "newsroom":
        raise HTTPException(422, "The watchdog is only authorised to report the newsroom service")
    row = OpsIncident(
        service=payload.service,
        incident_type=payload.incident_type,
        severity=payload.severity,
        status="open",
        message=payload.message.strip(),
        recovery_action=payload.recovery_action,
        container_id=payload.container_id,
        restart_count=payload.restart_count,
        observed_at=payload.observed_at,
        metadata_json=payload.metadata,
    )
    db.add(row)
    db.commit()
    return {"recorded": True, "incident_id": row.id, "status": row.status}


@router.get("/operations/incidents", dependencies=[Depends(require_orchestration_operator)])
def list_operations_incidents(
    status: str | None = Query(default=None, pattern=r"^(open|monitoring|resolved|escalated)$"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(OpsIncident)
    if status:
        query = query.filter(OpsIncident.status == status)
    rows = query.order_by(OpsIncident.created_at.desc()).limit(limit).all()
    return [{
        "id": row.id, "service": row.service, "incident_type": row.incident_type,
        "severity": row.severity, "status": row.status, "message": row.message,
        "recovery_action": row.recovery_action, "container_id": row.container_id,
        "restart_count": row.restart_count, "observed_at": row.observed_at.isoformat(),
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "resolution_note": row.resolution_note, "metadata": row.metadata_json,
    } for row in rows]


@router.post("/operations/incidents/{incident_id}/resolve", dependencies=[Depends(require_orchestration_operator)])
def resolve_operations_incident(incident_id: str, payload: OpsIncidentResolve, db: Session = Depends(get_db)):
    row = db.query(OpsIncident).filter(OpsIncident.id == incident_id).first()
    if not row:
        raise HTTPException(404, "Operations incident not found")
    if row.status == "resolved":
        raise HTTPException(409, "Incident is already resolved")
    row.status = "resolved"
    row.resolved_at = datetime.now(timezone.utc)
    row.resolution_note = payload.resolved_by.strip() + ": " + payload.resolution_note.strip()
    db.commit()
    return {"resolved": True, "incident_id": row.id, "status": row.status}



class SocialIntelligenceScanRequest(BaseModel):
    query: str = Field(min_length=3, max_length=240)
    channels: list[str] = Field(default_factory=lambda: ["reddit", "youtube", "web"], min_length=1, max_length=3)
    requested_by: str = Field(min_length=2, max_length=180)


class WorkflowCreate(BaseModel):
    requested_by: str = Field(min_length=2, max_length=180)



@router.get("/social-intelligence/status", dependencies=[Depends(require_orchestration_operator)])
def get_social_intelligence_status():
    return agent_reach_status()


@router.post("/social-intelligence/scans", dependencies=[Depends(require_orchestration_operator)], status_code=202)
def request_social_intelligence_scan(
    payload: SocialIntelligenceScanRequest,
    db: Session = Depends(get_db),
):
    channels = [channel.strip().lower() for channel in payload.channels]
    unknown = sorted(set(channels) - ALLOWED_PUBLIC_CHANNELS)
    if unknown:
        raise HTTPException(
            422,
            "Unsupported social listening channel(s): " + ", ".join(unknown)
            + ". Enabled channels: " + ", ".join(sorted(ALLOWED_PUBLIC_CHANNELS)),
        )
    query = " ".join(payload.query.split())
    if len(query) < 3:
        raise HTTPException(422, "Search query must contain at least three characters")
    digest = hashlib.sha256(
        (query.lower() + "|" + "|".join(sorted(set(channels)))).encode("utf-8")
    ).hexdigest()[:20]
    hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    try:
        job = enqueue_agent_job(
            db,
            job_type="social_intelligence_scan",
            target_type="social_topic",
            target_id=str(uuid4()),
            payload={
                "query": query,
                "channels": list(dict.fromkeys(channels)),
                "requested_by": payload.requested_by.strip(),
            },
            idempotency_key=f"social-intelligence:{digest}:{hour}",
            priority=35,
            max_attempts=2,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {
        "queued": True,
        "job_id": job.id,
        "status": job.status,
        "agent": job.agent_slug,
        "editorial_status": "unverified_research_leads_only",
        "warning": "External social posts are not corroboration and must not be published without independent editorial review.",
    }


@router.get("/agents", dependencies=[Depends(require_orchestration_operator)])
def list_agents(db: Session = Depends(get_db)):
    return [_agent(row) for row in db.query(NewsroomAgent).order_by(NewsroomAgent.department, NewsroomAgent.display_name).all()]


@router.get("/jobs", dependencies=[Depends(require_orchestration_operator)])
def list_agent_jobs(
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(AgentJob)
    if status:
        query = query.filter(AgentJob.status == status)
    rows = query.order_by(AgentJob.created_at.desc()).limit(limit).all()
    return [{
        "id": row.id, "agent_slug": row.agent_slug, "job_type": row.job_type,
        "target_type": row.target_type, "target_id": row.target_id, "status": row.status,
        "attempts": row.attempts, "max_attempts": row.max_attempts,
        "scheduled_at": row.scheduled_at.isoformat(),
        "created_at": row.created_at.isoformat(),
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "last_error": row.last_error, "result": row.result,
    } for row in rows]


@router.post("/occurrences/{occurrence_id}/research-refresh", dependencies=[Depends(require_orchestration_operator)], status_code=202)
def request_occurrence_research_refresh(
    occurrence_id: str,
    requested_by: str = Query(min_length=2, max_length=180),
    db: Session = Depends(get_db),
):
    occurrence = db.query(ProgrammeOccurrence).filter(ProgrammeOccurrence.id == occurrence_id).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    try:
        job = enqueue_agent_job(
            db, job_type="occurrence_research_refresh",
            target_type="programme_occurrence", target_id=occurrence.id,
            payload={"requested_by": requested_by},
            idempotency_key=f"occurrence-research-refresh:{occurrence.id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
            priority=10,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"queued": True, "job_id": job.id, "status": job.status, "agent": job.agent_slug}


@router.post("/jobs/{job_id}/retry", dependencies=[Depends(require_orchestration_operator)])
def retry_agent_job(job_id: str, requested_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    job = db.query(AgentJob).filter(AgentJob.id == job_id).with_for_update().first()
    if job is None:
        raise HTTPException(404, "Agent job not found")
    if job.status not in {"blocked", "failed"}:
        raise HTTPException(409, "Only a blocked or failed job can be manually retried")
    agent = db.query(NewsroomAgent).filter(
        NewsroomAgent.slug == job.agent_slug, NewsroomAgent.enabled.is_(True)
    ).first()
    if agent is None:
        raise HTTPException(409, "The assigned agent is disabled")
    previous_status = job.status
    job.status = "queued"
    job.attempts = 0
    job.scheduled_at = datetime.now(timezone.utc)
    job.locked_by = None
    job.locked_at = None
    job.lease_expires_at = None
    job.started_at = None
    job.completed_at = None
    job.last_error = None
    job.updated_at = datetime.now(timezone.utc)
    db.add(AgentJobEvent(
        job_id=job.id, event_type="manually_requeued", actor=requested_by.strip(),
        details={"previous_status": previous_status},
    ))
    db.commit()
    return {"requeued": True, "job_id": job.id, "status": job.status, "agent": job.agent_slug}


@router.post("/operations/health-check", dependencies=[Depends(require_orchestration_operator)], status_code=202)
def request_operations_health_check(requested_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    try:
        job = enqueue_agent_job(
            db, job_type="operations_health_check",
            target_type="newsroom", target_id="234-news",
            payload={"requested_by": requested_by},
            idempotency_key=f"ops-health:{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
            priority=1,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"queued": True, "job_id": job.id, "status": job.status, "agent": job.agent_slug}


@router.get("/review-targets", dependencies=[Depends(require_orchestration_operator)])
def list_review_targets(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    stories = db.query(Story).filter(
        Story.requires_editorial_review.is_(True)
    ).order_by(Story.updated_at.desc()).limit(limit).all()
    observations = db.query(SourceObservation).filter(
        SourceObservation.verified_at.is_(None)
    ).order_by(SourceObservation.retrieved_at.desc()).limit(limit).all()
    return {
        "stories": [{
            "id": row.id, "headline": row.headline,
            "verification_status": row.verification_status,
            "editorial_status": row.editorial_status,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        } for row in stories],
        "observations": [{
            "id": row.id, "metric_name": row.metric_name,
            "value": row.value_text, "unit": row.unit,
            "reference_period": row.reference_period,
            "freshness_classification": row.freshness_classification,
            "retrieved_at": row.retrieved_at.isoformat() if row.retrieved_at else None,
        } for row in observations],
    }


@router.post("/stories/{story_id}/verification-packet", dependencies=[Depends(require_orchestration_operator)], status_code=202)
def queue_story_verification_packet(
    story_id: str,
    requested_by: str = Query(min_length=2, max_length=180),
    db: Session = Depends(get_db),
):
    story = db.query(Story).filter(Story.id == story_id).first()
    if story is None:
        raise HTTPException(404, "Story not found")
    try:
        job = enqueue_agent_job(
            db, job_type="story_verification_packet",
            target_type="story", target_id=story.id,
            payload={"requested_by": requested_by.strip()},
            idempotency_key=f"story-verification-packet:{story.id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
            priority=8,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"queued": True, "job_id": job.id, "status": job.status, "agent": job.agent_slug}


@router.post("/observations/{observation_id}/review-packet", dependencies=[Depends(require_orchestration_operator)], status_code=202)
def queue_observation_review_packet(
    observation_id: str,
    requested_by: str = Query(min_length=2, max_length=180),
    db: Session = Depends(get_db),
):
    observation = db.query(SourceObservation).filter(SourceObservation.id == observation_id).first()
    if observation is None:
        raise HTTPException(404, "Source data observation not found")
    try:
        job = enqueue_agent_job(
            db, job_type="source_data_review_packet",
            target_type="source_observation", target_id=observation.id,
            payload={"requested_by": requested_by.strip()},
            idempotency_key=f"source-data-review-packet:{observation.id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
            priority=8,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"queued": True, "job_id": job.id, "status": job.status, "agent": job.agent_slug}


@router.post("/workflows/occurrences/{occurrence_id}", dependencies=[Depends(require_orchestration_operator)], status_code=201)
def start_occurrence_workflow(
    occurrence_id: str,
    payload: WorkflowCreate,
    db: Session = Depends(get_db),
):
    occurrence = db.query(ProgrammeOccurrence).filter(ProgrammeOccurrence.id == occurrence_id).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    existing = db.query(AgentWorkflowRun).filter(
        AgentWorkflowRun.occurrence_id == occurrence.id,
        AgentWorkflowRun.status == "active",
    ).first()
    if existing:
        _sync_workflow(db, existing)
        db.commit()
        return {"created": False, "workflow_run_id": existing.id, "status": existing.status}
    run = AgentWorkflowRun(
        occurrence_id=occurrence.id, requested_by=payload.requested_by.strip(),
        workflow_slug="daily-programme-production", status="active",
        context={"programme_occurrence_id": occurrence.id},
    )
    db.add(run)
    db.flush()
    steps = (
        ("freshness_research", "news-discovery", 1, False, "Discover only newly retrieved sources and assign the programme desks."),
        ("desk_research", "desk-research", 2, False, "Desk researchers independently retrieve, compare and summarise the assigned evidence."),
        ("visual_research", "visual-rights", 3, False, "Visual researchers find candidate assets and record provenance; they do not clear rights."),
        ("story_verification", "story-verification", 4, True, "A named editor must check independent reporting groups and contradictory evidence."),
        ("source_data_verification", "source-data", 5, True, "A named editor must check numeric values, units, periods and an independent source."),
        ("visual_rights", "visual-rights", 6, True, "Every broadcast visual must pass source, licence, attribution and event relevance checks."),
        ("rundown_generation", "rundown-producer", 7, False, "Rundown Producer drafts timed programme segments after Desk Research finishes."),
        ("rundown_approval", "rundown-producer", 8, True, "A named editor must approve the complete programme rundown."),
        ("guest_relations", "guest-relations", 9, True, "Guest confirmation, technical readiness and recording consent are required for interviews."),
        ("presenter_production", "presenter-production", 10, True, "Every segment needs an individually approved synthetic voice/avatar and final media review."),
        ("broadcast_master", "broadcast-director", 11, True, "The master may only be assembled after every segment has an approved presenter video."),
    )
    created_steps = {}
    for key, agent_slug, sequence, human_gate, blocker in steps:
        step = AgentWorkflowStep(
            workflow_run_id=run.id, step_key=key, agent_slug=agent_slug,
            sequence=sequence, status="queued" if key == "freshness_research" else "waiting",
            requires_human_approval=human_gate, blocker="" if key == "freshness_research" else blocker,
        )
        db.add(step)
        created_steps[key] = step
    db.flush()
    try:
        job = enqueue_agent_job(
            db, job_type="occurrence_research_refresh",
            target_type="programme_occurrence", target_id=occurrence.id,
            payload={"requested_by": payload.requested_by.strip(), "workflow_run_id": run.id,
                     "workflow_step_id": created_steps["freshness_research"].id},
            idempotency_key=f"workflow-research:{run.id}",
            priority=10,
        )
        created_steps["freshness_research"].agent_job_id = job.id
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    db.commit()
    return {
        "created": True, "workflow_run_id": run.id, "status": run.status,
        "first_job_id": job.id, "step_count": len(steps),
    }


@router.get("/workflows/{workflow_run_id}", dependencies=[Depends(require_orchestration_operator)])
def get_workflow(workflow_run_id: str, db: Session = Depends(get_db)):
    run = db.query(AgentWorkflowRun).filter(AgentWorkflowRun.id == workflow_run_id).first()
    if not run:
        raise HTTPException(404, "Workflow run not found")
    _sync_workflow(db, run)
    db.commit()
    steps = db.query(AgentWorkflowStep).filter(
        AgentWorkflowStep.workflow_run_id == run.id
    ).order_by(AgentWorkflowStep.sequence).all()
    return {
        "id": run.id, "occurrence_id": run.occurrence_id, "workflow_slug": run.workflow_slug,
        "status": run.status, "requested_by": run.requested_by,
        "created_at": run.created_at.isoformat(),
        "steps": [{
            "id": step.id, "step_key": step.step_key, "agent_slug": step.agent_slug,
            "sequence": step.sequence, "status": step.status,
            "requires_human_approval": step.requires_human_approval,
            "blocker": step.blocker, "agent_job_id": step.agent_job_id, "result": step.result,
        } for step in steps],
    }


@router.get("/readiness/occurrences/{occurrence_id}", dependencies=[Depends(require_orchestration_operator)])
def occurrence_readiness(occurrence_id: str, db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(ProgrammeOccurrence.id == occurrence_id).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    rundown = db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).first()
    run = db.query(AgentWorkflowRun).filter(
        AgentWorkflowRun.occurrence_id == occurrence.id
    ).order_by(AgentWorkflowRun.created_at.desc()).first()
    if run:
        _sync_workflow(db, run)
    db.commit()
    steps = db.query(AgentWorkflowStep).filter(
        AgentWorkflowStep.workflow_run_id == run.id
    ).order_by(AgentWorkflowStep.sequence).all() if run else []
    master = db.query(BroadcastMaster).filter(BroadcastMaster.occurrence_id == occurrence.id).first()
    blockers = [step.blocker for step in steps if step.blocker]
    return {
        "occurrence_id": occurrence.id, "programme_status": occurrence.status,
        "workflow_run_id": run.id if run else None,
        "workflow_status": run.status if run else "not_started",
        "rundown_id": rundown.id if rundown else None,
        "segment_count": db.query(RundownSegment).filter(RundownSegment.rundown_id == rundown.id).count() if rundown else 0,
        "broadcast_master_status": master.status if master else "not_assembled",
        "ready_for_broadcast": bool(master and master.status == "ready" and run and run.status == "completed"),
        "blockers": blockers,
        "steps": [{
            "key": step.step_key, "agent": step.agent_slug, "status": step.status,
            "requires_human_approval": step.requires_human_approval,
        } for step in steps],
    }
