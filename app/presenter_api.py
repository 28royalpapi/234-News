from __future__ import annotations

import os
import re
import secrets
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import APP_ENV, NEWSROOM_API_KEY
from app.db import get_db
from app.models import Programme, ProgrammeSlot, RundownEditorialReview, RundownSegment
from app.services.presenter_compositor import render_234_branding
from app.presenter_models import (
    PresenterEngine,
    PresenterEngineReview,
    PresenterAvatarReview,
    PresenterMediaReview,
    PresenterPlayoutChannel,
    PresenterPlayoutItem,
    PresenterProfile,
    PresenterProductionJob,
    PresenterPronunciation,
    PresenterPronunciationReview,
    PresenterVoiceReview,
    PresenterVoiceAudition,
)

router = APIRouter(prefix="/api/presenters", tags=["presenter production"])


def require_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Operator access key is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _profile(row: PresenterProfile) -> dict:
    return {
        "id": row.id, "slug": row.slug, "display_name": row.display_name,
        "voice_gender": row.voice_gender, "role": row.role,
        "default_language": row.default_language, "supported_languages": row.supported_languages,
        "candidate_engine_slug": row.candidate_engine_slug,
        "candidate_voice_preset": row.candidate_voice_preset,
        "voice_status": row.voice_status, "avatar_status": row.avatar_status,
        "avatar_asset_uri": row.avatar_asset_uri, "personality_brief": row.personality_brief,
        "active": row.active,
    }


def _engine(row: PresenterEngine) -> dict:
    return {
        "id": row.id, "slug": row.slug, "name": row.name, "engine_type": row.engine_type,
        "repository_url": row.repository_url, "model_url": row.model_url,
        "code_license": row.code_license, "weights_license": row.weights_license,
        "commercial_status": row.commercial_status,
        "supported_languages": row.supported_languages, "capabilities": row.capabilities,
        "evaluation_status": row.evaluation_status, "enabled": row.enabled, "notes": row.notes,
    }


class SlotAssignment(BaseModel):
    presenter_slug: str | None = None


class PronunciationCreate(BaseModel):
    language: str = Field(min_length=2, max_length=12)
    term: str = Field(min_length=1, max_length=240)
    pronunciation_text: str = Field(min_length=1, max_length=400)
    pronunciation_ipa: str | None = Field(default=None, max_length=400)
    usage_context: str = Field(default="", max_length=4000)
    source_reference: str = Field(default="", max_length=1200)


class PronunciationReviewRequest(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    decision: str
    native_speaker_checked: bool = False
    source_spelling_checked: bool = False
    audio_checked: bool = False
    review_note: str = Field(default="", max_length=3000)


class EngineClearanceRequest(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    decision: str
    code_license_checked: bool = False
    weights_license_checked: bool = False
    training_data_rights_checked: bool = False
    voice_identity_rights_checked: bool = False
    quality_audition_passed: bool = False
    review_note: str = Field(default="", max_length=4000)


class ProductionJobCreate(BaseModel):
    segment_id: str
    presenter_slug: str
    engine_slug: str | None = None
    language: str = Field(default="en", min_length=2, max_length=12)


class AvatarReviewRequest(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    decision: str
    original_synthetic_confirmed: bool = False
    usage_rights_confirmed: bool = False
    no_real_person_clone_confirmed: bool = False
    visual_quality_checked: bool = False
    review_note: str = Field(default="", max_length=4000)


class VoiceAuditionRequest(BaseModel):
    requested_by: str = Field(min_length=2, max_length=180)
    script_text: str = Field(min_length=30, max_length=1800)


class VoiceReviewRequest(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    engine_slug: str = Field(min_length=2, max_length=100)
    decision: str
    native_editor_checked: bool = False
    audio_quality_checked: bool = False
    pronunciation_checked: bool = False
    voice_identity_rights_checked: bool = False
    review_note: str = Field(default="", max_length=4000)


class MediaReviewRequest(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    decision: str
    pronunciation_checked: bool = False
    lip_sync_checked: bool = False
    presenter_identity_checked: bool = False
    graphics_checked: bool = False
    synthetic_disclosure_checked: bool = False
    media_rights_checked: bool = False
    review_note: str = Field(default="", max_length=4000)


class PlayoutItemCreate(BaseModel):
    channel_slug: str
    production_job_id: str
    position: int = Field(ge=1, le=10000)
    scheduled_at: datetime | None = None


@router.get("/readiness", dependencies=[Depends(require_operator)])
async def presenter_readiness(db: Session = Depends(get_db)):
    presenters = db.query(PresenterProfile).filter(PresenterProfile.active.is_(True)).count()
    total_slots = db.query(ProgrammeSlot).filter(ProgrammeSlot.active.is_(True)).count()
    assigned_slots = db.query(ProgrammeSlot).filter(
        ProgrammeSlot.active.is_(True), ProgrammeSlot.presenter.is_not(None), ProgrammeSlot.presenter != ""
    ).count()
    engines = db.query(PresenterEngine).all()
    approved_tts = [e for e in engines if e.engine_type == "tts" and e.enabled and e.commercial_status == "approved"]
    approved_voices = db.query(PresenterProfile).filter(PresenterProfile.voice_status == "approved", PresenterProfile.active.is_(True)).count()
    approved_avatars = db.query(PresenterProfile).filter(PresenterProfile.avatar_status == "approved", PresenterProfile.avatar_asset_uri.is_not(None), PresenterProfile.active.is_(True)).count()
    channel = db.query(PresenterPlayoutChannel).filter(
        PresenterPlayoutChannel.slug == "234-news-preview"
    ).first()
    tts_url = os.getenv("PRESENTER_TTS_URL", "").strip().rstrip("/")
    avatar_url = os.getenv("PRESENTER_AVATAR_URL", "").strip().rstrip("/")
    tts_worker_reachable = False
    tts_worker_model_loaded = False
    avatar_worker_reachable = False
    avatar_worker_cuda = False
    avatar_worker_checkpoints_ready = False
    if tts_url:
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                health = await client.get(f"{tts_url}/health")
                if health.status_code == 200:
                    tts_worker_reachable = True
                    tts_worker_model_loaded = bool(health.json().get("model_loaded"))
        except (httpx.HTTPError, ValueError):
            pass
    if avatar_url:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                avatar_health = await client.get(f"{avatar_url}/health")
                if avatar_health.status_code == 200:
                    avatar_worker_reachable = True
                    avatar_worker_cuda = bool(avatar_health.json().get("cuda_available"))
                    avatar_worker_checkpoints_ready = bool(avatar_health.json().get("checkpoints_ready"))
        except (httpx.HTTPError, ValueError):
            pass
    ffmpeg_value = os.getenv("PRESENTER_FFMPEG_PATH", "").strip()
    ffmpeg_available = bool(ffmpeg_value and (Path(ffmpeg_value).is_file() or shutil.which(ffmpeg_value)))
    return {
        "presenter_profiles_created": presenters == 3,
        "presenter_profiles": presenters,
        "active_schedule_slots": total_slots,
        "slots_with_presenter_assignment": assigned_slots,
        "slots_assignment_complete": total_slots > 0 and assigned_slots == total_slots,
        "commercially_cleared_tts_engines": len(approved_tts),
        "presenter_voices_auditioned_and_approved": approved_voices,
        "original_avatars_uploaded_and_approved": approved_avatars,
        "tts_runtime_configured": bool(tts_url),
        "tts_token_configured": bool(os.getenv("PRESENTER_TTS_TOKEN", "").strip()),
        "tts_worker_reachable": tts_worker_reachable,
        "tts_worker_model_loaded": tts_worker_model_loaded,
        "avatar_runtime_configured": bool(avatar_url),
        "avatar_worker_reachable": avatar_worker_reachable,
        "avatar_worker_cuda": avatar_worker_cuda,
        "avatar_worker_checkpoints_ready": avatar_worker_checkpoints_ready,
        "original_avatars_approved": approved_avatars == 3,
        "ffmpeg_available": ffmpeg_available,
        "preview_channel_connected": bool(channel and channel.enabled and channel.playback_url),
        "broadcast_ready": False,
        "blocking_note": "Voice auditions, native-language acceptance, original avatar assets, render-worker deployment, media review and an authorised stream are still required.",
    }


@router.get("", dependencies=[Depends(require_operator)])
def list_presenters(db: Session = Depends(get_db)):
    return [_profile(row) for row in db.query(PresenterProfile).order_by(PresenterProfile.slug).all()]


@router.get("/slots", dependencies=[Depends(require_operator)])
def list_presenter_slots(db: Session = Depends(get_db)):
    rows = db.query(ProgrammeSlot, Programme).join(
        Programme, Programme.id == ProgrammeSlot.programme_id
    ).filter(ProgrammeSlot.active.is_(True)).order_by(
        ProgrammeSlot.weekday, ProgrammeSlot.start_time, Programme.name
    ).all()
    profiles = {p.slug: p for p in db.query(PresenterProfile).all()}
    output = []
    for slot, programme in rows:
        profile = profiles.get(slot.presenter or "")
        output.append({
            "slot_id": slot.id, "programme_id": programme.id, "programme": programme.name,
            "programme_slug": programme.slug, "weekday": slot.weekday,
            "start_time": slot.start_time.isoformat(), "duration_minutes": slot.duration_minutes,
            "presenter_slug": slot.presenter,
            "presenter_name": profile.display_name if profile else None,
            "voice_status": profile.voice_status if profile else "unassigned",
            "format_notes": slot.format_notes,
        })
    return output


@router.patch("/slots/{slot_id}", dependencies=[Depends(require_operator)])
def assign_presenter_slot(slot_id: str, payload: SlotAssignment, db: Session = Depends(get_db)):
    slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Programme slot not found")
    if payload.presenter_slug is not None:
        presenter = db.query(PresenterProfile).filter(
            PresenterProfile.slug == payload.presenter_slug, PresenterProfile.active.is_(True)
        ).first()
        if not presenter:
            raise HTTPException(404, "Active presenter profile not found")
    slot.presenter = payload.presenter_slug
    db.commit()
    return {"updated": True, "slot_id": slot.id, "presenter_slug": slot.presenter}


@router.post("/{presenter_slug}/voice-audition", dependencies=[Depends(require_operator)])
async def generate_presenter_voice_audition(
    presenter_slug: str,
    payload: VoiceAuditionRequest,
    db: Session = Depends(get_db),
):
    presenter = db.query(PresenterProfile).filter(
        PresenterProfile.slug == presenter_slug,
        PresenterProfile.active.is_(True),
    ).first()
    if not presenter:
        raise HTTPException(404, "Active presenter profile not found")
    engine = db.query(PresenterEngine).filter(
        PresenterEngine.slug == presenter.candidate_engine_slug,
        PresenterEngine.engine_type == "tts",
    ).first()
    if not engine:
        raise HTTPException(409, "The presenter has no registered text-to-speech candidate")
    if engine.commercial_status == "rejected":
        raise HTTPException(409, "The candidate speech engine was rejected and cannot be auditioned")
    base_url = os.getenv("PRESENTER_TTS_URL", "").strip().rstrip("/")
    if not base_url:
        raise HTTPException(503, "No private presenter TTS worker is configured")
    headers = {}
    token = os.getenv("PRESENTER_TTS_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    approved_pronunciations = db.query(PresenterPronunciation).filter(
        PresenterPronunciation.language == "en",
        PresenterPronunciation.review_status == "approved",
    ).all()
    pronunciation_rules = [
        {"term": row.term, "pronunciation_text": row.pronunciation_text}
        for row in sorted(approved_pronunciations, key=lambda row: len(row.term), reverse=True)
    ]
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=15.0)) as client:
            response = await client.post(
                f"{base_url}/v1/audio",
                json={
                    "text": payload.script_text.strip(),
                    "language": "en",
                    "speaker": presenter.candidate_voice_preset,
                    "presenter_slug": presenter.slug,
                    "synthetic_disclosure": True,
                    "pronunciations": pronunciation_rules,
                },
                headers=headers,
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Voice audition failed at the private TTS worker: {type(exc).__name__}") from exc
    content_type = response.headers.get("content-type", "").lower()
    if not content_type.startswith("audio/") or not response.content:
        raise HTTPException(502, "TTS worker did not return a valid audio audition")
    audition_id = str(uuid4())
    digest = hashlib.sha256(response.content).hexdigest()
    folder = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")) / "auditions"
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{presenter.slug}-{audition_id}.wav"
    path = folder / filename
    path.write_bytes(response.content)
    row = PresenterVoiceAudition(
        id=audition_id,
        presenter_id=presenter.id,
        engine_id=engine.id,
        requested_by=payload.requested_by.strip(),
        language="en",
        voice_preset=presenter.candidate_voice_preset,
        script_text=payload.script_text.strip(),
        audio_asset_uri=f"private://presenters/auditions/{filename}",
        content_sha256=digest,
        generation_metadata={
            "engine_slug": engine.slug,
            "content_type": content_type,
            "audio_bytes": len(response.content),
            "pronunciation_overrides": len(pronunciation_rules),
            "generated_at": _utcnow().isoformat(),
            "purpose": "private_voice_audition_only",
            "broadcast_approved": False,
        },
    )
    db.add(row)
    db.commit()
    return FileResponse(
        path,
        media_type="audio/wav",
        filename=filename,
        headers={
            "X-234-Voice-Audition-ID": audition_id,
            "X-234-Presenter": presenter.slug,
            "X-234-Broadcast-Approved": "false",
        },
    )


@router.get("/{presenter_slug}/voice-auditions", dependencies=[Depends(require_operator)])
def list_presenter_voice_auditions(presenter_slug: str, db: Session = Depends(get_db)):
    presenter = db.query(PresenterProfile).filter(PresenterProfile.slug == presenter_slug).first()
    if not presenter:
        raise HTTPException(404, "Presenter profile not found")
    rows = db.query(PresenterVoiceAudition).filter(
        PresenterVoiceAudition.presenter_id == presenter.id
    ).order_by(PresenterVoiceAudition.created_at.desc()).limit(30).all()
    return [{
        "id": row.id,
        "requested_by": row.requested_by,
        "voice_preset": row.voice_preset,
        "script_text": row.script_text,
        "audio_asset_uri": row.audio_asset_uri,
        "content_sha256": row.content_sha256,
        "created_at": row.created_at.isoformat(),
        "broadcast_approved": False,
    } for row in rows]


@router.post("/{presenter_slug}/voice-review", dependencies=[Depends(require_operator)])
def review_presenter_voice(presenter_slug: str, payload: VoiceReviewRequest, db: Session = Depends(get_db)):
    presenter = db.query(PresenterProfile).filter(PresenterProfile.slug == presenter_slug).first()
    if not presenter:
        raise HTTPException(404, "Presenter profile not found")
    engine = db.query(PresenterEngine).filter(PresenterEngine.slug == payload.engine_slug).first()
    if not engine or engine.engine_type != "tts":
        raise HTTPException(404, "TTS engine not found")
    if presenter.candidate_engine_slug != engine.slug:
        raise HTTPException(409, "The selected engine is not the presenter's registered voice candidate")
    decision = payload.decision.strip().lower()
    if decision not in {"approve", "reject", "hold"}:
        raise HTTPException(422, "Decision must be approve, reject or hold")
    checks = (
        payload.native_editor_checked and payload.audio_quality_checked
        and payload.pronunciation_checked and payload.voice_identity_rights_checked
    )
    if decision == "approve":
        if not checks:
            raise HTTPException(422, "Voice approval requires native-editor, audio-quality, pronunciation and voice-rights checks")
        if not engine.enabled or engine.commercial_status != "approved":
            raise HTTPException(409, "The underlying TTS engine has not passed commercial clearance")
    db.add(PresenterVoiceReview(
        presenter_id=presenter.id, engine_id=engine.id, reviewer_name=payload.reviewer_name.strip(),
        decision=decision, native_editor_checked=payload.native_editor_checked,
        audio_quality_checked=payload.audio_quality_checked,
        pronunciation_checked=payload.pronunciation_checked,
        voice_identity_rights_checked=payload.voice_identity_rights_checked,
        review_note=payload.review_note.strip(),
    ))
    presenter.voice_status = "approved" if decision == "approve" else (
        "rejected" if decision == "reject" else "pending_audition"
    )
    presenter.updated_at = _utcnow()
    db.commit()
    return {"reviewed": True, "presenter_slug": presenter.slug, "voice_status": presenter.voice_status}


@router.post("/{presenter_slug}/avatar", dependencies=[Depends(require_operator)])
async def upload_presenter_avatar(
    presenter_slug: str,
    uploader_name: str = Form(min_length=2, max_length=180),
    originality_attested: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    presenter = db.query(PresenterProfile).filter(PresenterProfile.slug == presenter_slug).first()
    if not presenter:
        raise HTTPException(404, "Presenter profile not found")
    if not originality_attested:
        raise HTTPException(422, "Confirm that the submitted artwork is an original synthetic 234 News character")
    if file.content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(415, "Avatar artwork must be PNG, JPEG or WebP")
    content = await file.read(12 * 1024 * 1024 + 1)
    if len(content) > 12 * 1024 * 1024:
        raise HTTPException(413, "Avatar artwork must be 12 MB or smaller")
    valid_signature = (
        (file.content_type == "image/png" and content.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10])))
        or (file.content_type == "image/jpeg" and content.startswith(bytes([255, 216, 255])))
        or (file.content_type == "image/webp" and content.startswith(b"RIFF") and content[8:12] == b"WEBP")
    )
    if not valid_signature:
        raise HTTPException(415, "Image content does not match its declared media type")
    extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[file.content_type]
    filename = f"{presenter.slug}-{uuid4().hex}.{extension}"
    avatar_dir = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    (avatar_dir / filename).write_bytes(content)
    presenter.avatar_asset_uri = f"private://presenters/avatars/{filename}"
    presenter.avatar_status = "pending_originality_review"
    presenter.updated_at = _utcnow()
    db.commit()
    return {
        "uploaded": True, "presenter_slug": presenter.slug,
        "avatar_asset_uri": presenter.avatar_asset_uri,
        "avatar_status": presenter.avatar_status,
        "uploaded_by": uploader_name.strip(),
        "next_step": "A second reviewer must confirm originality, rights, no real-person cloning and image quality.",
    }


@router.post("/{presenter_slug}/avatar-review", dependencies=[Depends(require_operator)])
def review_presenter_avatar(presenter_slug: str, payload: AvatarReviewRequest, db: Session = Depends(get_db)):
    presenter = db.query(PresenterProfile).filter(PresenterProfile.slug == presenter_slug).first()
    if not presenter:
        raise HTTPException(404, "Presenter profile not found")
    if not presenter.avatar_asset_uri:
        raise HTTPException(409, "Upload an original avatar asset before review")
    decision = payload.decision.strip().lower()
    if decision not in {"approve", "reject", "hold"}:
        raise HTTPException(422, "Decision must be approve, reject or hold")
    checks = (
        payload.original_synthetic_confirmed and payload.usage_rights_confirmed
        and payload.no_real_person_clone_confirmed and payload.visual_quality_checked
    )
    if decision == "approve" and not checks:
        raise HTTPException(422, "Avatar approval requires originality, rights, no-real-person-clone and visual-quality checks")
    db.add(PresenterAvatarReview(
        presenter_id=presenter.id, reviewer_name=payload.reviewer_name.strip(), decision=decision,
        original_synthetic_confirmed=payload.original_synthetic_confirmed,
        usage_rights_confirmed=payload.usage_rights_confirmed,
        no_real_person_clone_confirmed=payload.no_real_person_clone_confirmed,
        visual_quality_checked=payload.visual_quality_checked,
        review_note=payload.review_note.strip(),
    ))
    presenter.avatar_status = "approved" if decision == "approve" else (
        "rejected" if decision == "reject" else "pending_editor_review"
    )
    presenter.updated_at = _utcnow()
    db.commit()
    return {"reviewed": True, "presenter_slug": presenter.slug, "avatar_status": presenter.avatar_status}


@router.get("/engines", dependencies=[Depends(require_operator)])
def list_presenter_engines(db: Session = Depends(get_db)):
    return [_engine(row) for row in db.query(PresenterEngine).order_by(
        PresenterEngine.engine_type, PresenterEngine.name
    ).all()]


@router.post("/engines/{engine_slug}/clearance", dependencies=[Depends(require_operator)])
def review_engine_clearance(engine_slug: str, payload: EngineClearanceRequest, db: Session = Depends(get_db)):
    engine = db.query(PresenterEngine).filter(PresenterEngine.slug == engine_slug).first()
    if not engine:
        raise HTTPException(404, "Presenter engine not found")
    decision = payload.decision.strip().lower()
    if decision not in {"approve", "reject", "hold"}:
        raise HTTPException(422, "Decision must be approve, reject or hold")
    checks = {
        "code licence": payload.code_license_checked,
        "weights licence": payload.weights_license_checked,
        "training-data rights": payload.training_data_rights_checked,
        "performer/voice identity rights": payload.voice_identity_rights_checked,
        "quality audition": payload.quality_audition_passed,
    }
    if decision == "approve":
        missing = [name for name, checked in checks.items() if not checked]
        if missing:
            raise HTTPException(422, "Commercial clearance requires all checks: " + ", ".join(missing))
    review = PresenterEngineReview(
        engine_id=engine.id, reviewer_name=payload.reviewer_name.strip(), decision=decision,
        code_license_checked=payload.code_license_checked,
        weights_license_checked=payload.weights_license_checked,
        training_data_rights_checked=payload.training_data_rights_checked,
        voice_identity_rights_checked=payload.voice_identity_rights_checked,
        quality_audition_passed=payload.quality_audition_passed,
        review_note=payload.review_note.strip(),
    )
    db.add(review)
    if decision == "approve":
        engine.commercial_status = "approved"
        engine.evaluation_status = "passed"
        engine.enabled = True
    elif decision == "reject":
        engine.commercial_status = "rejected"
        engine.evaluation_status = "failed"
        engine.enabled = False
    else:
        engine.commercial_status = "review_required"
        engine.enabled = False
    engine.updated_at = _utcnow()
    db.commit()
    return {"reviewed": True, "engine": _engine(engine)}


@router.get("/pronunciations", dependencies=[Depends(require_operator)])
def list_pronunciations(language: str | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(PresenterPronunciation)
    if language:
        query = query.filter(PresenterPronunciation.language == language)
    if status:
        query = query.filter(PresenterPronunciation.review_status == status)
    rows = query.order_by(PresenterPronunciation.language, PresenterPronunciation.term).limit(1000).all()
    return [{
        "id": r.id, "language": r.language, "term": r.term,
        "pronunciation_text": r.pronunciation_text, "pronunciation_ipa": r.pronunciation_ipa,
        "usage_context": r.usage_context, "source_reference": r.source_reference,
        "review_status": r.review_status, "approved_by": r.approved_by,
        "approved_at": r.approved_at.isoformat() if r.approved_at else None,
    } for r in rows]


@router.post("/pronunciations", dependencies=[Depends(require_operator)])
def create_pronunciation(payload: PronunciationCreate, db: Session = Depends(get_db)):
    normalized = re.sub(r"\s+", " ", payload.term.strip().casefold())
    existing = db.query(PresenterPronunciation).filter(
        PresenterPronunciation.language == payload.language,
        PresenterPronunciation.term_normalized == normalized,
    ).first()
    if existing:
        raise HTTPException(409, "A pronunciation record already exists for this language and term")
    row = PresenterPronunciation(
        language=payload.language.strip().lower(), term=payload.term.strip(),
        term_normalized=normalized, pronunciation_text=payload.pronunciation_text.strip(),
        pronunciation_ipa=payload.pronunciation_ipa, usage_context=payload.usage_context.strip(),
        source_reference=payload.source_reference.strip(),
        review_status="pending_native_review",
    )
    db.add(row)
    db.commit()
    return {"created": True, "id": row.id, "review_status": row.review_status}


@router.post("/pronunciations/{pronunciation_id}/review", dependencies=[Depends(require_operator)])
def review_pronunciation(pronunciation_id: str, payload: PronunciationReviewRequest, db: Session = Depends(get_db)):
    row = db.query(PresenterPronunciation).filter(PresenterPronunciation.id == pronunciation_id).first()
    if not row:
        raise HTTPException(404, "Pronunciation record not found")
    decision = payload.decision.strip().lower()
    if decision not in {"approve", "reject", "hold"}:
        raise HTTPException(422, "Decision must be approve, reject or hold")
    if decision == "approve" and not (
        payload.native_speaker_checked and payload.source_spelling_checked and payload.audio_checked
    ):
        raise HTTPException(422, "Approval requires a native-speaker, source-spelling and audio check")
    db.add(PresenterPronunciationReview(
        pronunciation_id=row.id, reviewer_name=payload.reviewer_name.strip(), decision=decision,
        native_speaker_checked=payload.native_speaker_checked,
        source_spelling_checked=payload.source_spelling_checked,
        audio_checked=payload.audio_checked, review_note=payload.review_note.strip(),
    ))
    if decision == "approve":
        row.review_status = "approved"
        row.approved_by = payload.reviewer_name.strip()
        row.approved_at = _utcnow()
    elif decision == "reject":
        row.review_status = "rejected"
        row.approved_by = None
        row.approved_at = None
    else:
        row.review_status = "pending_native_review"
    db.commit()
    return {"reviewed": True, "id": row.id, "review_status": row.review_status}


@router.post("/jobs", dependencies=[Depends(require_operator)])
def create_production_job(payload: ProductionJobCreate, db: Session = Depends(get_db)):
    segment = db.query(RundownSegment).filter(RundownSegment.id == payload.segment_id).first()
    if not segment:
        raise HTTPException(404, "Rundown segment not found")
    narration = (segment.narration or "").strip()
    if len(narration) < 20:
        raise HTTPException(409, "Presenter production requires a complete, non-empty approved narration script")
    latest_review = db.query(RundownEditorialReview).filter(
        RundownEditorialReview.rundown_id == segment.rundown_id
    ).order_by(RundownEditorialReview.created_at.desc()).first()
    if not latest_review or latest_review.decision != "approved":
        raise HTTPException(409, "The containing rundown has no approved editorial review")
    review_checks = (
        latest_review.timing_checked and latest_review.script_checked
        and latest_review.source_evidence_checked and latest_review.visual_rights_checked
        and latest_review.guest_booking_checked
    )
    if not review_checks:
        raise HTTPException(409, "The approved rundown review is missing one or more production checks")
    presenter = db.query(PresenterProfile).filter(
        PresenterProfile.slug == payload.presenter_slug, PresenterProfile.active.is_(True)
    ).first()
    if not presenter:
        raise HTTPException(404, "Active synthetic presenter profile not found")
    engine_slug = payload.engine_slug or presenter.candidate_engine_slug
    engine = db.query(PresenterEngine).filter(PresenterEngine.slug == engine_slug).first()
    if not engine or engine.engine_type != "tts":
        raise HTTPException(404, "Text-to-speech engine not found")
    if payload.language not in (engine.supported_languages or []):
        raise HTTPException(409, f"Selected engine is not registered for language {payload.language}")
    previous = db.query(func.max(PresenterProductionJob.revision)).filter(
        PresenterProductionJob.rundown_segment_id == segment.id
    ).scalar() or 0
    engine_cleared = engine.enabled and engine.commercial_status == "approved"
    voice_cleared = presenter.voice_status == "approved"
    job_status = "queued_for_audio_generation" if engine_cleared and voice_cleared else (
        "blocked_engine_clearance" if not engine_cleared else "blocked_voice_audition"
    )
    job = PresenterProductionJob(
        rundown_segment_id=segment.id, presenter_id=presenter.id, engine_id=engine.id,
        revision=int(previous) + 1, language=payload.language,
        narration_snapshot=narration, voice_preset_snapshot=presenter.candidate_voice_preset,
        status=job_status,
        last_error=None if job_status == "queued_for_audio_generation" else (
            "The selected TTS engine has not passed commercial, training-data, voice-rights and quality clearance."
            if not engine_cleared else "This presenter voice has not passed an individual native-editor audition."
        ),
    )
    db.add(job)
    db.commit()
    return {
        "created": True, "job_id": job.id, "status": job.status,
        "blocked_reason": job.last_error, "synthetic_presenter": presenter.slug,
    }


@router.post("/jobs/{job_id}/render", dependencies=[Depends(require_operator)])
async def render_production_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(PresenterProductionJob).filter(PresenterProductionJob.id == job_id).first()
    if not job:
        raise HTTPException(404, "Presenter production job not found")
    if job.status != "queued_for_audio_generation":
        raise HTTPException(409, f"Job is not renderable in its current state: {job.status}")
    engine = db.query(PresenterEngine).filter(PresenterEngine.id == job.engine_id).first()
    presenter = db.query(PresenterProfile).filter(PresenterProfile.id == job.presenter_id).first()
    if not engine or not engine.enabled or engine.commercial_status != "approved":
        raise HTTPException(409, "Selected TTS engine is not commercially cleared")
    base_url = os.getenv("PRESENTER_TTS_URL", "").strip().rstrip("/")
    if not base_url:
        raise HTTPException(503, "No self-hosted presenter TTS service is configured")
    media_root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters"))
    audio_dir = media_root / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{job.id}-r{job.revision}.wav"
    audio_path = audio_dir / filename
    headers = {}
    token = os.getenv("PRESENTER_TTS_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=15.0)) as client:
            approved_pronunciations = db.query(PresenterPronunciation).filter(
                PresenterPronunciation.language == job.language,
                PresenterPronunciation.review_status == "approved",
            ).all()
            pronunciation_rules = [
                {"term": row.term, "pronunciation_text": row.pronunciation_text}
                for row in sorted(approved_pronunciations, key=lambda row: len(row.term), reverse=True)
            ]
            response = await client.post(
                f"{base_url}/v1/audio",
                json={
                    "text": job.narration_snapshot, "language": job.language,
                    "speaker": job.voice_preset_snapshot, "presenter_slug": presenter.slug,
                    "synthetic_disclosure": True, "pronunciations": pronunciation_rules,
                },
                headers=headers,
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        job.status = "audio_generation_failed"
        job.last_error = str(exc)[:3000]
        job.updated_at = _utcnow()
        db.commit()
        raise HTTPException(502, "Presenter TTS service failed; the error was recorded for the operator")
    content_type = response.headers.get("content-type", "").lower()
    if not content_type.startswith("audio/"):
        job.status = "audio_generation_failed"
        job.last_error = "TTS service did not return an audio media type"
        job.updated_at = _utcnow()
        db.commit()
        raise HTTPException(502, "Presenter TTS service returned an unexpected response")
    audio_path.write_bytes(response.content)
    job.audio_asset_uri = f"private://presenters/audio/{filename}"
    job.generation_metadata = {
        "tts_engine": engine.slug, "content_type": content_type,
        "audio_bytes": len(response.content), "pronunciation_overrides": len(pronunciation_rules),
        "audio_generated_at": _utcnow().isoformat(),
    }
    avatar_url = os.getenv("PRESENTER_AVATAR_URL", "").strip().rstrip("/")
    if not avatar_url or not presenter.avatar_asset_uri or presenter.avatar_status != "approved":
        job.status = "audio_generated_waiting_for_avatar"
        job.updated_at = _utcnow()
        db.commit()
        return JSONResponse(status_code=202, content={
            "job_id": job.id, "status": job.status,
            "audio_asset_uri": job.audio_asset_uri,
            "next_requirement": "A self-hosted avatar renderer and an individually reviewed original synthetic avatar asset are required to produce the video.",
        })

    video_dir = media_root / "video"
    staging_dir = media_root / "staging"
    video_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    raw_video = staging_dir / f"{job.id}-r{job.revision}-raw.mp4"
    final_video = video_dir / f"{job.id}-r{job.revision}.mp4"
    avatar_headers = {}
    avatar_token = os.getenv("PRESENTER_AVATAR_TOKEN", "").strip()
    if avatar_token:
        avatar_headers["Authorization"] = f"Bearer {avatar_token}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=20.0)) as client:
            avatar_response = await client.post(
                f"{avatar_url}/v1/render",
                files={"audio": (filename, response.content, "audio/wav")},
                data={
                    "presenter_slug": presenter.slug,
                    "presenter_display_name": presenter.display_name,
                    "synthetic_disclosure": "AI-GENERATED PRESENTER",
                    "original_avatar_asset_uri": presenter.avatar_asset_uri,
                },
                headers=avatar_headers,
            )
            avatar_response.raise_for_status()
    except httpx.HTTPError as exc:
        job.status = "avatar_render_failed"
        job.last_error = str(exc)[:3000]
        job.updated_at = _utcnow()
        db.commit()
        raise HTTPException(502, "Avatar renderer failed; the failure was recorded")
    avatar_type = avatar_response.headers.get("content-type", "").lower()
    if not avatar_type.startswith("video/"):
        job.status = "avatar_render_failed"
        job.last_error = "Avatar renderer did not return a video media type"
        job.updated_at = _utcnow()
        db.commit()
        raise HTTPException(502, "Avatar renderer returned an unexpected response")
    raw_video.write_bytes(avatar_response.content)
    job.generation_metadata = {
        **(job.generation_metadata or {}),
        "avatar_renderer": avatar_url,
        "avatar_content_type": avatar_type,
        "raw_video_bytes": len(avatar_response.content),
        "avatar_rendered_at": _utcnow().isoformat(),
    }
    ffmpeg_value = os.getenv("PRESENTER_FFMPEG_PATH", "").strip()
    ffmpeg_path = ffmpeg_value if ffmpeg_value and (Path(ffmpeg_value).is_file() or shutil.which(ffmpeg_value)) else shutil.which("ffmpeg")
    if not ffmpeg_path:
        job.video_asset_uri = f"private://presenters/staging/{raw_video.name}"
        job.status = "video_rendered_waiting_for_branding"
        job.updated_at = _utcnow()
        db.commit()
        return JSONResponse(status_code=202, content={
            "job_id": job.id, "status": job.status,
            "video_asset_uri": job.video_asset_uri,
            "next_requirement": "FFmpeg must apply the 234 News lower-third, programme identity and permanent synthetic-presenter disclosure.",
        })
    segment = db.query(RundownSegment).filter(RundownSegment.id == job.rundown_segment_id).first()
    try:
        render_234_branding(
            raw_video, final_video, headline=segment.title if segment else "234 News",
            presenter_name=presenter.display_name, programme_name="234 NEWS",
            ffmpeg_path=ffmpeg_path,
        )
    except Exception as exc:
        job.status = "branding_failed"
        job.last_error = f"{type(exc).__name__}: {exc}"[:3000]
        job.updated_at = _utcnow()
        db.commit()
        raise HTTPException(502, "234 News video branding failed; the failure was recorded")
    job.video_asset_uri = f"private://presenters/video/{final_video.name}"
    job.status = "video_rendered_pending_review"
    job.generation_metadata = {
        **(job.generation_metadata or {}),
        "branded_video_bytes": final_video.stat().st_size,
        "branded_at": _utcnow().isoformat(),
    }
    job.updated_at = _utcnow()
    db.commit()
    return JSONResponse(status_code=202, content={
        "job_id": job.id, "status": job.status,
        "audio_asset_uri": job.audio_asset_uri, "video_asset_uri": job.video_asset_uri,
        "next_requirement": "An editor must review pronunciation, lip sync, presenter identity, graphics, synthetic disclosure and media rights.",
    })


@router.post("/jobs/{job_id}/review", dependencies=[Depends(require_operator)])
def review_production_media(job_id: str, payload: MediaReviewRequest, db: Session = Depends(get_db)):
    job = db.query(PresenterProductionJob).filter(PresenterProductionJob.id == job_id).first()
    if not job:
        raise HTTPException(404, "Presenter production job not found")
    decision = payload.decision.strip().lower()
    if decision not in {"approve", "reject", "hold"}:
        raise HTTPException(422, "Decision must be approve, reject or hold")
    required = {
        "pronunciation": payload.pronunciation_checked,
        "lip synchronisation": payload.lip_sync_checked,
        "presenter identity": payload.presenter_identity_checked,
        "graphics": payload.graphics_checked,
        "synthetic-presenter disclosure": payload.synthetic_disclosure_checked,
        "media rights": payload.media_rights_checked,
    }
    if decision == "approve":
        missing = [name for name, checked in required.items() if not checked]
        if missing:
            raise HTTPException(422, "Approval requires checks for: " + ", ".join(missing))
        if not job.video_asset_uri:
            raise HTTPException(409, "A rendered video asset is required before media approval")
    db.add(PresenterMediaReview(
        job_id=job.id, reviewer_name=payload.reviewer_name.strip(), decision=decision,
        pronunciation_checked=payload.pronunciation_checked,
        lip_sync_checked=payload.lip_sync_checked,
        presenter_identity_checked=payload.presenter_identity_checked,
        graphics_checked=payload.graphics_checked,
        synthetic_disclosure_checked=payload.synthetic_disclosure_checked,
        media_rights_checked=payload.media_rights_checked,
        review_note=payload.review_note.strip(),
    ))
    if decision == "approve":
        job.status = "approved_for_playout"
    elif decision == "reject":
        job.status = "media_rejected"
    else:
        job.status = "media_review_required"
    job.updated_at = _utcnow()
    db.commit()
    return {"reviewed": True, "job_id": job.id, "status": job.status}


@router.get("/channels", dependencies=[Depends(require_operator)])
def list_playout_channels(db: Session = Depends(get_db)):
    rows = db.query(PresenterPlayoutChannel).order_by(PresenterPlayoutChannel.display_name).all()
    return [{
        "slug": r.slug, "display_name": r.display_name, "status": r.status,
        "enabled": r.enabled, "playback_url": r.playback_url,
    } for r in rows]


@router.get("/playout", dependencies=[Depends(require_operator)])
def list_playout_queue(channel_slug: str = "234-news-preview", db: Session = Depends(get_db)):
    channel = db.query(PresenterPlayoutChannel).filter(
        PresenterPlayoutChannel.slug == channel_slug
    ).first()
    if not channel:
        raise HTTPException(404, "Playout channel not found")
    rows = db.query(PresenterPlayoutItem, PresenterProductionJob, PresenterProfile).join(
        PresenterProductionJob, PresenterProductionJob.id == PresenterPlayoutItem.production_job_id
    ).join(PresenterProfile, PresenterProfile.id == PresenterProductionJob.presenter_id).filter(
        PresenterPlayoutItem.channel_id == channel.id
    ).order_by(PresenterPlayoutItem.position).all()
    return [{
        "id": item.id, "position": item.position,
        "scheduled_at": item.scheduled_at.isoformat() if item.scheduled_at else None,
        "status": item.status, "job_id": job.id, "video_asset_uri": job.video_asset_uri,
        "presenter": presenter.display_name,
    } for item, job, presenter in rows]


@router.post("/playout", dependencies=[Depends(require_operator)])
def add_playout_item(payload: PlayoutItemCreate, db: Session = Depends(get_db)):
    channel = db.query(PresenterPlayoutChannel).filter(
        PresenterPlayoutChannel.slug == payload.channel_slug
    ).first()
    if not channel:
        raise HTTPException(404, "Playout channel not found")
    if not channel.enabled:
        raise HTTPException(409, "Playout channel is not connected and enabled")
    job = db.query(PresenterProductionJob).filter(
        PresenterProductionJob.id == payload.production_job_id
    ).first()
    if not job or job.status != "approved_for_playout" or not job.video_asset_uri:
        raise HTTPException(409, "Only approved, rendered presenter videos can enter playout")
    collision = db.query(PresenterPlayoutItem).filter(
        PresenterPlayoutItem.channel_id == channel.id,
        PresenterPlayoutItem.position == payload.position,
    ).first()
    if collision:
        raise HTTPException(409, "That playout position is already occupied")
    row = PresenterPlayoutItem(
        channel_id=channel.id, production_job_id=job.id,
        position=payload.position, scheduled_at=payload.scheduled_at,
    )
    db.add(row)
    db.commit()
    return {"queued": True, "item_id": row.id, "status": row.status}
