from __future__ import annotations

import asyncio
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import APP_ENV, NEWSROOM_API_KEY, PUBLIC_DATA_PROVIDER, WHATSAPP_CHANNEL_URL
from app.db import get_db
from app.models import Programme, ProgrammeOccurrence
from app.orchestration_models import (
    AgentJob, BroadcastEvent, BroadcastMaster, BroadcastPublication,
    BroadcastRelease, LiveBroadcastSession,
)
from app.agent_runtime import enqueue_agent_job
from app.services.secret_store import encrypt_secret, decrypt_secret, secret_store_ready
from app.services.youtube import (
    YouTubeAPIError, get_live_stream_status, prepare_live_event,
    transition_live_event, verify_authorised_channel, youtube_oauth_configured,
)
from app.services.social_publisher import social_channel_readiness, configured_social_destinations
from app.services.public_data import call_public_rpc
from app.services.whatsapp_channel import build_channel_post, WhatsAppChannelDraftError

router = APIRouter(prefix="/api/broadcast", tags=["broadcast control and distribution"])


def require_broadcast_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Broadcast operator access is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


def _release(row: BroadcastRelease, programme_name: str | None = None) -> dict:
    return {
        "id": row.id, "occurrence_id": row.occurrence_id, "master_id": row.master_id,
        "programme": programme_name, "title": row.title, "description": row.description,
        "tags": row.tags, "status": row.status, "approved_by": row.approved_by,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "created_at": row.created_at.isoformat(),
    }


def _live_session(row: LiveBroadcastSession) -> dict:
    return {
        "id": row.id, "occurrence_id": row.occurrence_id, "master_id": row.master_id,
        "title": row.title, "status": row.status, "web_hls_url": row.web_hls_url,
        "youtube_broadcast_id": row.youtube_broadcast_id,
        "youtube_video_id": row.youtube_video_id,
        "youtube_watch_url": f"https://www.youtube.com/watch?v={row.youtube_video_id}" if row.youtube_video_id else None,
        "youtube_privacy_status": row.youtube_privacy_status,
        "youtube_lifecycle_status": row.youtube_lifecycle_status,
        "approved_by": row.approved_by,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "last_health_at": row.last_health_at.isoformat() if row.last_health_at else None,
        "last_error": row.last_error,
    }


class ReleaseCreate(BaseModel):
    master_id: str
    title: str = Field(min_length=4, max_length=240)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=30)


class ReleaseReview(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    approve: bool
    review_note: str = Field(default="", max_length=3000)


class LiveSessionCreate(BaseModel):
    release_id: str
    approved_by: str = Field(min_length=2, max_length=180)
    youtube_privacy_status: str = Field(default="unlisted", pattern=r"^(public|unlisted|private)$")


@router.get("/readiness", dependencies=[Depends(require_broadcast_operator)])
def broadcast_readiness():
    whatsapp_config = {
        "channel_url_configured": bool(WHATSAPP_CHANNEL_URL),
        "delivery_mode": "manual_channel_admin",
        "automatic_channel_posting_supported": False,
    }
    return {
        "public_media_directory_configured": bool(os.getenv("PUBLIC_MEDIA_DIR", "").strip()),
        "app_public_url_configured": bool(os.getenv("APP_PUBLIC_URL", "").strip()),
        "public_hls_base_url_configured": bool(os.getenv("PUBLIC_HLS_BASE_URL", "").strip()),
        "playout_service_configured": bool(os.getenv("PLAYOUT_SERVICE_URL", "").strip()),
        "playout_token_configured": bool(os.getenv("PLAYOUT_API_TOKEN", "").strip()),
        "mediamtx_publish_target_configured": bool(os.getenv("MEDIAMTX_PUBLISH_URL", "").strip()),
        "youtube_oauth_configured": youtube_oauth_configured(),
        "broadcast_secret_encryption_ready": secret_store_ready(),
        "live_broadcast_ready": bool(
            os.getenv("PUBLIC_HLS_BASE_URL", "").strip()
            and os.getenv("PLAYOUT_SERVICE_URL", "").strip()
            and os.getenv("PLAYOUT_API_TOKEN", "").strip()
        ),
        "youtube_live_ready": bool(youtube_oauth_configured() and secret_store_ready()),
        "social_channels": social_channel_readiness(),
        "whatsapp_channel": whatsapp_config,
        "note": "A live broadcast remains disabled until the operator has an approved programme release and has authorised the live start.",
    }


@router.get("/social/readiness", dependencies=[Depends(require_broadcast_operator)])
def social_channel_status():
    return {
        "channels": social_channel_readiness(),
        "configured_destinations": configured_social_destinations(),
        "approval_required": True,
        "note": "Only channels with configured credentials are queued after a named editor approves a broadcast release.",
    }


@router.get("/youtube/channel", dependencies=[Depends(require_broadcast_operator)])
def youtube_channel_status():
    if not youtube_oauth_configured():
        return {"connected": False, "reason": "YouTube OAuth credentials are not configured"}
    try:
        return verify_authorised_channel()
    except YouTubeAPIError as exc:
        return {"connected": False, "reason": str(exc)}


@router.post("/occurrences/{occurrence_id}/assemble", dependencies=[Depends(require_broadcast_operator)], status_code=202)
def queue_master_assembly(occurrence_id: str, requested_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    occurrence = db.query(ProgrammeOccurrence).filter(ProgrammeOccurrence.id == occurrence_id).first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    try:
        job = enqueue_agent_job(
            db, job_type="assemble_broadcast_master",
            target_type="programme_occurrence", target_id=occurrence.id,
            payload={"requested_by": requested_by},
            idempotency_key=f"broadcast-master:{occurrence.id}",
            priority=5,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"queued": True, "job_id": job.id, "status": job.status}


@router.get("/masters", dependencies=[Depends(require_broadcast_operator)])
def list_broadcast_masters(db: Session = Depends(get_db)):
    rows = db.query(BroadcastMaster).order_by(BroadcastMaster.created_at.desc()).limit(200).all()
    return [{
        "id": r.id, "occurrence_id": r.occurrence_id, "rundown_id": r.rundown_id,
        "asset_uri": r.asset_uri, "status": r.status, "duration_seconds": r.duration_seconds,
        "segment_count": r.segment_count, "checksum_sha256": r.checksum_sha256,
        "last_error": r.last_error,
    } for r in rows]


@router.post("/releases", dependencies=[Depends(require_broadcast_operator)], status_code=201)
def create_release(payload: ReleaseCreate, db: Session = Depends(get_db)):
    master = db.query(BroadcastMaster).filter(BroadcastMaster.id == payload.master_id).first()
    if not master:
        raise HTTPException(404, "Broadcast master not found")
    if master.status != "ready" or not master.asset_uri:
        raise HTTPException(409, "A fully assembled programme master is required")
    existing = db.query(BroadcastRelease).filter(BroadcastRelease.master_id == master.id).first()
    if existing:
        return {"created": False, **_release(existing)}
    row = BroadcastRelease(
        occurrence_id=master.occurrence_id, master_id=master.id,
        title=payload.title.strip(), description=payload.description.strip(),
        tags=[str(tag).strip()[:100] for tag in payload.tags if str(tag).strip()][:30],
        status="draft",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    db.add(BroadcastEvent(
        release_id=row.id, actor="operator", event_type="release_drafted",
        detail={"title": row.title},
    ))
    db.commit()
    return {"created": True, **_release(row)}


@router.get("/releases", dependencies=[Depends(require_broadcast_operator)])
def list_releases(status: str | None = None, db: Session = Depends(get_db)):
    from app.models import ProgrammeSlot
    query = db.query(BroadcastRelease, Programme.name).join(
        ProgrammeOccurrence, ProgrammeOccurrence.id == BroadcastRelease.occurrence_id
    ).join(
        ProgrammeSlot, ProgrammeSlot.id == ProgrammeOccurrence.slot_id
    ).join(
        Programme, Programme.id == ProgrammeSlot.programme_id
    )
    if status:
        query = query.filter(BroadcastRelease.status == status)
    rows = query.order_by(BroadcastRelease.created_at.desc()).limit(300).all()
    return [_release(row, name) for row, name in rows]


@router.post("/releases/{release_id}/review", dependencies=[Depends(require_broadcast_operator)])
def review_release(release_id: str, payload: ReleaseReview, db: Session = Depends(get_db)):
    row = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
    if not row:
        raise HTTPException(404, "Broadcast release not found")
    if row.status != "draft":
        raise HTTPException(409, "Only a draft release can be reviewed")
    row.status = "approved" if payload.approve else "rejected"
    if payload.approve:
        row.approved_by = payload.reviewer_name.strip()
        row.approved_at = datetime.now(timezone.utc)
    event = BroadcastEvent(
        release_id=row.id, actor=payload.reviewer_name.strip(),
        event_type="release_approved" if payload.approve else "release_rejected",
        detail={"review_note": payload.review_note.strip()},
    )
    db.add(event)
    db.commit()
    return {"reviewed": True, "release_id": row.id, "status": row.status, "approved_by": row.approved_by}


@router.post("/releases/{release_id}/publish", dependencies=[Depends(require_broadcast_operator)], status_code=202)
def publish_release(release_id: str, requested_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    row = db.query(BroadcastRelease).filter(BroadcastRelease.id == release_id).first()
    if not row:
        raise HTTPException(404, "Broadcast release not found")
    if row.status != "approved" or not row.approved_by:
        raise HTTPException(409, "A named editor must approve the broadcast release before publication")
    row.status = "publishing"
    jobs = []
    enabled_social = set(configured_social_destinations())
    targets = [("website", "publish_release_website")]
    if youtube_oauth_configured():
        targets.append(("youtube", "publish_release_youtube"))
    targets.extend([
        (destination, f"publish_release_{destination}")
        for destination in sorted(enabled_social)
    ])
    for destination, job_type in targets:
        publication = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == row.id,
            BroadcastPublication.destination == destination,
        ).first()
        if publication and publication.status == "published":
            continue
        if publication is None:
            publication = BroadcastPublication(release_id=row.id, destination=destination, status="queued")
            db.add(publication)
            db.flush()
        try:
            job = enqueue_agent_job(
                db, job_type=job_type, target_type="broadcast_release", target_id=row.id,
                payload={"requested_by": requested_by, "destination": destination},
                idempotency_key=f"broadcast-release:{row.id}:{destination}",
                priority=5,
            )
            jobs.append({"destination": destination, "job_id": job.id, "status": job.status})
        except ValueError as exc:
            publication.status = "blocked_configuration"
            publication.last_error = str(exc)[:1200]
    db.add(BroadcastEvent(
        release_id=row.id, actor=requested_by.strip(), event_type="release_publication_queued",
        detail={"destinations": [item["destination"] for item in jobs]},
    ))
    db.commit()
    return {
        "queued": True,
        "release_id": row.id,
        "status": row.status,
        "jobs": jobs,
        "not_configured": sorted({"x", "facebook", "instagram"} - enabled_social)
            + ([] if youtube_oauth_configured() else ["youtube"]),
    }


@router.get("/live/sessions", dependencies=[Depends(require_broadcast_operator)])
def list_live_sessions(db: Session = Depends(get_db)):
    rows = db.query(LiveBroadcastSession).order_by(LiveBroadcastSession.created_at.desc()).limit(100).all()
    return [_live_session(row) for row in rows]


@router.post("/live/sessions", dependencies=[Depends(require_broadcast_operator)], status_code=201)
def prepare_live_session(payload: LiveSessionCreate, db: Session = Depends(get_db)):
    release = db.query(BroadcastRelease).filter(BroadcastRelease.id == payload.release_id).first()
    if not release:
        raise HTTPException(404, "Broadcast release not found")
    if release.status != "approved" or not release.approved_by:
        raise HTTPException(409, "A named editor must approve the programme release before a live session can be prepared")
    master = db.query(BroadcastMaster).filter(BroadcastMaster.id == release.master_id).first()
    if not master or master.status != "ready" or not master.asset_uri:
        raise HTTPException(409, "An assembled programme master is required")
    hls_base = os.getenv("PUBLIC_HLS_BASE_URL", "").strip().rstrip("/")
    if not hls_base:
        raise HTTPException(503, "PUBLIC_HLS_BASE_URL must be configured before the website live player can be enabled")
    existing = db.query(LiveBroadcastSession).filter(
        LiveBroadcastSession.occurrence_id == release.occurrence_id
    ).first()
    if existing:
        return {"created": False, **_live_session(existing)}
    session = LiveBroadcastSession(
        occurrence_id=release.occurrence_id,
        master_id=master.id,
        title=release.title,
        status="prepared",
        web_hls_url=f"{hls_base}/234-news/live/index.m3u8",
        approved_by=payload.approved_by.strip(),
        approved_at=datetime.now(timezone.utc),
        youtube_privacy_status=payload.youtube_privacy_status,
        youtube_lifecycle_status="prepared" if youtube_oauth_configured() else "not_configured",
    )
    if youtube_oauth_configured():
        if not secret_store_ready():
            raise HTTPException(503, "BROADCAST_SECRETS_KEY is required to encrypt the YouTube stream key")
        try:
            live = prepare_live_event(
                title=release.title, description=release.description,
                scheduled_start=datetime.now(timezone.utc),
                privacy_status=payload.youtube_privacy_status,
            )
        except YouTubeAPIError as exc:
            raise HTTPException(502, f"YouTube live event preparation failed: {exc}") from exc
        session.youtube_broadcast_id = live["broadcast_id"]
        session.youtube_stream_id = live["stream_id"]
        session.youtube_video_id = live["video_id"]
        session.youtube_stream_target_ciphertext = encrypt_secret(live["ingest_target"])
        session.youtube_privacy_status = live["privacy_status"]
        session.youtube_lifecycle_status = "created"
    else:
        session.youtube_lifecycle_status = "not_configured"
        session.last_error = "YouTube OAuth is not connected; this session can only be prepared for the website output."
    db.add(session)
    db.flush()
    db.add(BroadcastEvent(
        session_id=session.id, release_id=release.id, actor=payload.approved_by.strip(),
        event_type="live_session_prepared",
        detail={"website_hls_ready": True, "youtube_prepared": bool(session.youtube_stream_target_ciphertext)},
    ))
    db.commit()
    return {"created": True, **_live_session(session), "youtube_connected": bool(session.youtube_stream_target_ciphertext)}


@router.post("/live/sessions/{session_id}/start", dependencies=[Depends(require_broadcast_operator)])
async def start_live_session(session_id: str, started_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    session = db.query(LiveBroadcastSession).filter(LiveBroadcastSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Live broadcast session not found")
    if session.status in {"live", "live_web_only", "starting"}:
        return {"started": False, "already_started": True, **_live_session(session)}
    if session.status != "prepared":
        raise HTTPException(409, f"Session cannot be started from status {session.status}")
    master = db.query(BroadcastMaster).filter(BroadcastMaster.id == session.master_id).first()
    if not master or not master.asset_uri:
        raise HTTPException(409, "Programme master is missing")
    media_root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve()
    prefix = "private://broadcast/masters/"
    if not master.asset_uri.startswith(prefix):
        raise HTTPException(409, "Programme master URI is invalid")
    filename = master.asset_uri[len(prefix):]
    if "/" in filename or "\\" in filename or filename in {"", ".", ".."}:
        raise HTTPException(409, "Programme master filename is invalid")
    master_path = (media_root / "masters" / filename).resolve()
    if master_path.parent != (media_root / "masters").resolve() or not master_path.is_file():
        raise HTTPException(404, "Programme master file is not present on the broadcast host")
    playout_url = os.getenv("PLAYOUT_SERVICE_URL", "").strip().rstrip("/")
    token = os.getenv("PLAYOUT_API_TOKEN", "").strip()
    if not playout_url or not token:
        raise HTTPException(503, "Private broadcast playout service is not configured")
    youtube_target = None
    if session.youtube_stream_target_ciphertext:
        try:
            youtube_target = decrypt_secret(session.youtube_stream_target_ciphertext)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
    session.status = "starting"
    session.last_error = None
    db.commit()
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            response = await client.post(
                f"{playout_url}/v1/start",
                json={
                    "session_id": session.id, "source_path": str(master_path),
                    "youtube_ingest_target": youtube_target,
                },
                headers=headers,
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        session.status = "failed"
        session.last_error = f"Playout engine failed to start: {type(exc).__name__}"
        db.commit()
        raise HTTPException(502, session.last_error) from exc

    youtube_state = "not_configured"
    if session.youtube_broadcast_id and session.youtube_stream_id:
        try:
            state = None
            for _ in range(10):
                state = await asyncio.to_thread(get_live_stream_status, session.youtube_stream_id)
                if state.get("stream_status") == "active":
                    break
                await asyncio.sleep(3)
            if state and state.get("stream_status") == "active":
                await asyncio.to_thread(transition_live_event, session.youtube_broadcast_id, "testing")
                await asyncio.to_thread(transition_live_event, session.youtube_broadcast_id, "live")
                youtube_state = "live"
            else:
                youtube_state = "connecting"
        except YouTubeAPIError as exc:
            youtube_state = "error"
            session.last_error = "YouTube stream is not yet live: " + str(exc)[:600]
    session.status = "live" if youtube_state == "live" else "live_web_only"
    session.youtube_lifecycle_status = youtube_state
    session.started_at = datetime.now(timezone.utc)
    session.last_health_at = session.started_at
    db.add(BroadcastEvent(
        session_id=session.id, actor=started_by.strip(), event_type="live_session_started",
        detail={"website_output": "started", "youtube_state": youtube_state},
    ))
    db.commit()
    return {
        "started": True, **_live_session(session),
        "website_stream": "started",
        "youtube_stream": youtube_state,
    }


@router.post("/live/sessions/{session_id}/check-youtube", dependencies=[Depends(require_broadcast_operator)])
async def check_youtube_live_session(session_id: str, checked_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    session = db.query(LiveBroadcastSession).filter(LiveBroadcastSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Live broadcast session not found")
    if session.status not in {"live", "live_web_only", "starting"}:
        raise HTTPException(409, "Only a prepared or active live session can be checked")
    if not session.youtube_stream_id or not session.youtube_broadcast_id:
        session.youtube_lifecycle_status = "not_configured"
        session.status = "live_web_only"
        db.commit()
        return {"website_stream": "live", "youtube_stream": "not_configured", **_live_session(session)}
    try:
        state = await asyncio.to_thread(get_live_stream_status, session.youtube_stream_id)
        stream_status = state.get("stream_status") or "inactive"
        if stream_status == "active" and session.youtube_lifecycle_status != "live":
            await asyncio.to_thread(transition_live_event, session.youtube_broadcast_id, "testing")
            await asyncio.to_thread(transition_live_event, session.youtube_broadcast_id, "live")
            session.youtube_lifecycle_status = "live"
            session.status = "live"
        elif stream_status == "active":
            session.youtube_lifecycle_status = "live"
            session.status = "live"
        else:
            session.youtube_lifecycle_status = "connecting"
            session.status = "live_web_only"
        session.last_error = None if stream_status == "active" else "Website stream is live; YouTube ingestion has not become active yet."
        session.last_health_at = datetime.now(timezone.utc)
        db.add(BroadcastEvent(
            session_id=session.id, actor=checked_by.strip(),
            event_type="youtube_stream_health_checked",
            detail={"stream_status": stream_status, "youtube_state": session.youtube_lifecycle_status},
        ))
        db.commit()
        return {
            "website_stream": "live", "youtube_stream": session.youtube_lifecycle_status,
            "stream_status": stream_status, **_live_session(session),
        }
    except YouTubeAPIError as exc:
        session.youtube_lifecycle_status = "error"
        session.status = "live_web_only"
        session.last_error = "YouTube check failed: " + str(exc)[:600]
        session.last_health_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(502, session.last_error) from exc


@router.post("/live/sessions/{session_id}/stop", dependencies=[Depends(require_broadcast_operator)])
async def stop_live_session(session_id: str, stopped_by: str = Query(min_length=2, max_length=180), db: Session = Depends(get_db)):
    session = db.query(LiveBroadcastSession).filter(LiveBroadcastSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Live broadcast session not found")
    playout_url = os.getenv("PLAYOUT_SERVICE_URL", "").strip().rstrip("/")
    token = os.getenv("PLAYOUT_API_TOKEN", "").strip()
    if playout_url and token and session.status in {"live", "live_web_only", "starting"}:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{playout_url}/v1/stop", json={"session_id": session.id},
                headers={"Authorization": f"Bearer {token}"},
            )
            if response.status_code not in {200, 404}:
                raise HTTPException(502, "The broadcast playout service did not confirm stop")
    if session.youtube_broadcast_id and youtube_oauth_configured():
        try:
            await asyncio.to_thread(transition_live_event, session.youtube_broadcast_id, "complete")
            session.youtube_lifecycle_status = "complete"
        except YouTubeAPIError as exc:
            session.last_error = "Website playout stopped; YouTube completion transition failed: " + str(exc)[:600]
    session.status = "ended"
    session.ended_at = datetime.now(timezone.utc)
    db.add(BroadcastEvent(
        session_id=session.id, actor=stopped_by.strip(), event_type="live_session_ended",
        detail={},
    ))
    db.commit()
    return {"stopped": True, **_live_session(session)}


class WhatsAppRelatedLink(BaseModel):
    label: str = Field(min_length=2, max_length=70)
    url: str = Field(min_length=8, max_length=2048)


class WhatsAppChannelDraftRequest(BaseModel):
    title: str = Field(min_length=4, max_length=220)
    summary: str = Field(min_length=10, max_length=900)
    category: str | None = Field(default=None, max_length=48)
    article_url: str | None = Field(default=None, max_length=2048)
    video_url: str | None = Field(default=None, max_length=2048)
    related_links: list[WhatsAppRelatedLink] = Field(default_factory=list, max_length=6)


@router.get("/whatsapp/channel-status")
def whatsapp_channel_status():
    return {
        "configured": bool(WHATSAPP_CHANNEL_URL),
        "channel_url": WHATSAPP_CHANNEL_URL or None,
        "delivery_mode": "manual_channel_admin",
        "automatic_channel_posting_supported": False,
        "note": (
            "The official WhatsApp Business Platform does not expose a public Channels publishing API. "
            "234 News prepares the channel-specific update; an authorised Channel admin posts it."
        ),
    }


@router.post("/whatsapp/channel-draft", dependencies=[Depends(require_broadcast_operator)])
def create_whatsapp_channel_draft(payload: WhatsAppChannelDraftRequest):
    try:
        return build_channel_post(
            title=payload.title,
            summary=payload.summary,
            category=payload.category,
            article_url=payload.article_url,
            video_url=payload.video_url,
            related_links=[item.model_dump() for item in payload.related_links],
        )
    except WhatsAppChannelDraftError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/public/live")
def public_live_status(db: Session = Depends(get_db)):
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        try:
            result = call_public_rpc("api_public_broadcast_live", {})
        except Exception as exc:
            raise HTTPException(503, "Public broadcast status is temporarily unavailable.") from exc
        return result if isinstance(result, dict) else {
            "live": False, "status": "offline", "title": "234 News Live",
            "web_hls_url": None, "youtube_watch_url": None,
        }
    session = db.query(LiveBroadcastSession).filter(
        LiveBroadcastSession.status.in_(("live", "live_web_only", "starting"))
    ).order_by(LiveBroadcastSession.started_at.desc()).first()
    if not session:
        return {"live": False, "status": "offline", "title": "234 News Live", "web_hls_url": None, "youtube_watch_url": None}
    return {
        "live": session.status in {"live", "live_web_only"},
        "status": session.status,
        "title": session.title,
        "web_hls_url": session.web_hls_url,
        "youtube_watch_url": f"https://www.youtube.com/watch?v={session.youtube_video_id}" if session.youtube_video_id else None,
        "started_at": session.started_at.isoformat() if session.started_at else None,
    }


@router.get("/public/releases")
def public_releases(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        try:
            result = call_public_rpc("api_public_broadcast_releases", {"p_limit": limit})
        except Exception as exc:
            raise HTTPException(503, "Public programme archive is temporarily unavailable.") from exc
        return result if isinstance(result, list) else []
    rows = db.query(BroadcastRelease).filter(
        BroadcastRelease.status.in_(("published", "partial"))
    ).order_by(BroadcastRelease.published_at.desc()).limit(limit * 2).all()
    output = []
    for release in rows:
        destinations = db.query(BroadcastPublication).filter(
            BroadcastPublication.release_id == release.id,
            BroadcastPublication.status == "published",
        ).all()
        # A partial release is public only when the website copy has actually succeeded.
        if not any(p.destination == "website" and p.public_url for p in destinations):
            continue
        output.append({
            "id": release.id, "title": release.title, "description": release.description,
            "published_at": release.published_at.isoformat() if release.published_at else None,
            "destinations": [{"destination": p.destination, "url": p.public_url} for p in destinations],
        })
        if len(output) >= limit:
            break
    return output
