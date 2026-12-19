from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
import httpx
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import APP_ENV, APP_PUBLIC_URL, LIVEKIT_PUBLIC_URL, MEETING_PROVIDER, NEWSROOM_API_KEY
from app.db import get_db
from app.services.guest_discovery import discover_professional_candidates, verify_public_professional_email_on_source
from app.services.guest_mailbox import fetch_unread_guest_replies, mark_guest_reply_seen
from app.services.guest_research import guest_research_messages, validate_guest_profile_payload
from app.services.llm_provider import get_structured_provider
from app.services.meeting_provider import get_meeting_provider
from app.config import OLLAMA_TIMEOUT_SECONDS
from app.services.guest_relations import (
    build_invitation_body, canonical_contact_hash, classify_guest_reply,
    guest_reply_requires_human_review, invitation_send_reconciliation_status,
    is_public_https_source, send_smtp_message, validate_public_professional_email,
)

router = APIRouter(prefix="/api/guest-relations", tags=["guest-relations"])

def require_guest_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Operator access key is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")

GuestSource = dict
class GuestSourceInput(BaseModel):
    source_type: str = Field(pattern=r"^(official_profile|institution_directory|academic_profile|publication|book|conference|previous_interview|company_profile|government_profile|other)$")
    source_url: str = Field(min_length=12, max_length=1500)
    publisher: str | None = Field(default=None, max_length=300)
    title: str | None = Field(default=None, max_length=1000)
    excerpt: str = Field(default="", max_length=5000)
    supports_claim: str = Field(default="", max_length=2000)
    published_at: datetime | None = None

    @field_validator("source_url")
    @classmethod
    def secure_source(cls, value: str) -> str:
        if not is_public_https_source(value):
            raise ValueError("A public HTTPS source URL is required")
        return value

class GuestContactInput(BaseModel):
    method_type: str = Field(pattern=r"^(professional_email|official_contact_form|institutional_phone|professional_profile)$")
    contact_value: str = Field(min_length=4, max_length=1500)
    source_url: str = Field(min_length=12, max_length=1500)
    classification: str = Field(pattern=r"^(public_professional|official_institutional_route)$")

    @field_validator("source_url")
    @classmethod
    def secure_source(cls, value: str) -> str:
        if not is_public_https_source(value):
            raise ValueError("A public HTTPS contact-source URL is required")
        return value

class GuestCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=240)
    professional_title: str | None = Field(default=None, max_length=240)
    current_organisation: str | None = Field(default=None, max_length=300)
    primary_expertise: str | None = Field(default=None, max_length=240)
    expertise_areas: list[str] = Field(default_factory=list, max_length=30)
    discovery_query: str | None = Field(default=None, max_length=1000)
    relevance_score: float = Field(default=0, ge=0, le=100)
    suitability_reason: str = Field(min_length=10, max_length=4000)
    profile_url: str | None = Field(default=None, max_length=1500)
    sources: list[GuestSourceInput] = Field(min_length=1, max_length=30)
    contacts: list[GuestContactInput] = Field(default_factory=list, max_length=10)

    @field_validator("profile_url")
    @classmethod
    def secure_profile(cls, value: str | None) -> str | None:
        if value and not is_public_https_source(value):
            raise ValueError("Profile URL must be a public HTTPS URL")
        return value

class InvitationCreate(BaseModel):
    guest_id: str
    contact_method_id: str
    programme_id: str
    occurrence_id: str | None = None
    topic: str = Field(min_length=10, max_length=3000)
    proposed_start_at: datetime
    duration_minutes: int = Field(default=20, ge=5, le=240)
    format: str = Field(default="remote", pattern=r"^(remote|in_person|pre_recorded|panel)$")
    recording_notice: str = Field(min_length=20, max_length=1500)

class InvitationApproval(BaseModel):
    approved_by: str = Field(min_length=2, max_length=180)

class InvitationSendReconciliation(BaseModel):
    decision: str = Field(pattern=r"^(confirm_sent|confirm_not_sent)$")
    reviewed_by: str = Field(min_length=2, max_length=180)
    mail_system_checked: bool = False
    review_note: str = Field(min_length=10, max_length=1500)

class GuestResponseInput(BaseModel):
    invitation_id: str
    provider_message_id: str = Field(min_length=3, max_length=500)
    thread_id: str | None = Field(default=None, max_length=500)
    subject: str | None = Field(default=None, max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    received_at: datetime | None = None
    proposed_times: list[str] = Field(default_factory=list, max_length=10)

class GuestResponseReview(BaseModel):
    intent: str = Field(pattern=r"^(acceptance|decline|reschedule|request_information|delegate|meeting_format_question|unsubscribe|bounce|needs_human_review)$")
    reviewed_by: str = Field(min_length=2, max_length=180)
    review_note: str = Field(default="", max_length=1500)

class GuestTimeOptions(BaseModel):
    interview_id: str
    available_starts: list[datetime] = Field(min_length=1, max_length=10)
    recorded_by: str = Field(min_length=2, max_length=180)

class InterviewCreate(BaseModel):
    guest_id: str
    programme_id: str
    occurrence_id: str | None = None
    invitation_id: str
    topic: str = Field(min_length=10, max_length=3000)
    proposed_start_at: datetime
    duration_minutes: int = Field(default=20, ge=5, le=240)
    format: str = Field(default="remote", pattern=r"^(remote|in_person|pre_recorded|panel)$")
    backup_title: str = Field(min_length=5, max_length=300)
    backup_rundown: list[dict] = Field(default_factory=list, max_length=20)
    fallback_after_minutes: int = Field(default=5, ge=1, le=60)

class GuestConfirmation(BaseModel):
    response_id: str
    accepted_start_at: datetime

class InterviewApproval(BaseModel):
    approved_by: str = Field(min_length=2, max_length=180)

class MeetingRoomRequest(BaseModel):
    max_participants: int = Field(default=6, ge=2, le=20)

class AttendanceUpdate(BaseModel):
    status: str = Field(pattern=r"^(waiting_for_guest|joined|connection_problems|temporarily_disconnected|absent|cancelled|in_progress|completed)$")
    note: str | None = Field(default=None, max_length=1000)

@router.get("/summary", dependencies=[Depends(require_guest_operator)])
def guest_summary(db: Session = Depends(get_db)):
    guests = db.execute(text("select relationship_status, count(*)::int as n from public.guests group by relationship_status")).mappings().all()
    invitations = db.execute(text("select status, count(*)::int as n from public.guest_invitations group by status")).mappings().all()
    interviews = db.execute(text("select status, count(*)::int as n from public.interviews group by status")).mappings().all()
    try:
        provider = get_meeting_provider()
        meeting_configured = bool(provider and getattr(provider, "configured", True))
        meeting_provider_name = provider.name if provider else "disabled"
    except RuntimeError:
        meeting_configured = False
        meeting_provider_name = MEETING_PROVIDER or "unsupported"
    return {
        "guests": {row["relationship_status"]: row["n"] for row in guests},
        "invitations": {row["status"]: row["n"] for row in invitations},
        "interviews": {row["status"]: row["n"] for row in interviews},
        "email": {
            "provider": "SMTP/IMAP adapter",
            "smtp_configured": all(os.getenv(key) for key in ("GUEST_SMTP_HOST","GUEST_SMTP_USER","GUEST_SMTP_PASSWORD","GUEST_SMTP_FROM")),
            "imap_configured": all(os.getenv(key) for key in ("GUEST_IMAP_HOST","GUEST_IMAP_USER","GUEST_IMAP_PASSWORD")),
        },
        "meetings": {"provider": meeting_provider_name, "configured": meeting_configured, "public_app_url_configured": bool(APP_PUBLIC_URL)},
        "automation_boundary": "Discovery and drafting are not outreach. Invitations are sent only after individual editorial approval and an explicitly configured SMTP connection.",
    }

@router.get("/discover", dependencies=[Depends(require_guest_operator)])
async def discover_guests(
    topic: str = Query(min_length=3, max_length=500),
    expertise: str = Query(min_length=3, max_length=300),
    limit: int = Query(default=8, ge=1, le=12),
):
    try:
        return await discover_professional_candidates(topic, expertise, limit)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Guest discovery search failed: {exc}") from exc

@router.post("/guests/{guest_id}/research", dependencies=[Depends(require_guest_operator)])
async def research_guest_profile(guest_id: str, db: Session = Depends(get_db)):
    guest = db.execute(text("select * from public.guests where id=:id"), {"id": guest_id}).mappings().first()
    if not guest:
        raise HTTPException(404, "Guest not found")
    sources = db.execute(text("""
        select id,source_type,source_url,publisher,title,published_at,retrieved_at,
               excerpt,supports_claim
        from public.guest_sources where guest_id=:id order by retrieved_at desc limit 30
    """), {"id": guest_id}).mappings().all()
    if not sources:
        raise HTTPException(409, "Add at least one public professional source before researching this guest.")
    provider = get_structured_provider()
    if provider is None:
        return {
            "status": "awaiting_ai_model",
            "source_count": len(sources),
            "detail": "The local AI model is not configured on a persistent newsroom host. No profile was invented or generated.",
        }
    try:
        async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT_SECONDS) as client:
            parsed = await provider.complete_json(
                client,
                guest_research_messages(dict(guest), [dict(source) for source in sources]),
                temperature=0.1,
            )
        validated = validate_guest_profile_payload(
            parsed, {str(source["id"]) for source in sources}
        )
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(502, f"Guest research could not be validated: {str(exc)[:800]}") from exc
    import json
    now = datetime.now(timezone.utc)
    db.execute(text("""
        insert into public.guest_research_profiles
          (guest_id,biography,biography_source_ids,relevance_source_ids,qualifications,
           professional_experience,published_work,previous_public_interviews,
           relevance_explanation,recommended_questions,reporting_gaps,research_status,
           last_researched_at,updated_at)
        values (:id,:bio,cast(:bio_sources as jsonb),cast(:relevance_sources as jsonb),
           cast(:qualifications as jsonb),cast(:experience as jsonb),cast(:work as jsonb),
           cast(:interviews as jsonb),:relevance,cast(:questions as jsonb),cast(:gaps as jsonb),
           'editor_review_required',:now,:now)
        on conflict (guest_id) do update set
          biography=excluded.biography,
          biography_source_ids=excluded.biography_source_ids,
          relevance_source_ids=excluded.relevance_source_ids,
          qualifications=excluded.qualifications,
          professional_experience=excluded.professional_experience,
          published_work=excluded.published_work,
          previous_public_interviews=excluded.previous_public_interviews,
          relevance_explanation=excluded.relevance_explanation,
          recommended_questions=excluded.recommended_questions,
          reporting_gaps=excluded.reporting_gaps,
          research_status='editor_review_required',
          last_researched_at=excluded.last_researched_at,
          updated_at=excluded.updated_at
    """), {
        "id": guest_id, "bio": validated["biography"],
        "bio_sources": json.dumps(validated["biography_source_ids"]),
        "relevance_sources": json.dumps(validated["relevance_source_ids"]),
        "qualifications": json.dumps(validated["qualifications"]),
        "experience": json.dumps(validated["professional_experience"]),
        "work": json.dumps(validated["published_work"]),
        "interviews": json.dumps(validated["previous_public_interviews"]),
        "relevance": validated["relevance_explanation"],
        "questions": json.dumps(validated["recommended_questions"]),
        "gaps": json.dumps(validated["reporting_gaps"]), "now": now,
    })
    db.execute(text("""
        update public.guests set relationship_status='awaiting_editorial_approval',updated_at=:now where id=:id
    """), {"id": guest_id, "now": now})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,new_status,actor_type,details)
        values (:event,:guest,'ai_profile_research_completed','awaiting_editorial_approval',
                'system',cast(:details as jsonb))
    """), {"event": str(uuid4()), "guest": guest_id,
           "details": json.dumps({"model": provider.model, "source_ids": [str(x["id"]) for x in sources]})})
    db.commit()
    return {
        "status": "editor_review_required",
        "model": provider.model,
        "source_count": len(sources),
        "profile": validated,
        "credentials_verified": False,
    }

@router.get("/guests", dependencies=[Depends(require_guest_operator)])
def list_guests(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 250))
    rows = db.execute(text("""
        select g.id,g.full_name,g.professional_title,g.current_organisation,
               g.primary_expertise,g.expertise_areas,g.relevance_score,
               g.suitability_reason,g.relationship_status,g.profile_url,
               g.created_at,g.updated_at,
               (select count(*) from public.guest_sources s where s.guest_id=g.id) as source_count,
               (select count(*) from public.guest_contact_methods c where c.guest_id=g.id and c.active) as contact_count
        from public.guests g order by g.updated_at desc limit :lim
    """), {"lim": limit}).mappings().all()
    return [dict(row) for row in rows]

@router.get("/guests/{guest_id}", dependencies=[Depends(require_guest_operator)])
def guest_detail(guest_id: str, db: Session = Depends(get_db)):
    row = db.execute(text("select * from public.guests where id=:id"), {"id": guest_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Guest not found")
    sources = db.execute(text("select * from public.guest_sources where guest_id=:id order by retrieved_at desc"), {"id": guest_id}).mappings().all()
    credentials = db.execute(text("select * from public.guest_credentials where guest_id=:id order by created_at desc"), {"id": guest_id}).mappings().all()
    profile = db.execute(text("select * from public.guest_research_profiles where guest_id=:id"), {"id": guest_id}).mappings().first()
    contacts = db.execute(text("select * from public.guest_contact_methods where guest_id=:id and active"), {"id": guest_id}).mappings().all()
    return {"guest": dict(row), "sources": [dict(x) for x in sources], "credentials": [dict(x) for x in credentials],
            "profile": dict(profile) if profile else None, "contacts": [dict(x) for x in contacts]}

@router.post("/guests", status_code=201, dependencies=[Depends(require_guest_operator)])
async def create_guest(payload: GuestCreate, db: Session = Depends(get_db)):
    cited_source_urls = {source.source_url for source in payload.sources}
    for contact in payload.contacts:
        if contact.source_url not in cited_source_urls:
            raise HTTPException(422, "Every contact method must cite a source URL included in this guest profile.")
        if contact.method_type == "professional_email":
            if not validate_public_professional_email(contact.contact_value, contact.classification):
                raise HTTPException(422, "Email must be a public professional address, not a personal mailbox.")
            if not await verify_public_professional_email_on_source(contact.contact_value, contact.source_url):
                raise HTTPException(422, "The email address was not found on the cited public source page; do not guess or infer contact details.")
        elif contact.classification != "official_institutional_route":
            raise HTTPException(422, "Non-email contact methods must be official institutional routes.")
    guest_id = str(uuid4())
    now = datetime.now(timezone.utc)
    db.execute(text("""
        insert into public.guests
          (id,full_name,professional_title,current_organisation,primary_expertise,expertise_areas,
           discovery_query,relevance_score,suitability_reason,profile_url,relationship_status,created_at,updated_at)
        values (:id,:name,:title,:org,:expertise,cast(:areas as jsonb),:query,:score,:reason,:profile,
                'awaiting_editorial_approval',:now,:now)
    """), {
        "id": guest_id, "name": payload.full_name, "title": payload.professional_title,
        "org": payload.current_organisation, "expertise": payload.primary_expertise,
        "areas": __import__("json").dumps(payload.expertise_areas), "query": payload.discovery_query,
        "score": payload.relevance_score, "reason": payload.suitability_reason,
        "profile": payload.profile_url, "now": now,
    })
    source_ids = []
    for source in payload.sources:
        source_id = str(uuid4())
        source_ids.append(source_id)
        db.execute(text("""
            insert into public.guest_sources
              (id,guest_id,source_type,source_url,publisher,title,published_at,excerpt,supports_claim,verification_status)
            values (:id,:guest,:kind,:url,:publisher,:title,:published,:excerpt,:claim,'unreviewed')
        """), {
            "id": source_id, "guest": guest_id, "kind": source.source_type, "url": source.source_url,
            "publisher": source.publisher, "title": source.title, "published": source.published_at,
            "excerpt": source.excerpt, "claim": source.supports_claim,
        })
    for contact in payload.contacts:
        db.execute(text("""
            insert into public.guest_contact_methods
              (id,guest_id,method_type,contact_value,source_url,classification,active)
            values (:id,:guest,:kind,:value,:source,:classification,true)
        """), {
            "id": str(uuid4()), "guest": guest_id, "kind": contact.method_type,
            "value": contact.contact_value.strip(), "source": contact.source_url,
            "classification": contact.classification,
        })
    db.execute(text("""
        insert into public.guest_research_profiles
          (guest_id,biography,relevance_explanation,reporting_gaps,research_status,last_researched_at)
        values (:id,'',:reason,'[]'::jsonb,'editor_review_required',:now)
    """), {"id": guest_id, "reason": payload.suitability_reason, "now": now})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,new_status,actor_type,details)
        values (:id,:guest,'guest_record_created','research_completed','system',cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": guest_id, "details": __import__("json").dumps({"source_ids": source_ids})})
    db.commit()
    return {"id": guest_id, "created": True, "source_count": len(source_ids), "contact_count": len(payload.contacts),
            "status": "awaiting_editorial_approval", "editorial_approval_required": True}

@router.get("/invitations", dependencies=[Depends(require_guest_operator)])
def list_invitations(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 250))
    rows = db.execute(text("""
        select i.id,i.guest_id,i.topic,i.subject,i.status,i.proposed_start_at,i.duration_minutes,
               i.format,i.created_at,i.approved_by,i.approved_at,i.sent_at,i.provider_message_id,i.updated_at,
               (i.status in ('send_uncertain','queued') or
                (i.status='sending' and i.updated_at < now()-interval '10 minutes')) as send_reconciliation_available,
               g.full_name,p.name as programme
        from public.guest_invitations i
        join public.guests g on g.id=i.guest_id
        left join public.programmes p on p.id=i.programme_id
        order by i.created_at desc limit :lim
    """), {"lim": limit}).mappings().all()
    return [dict(row) for row in rows]

@router.get("/responses", dependencies=[Depends(require_guest_operator)])
def list_guest_responses(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 250))
    rows = db.execute(text("""
        select r.id,r.invitation_id,r.provider_message_id,r.thread_id,r.subject,
               r.received_at,r.body_excerpt,r.intent,r.proposed_times,r.confidence,
               r.requires_human_review,r.reviewed_by,r.reviewed_at,r.review_note,r.processed_at,
               g.id as guest_id,g.full_name,i.topic,i.status as invitation_status,p.name as programme,
               (select min(ig.interview_id) from public.interview_guests ig
                where ig.invitation_id=r.invitation_id and ig.guest_id=g.id) as interview_id
        from public.guest_responses r
        join public.guest_invitations i on i.id=r.invitation_id
        join public.guests g on g.id=i.guest_id
        left join public.programmes p on p.id=i.programme_id
        order by r.received_at desc limit :lim
    """), {"lim": limit}).mappings().all()
    return [dict(row) for row in rows]

@router.get("/interviews", dependencies=[Depends(require_guest_operator)])
def list_interviews(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 250))
    rows = db.execute(text("""
        select i.id,i.topic,i.status,i.attendance_status,i.editorial_approved,
               i.proposed_start_at,i.confirmed_start_at,i.end_at,i.format,
               i.recording_consent_status,p.name as programme,g.full_name,
               mr.id as meeting_room_id,mr.status as meeting_room_status
        from public.interviews i
        left join public.programmes p on p.id=i.programme_id
        left join public.interview_guests ig on ig.interview_id=i.id
        left join public.guests g on g.id=ig.guest_id
        left join lateral (
          select id,status from public.meeting_rooms
          where interview_id=i.id order by created_at desc limit 1
        ) mr on true
        order by coalesce(i.confirmed_start_at,i.proposed_start_at) desc nulls last
        limit :lim
    """), {"lim": limit}).mappings().all()
    return [dict(row) for row in rows]

@router.post("/invitations", status_code=201, dependencies=[Depends(require_guest_operator)])
def prepare_invitation(payload: InvitationCreate, db: Session = Depends(get_db)):
    guest = db.execute(text("select * from public.guests where id=:id"), {"id": payload.guest_id}).mappings().first()
    if not guest:
        raise HTTPException(404, "Guest not found")
    contact = db.execute(text("""
        select * from public.guest_contact_methods where id=:id and guest_id=:guest and active
    """), {"id": payload.contact_method_id, "guest": payload.guest_id}).mappings().first()
    if not contact:
        raise HTTPException(404, "Active public contact route not found")
    if contact["method_type"] != "professional_email" or not validate_public_professional_email(contact["contact_value"], contact["classification"]):
        raise HTTPException(409, "A public professional email is required to prepare an email invitation.")
    contact_hash = canonical_contact_hash(contact["contact_value"])
    suppressed = db.execute(text("""
        select exists(select 1 from public.guest_do_not_contact
        where active and (guest_id=:guest or contact_hash=:hash)
        and (expires_at is null or expires_at>now())) as blocked
    """), {"guest": payload.guest_id, "hash": contact_hash}).scalar()
    if suppressed:
        raise HTTPException(409, "This guest or contact is on the do-not-contact list.")
    recent = db.execute(text("""
        select count(*) from public.guest_invitations
        where guest_id=:guest and contact_method_id=:contact
          and created_at>now()-interval '30 days'
          and status not in ('cancelled','suppressed','bounced')
    """), {"guest": payload.guest_id, "contact": payload.contact_method_id}).scalar()
    if recent:
        raise HTTPException(429, "Contact-frequency limit: only one invitation per contact in 30 days.")
    programme = db.execute(text("select name from public.programmes where id=:id and active"), {"id": payload.programme_id}).scalar()
    if not programme:
        raise HTTPException(404, "Active programme not found")
    if payload.occurrence_id:
        occurrence = db.execute(text("select id,slot_id,start_at from public.programme_occurrences where id=:id"), {"id": payload.occurrence_id}).mappings().first()
        if not occurrence:
            raise HTTPException(404, "Programme occurrence not found")
    start = payload.proposed_start_at
    if start.tzinfo is None:
        raise HTTPException(422, "Proposed interview time must include an explicit timezone.")
    invite_id = str(uuid4())
    subject = f"Interview invitation: {programme} — {payload.topic[:110]}"
    body = build_invitation_body(
        guest_name=guest["full_name"], programme_name=programme, topic=payload.topic,
        selected_reason=guest["suitability_reason"], proposed_start=start.isoformat(),
        timezone_name="Africa/Lagos", duration_minutes=payload.duration_minutes,
        meeting_format=payload.format, recording_notice=payload.recording_notice,
    )
    db.execute(text("""
        insert into public.guest_invitations
          (id,guest_id,contact_method_id,programme_id,occurrence_id,topic,subject,body,
           proposed_start_at,duration_minutes,timezone_name,format,recording_notice,status)
        values (:id,:guest,:contact,:programme,:occurrence,:topic,:subject,:body,
                :start,:duration,'Africa/Lagos',:format,:notice,'awaiting_editorial_approval')
    """), {
        "id": invite_id, "guest": payload.guest_id, "contact": payload.contact_method_id,
        "programme": payload.programme_id, "occurrence": payload.occurrence_id, "topic": payload.topic,
        "subject": subject, "body": body, "start": start, "duration": payload.duration_minutes,
        "format": payload.format, "notice": payload.recording_notice,
    })
    db.execute(text("""
        update public.guests set relationship_status='invitation_prepared',updated_at=now() where id=:id
    """), {"id": payload.guest_id})
    db.execute(text("""
        insert into public.guest_relationship_events(id,guest_id,event_type,previous_status,new_status,actor_type,details)
        values (:id,:guest,'invitation_prepared',:old,'invitation_prepared','system',cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": payload.guest_id, "old": guest["relationship_status"],
           "details": __import__("json").dumps({"invitation_id": invite_id, "programme": programme})})
    db.commit()
    return {"id": invite_id, "status": "awaiting_editorial_approval", "subject": subject, "body": body,
            "contact": contact["contact_value"], "send_action": "requires individual editor approval"}

@router.post("/invitations/{invitation_id}/approve-send", dependencies=[Depends(require_guest_operator)])
def approve_and_send_invitation(invitation_id: str, payload: InvitationApproval, db: Session = Depends(get_db)):
    # Lock the invitation, guest and address while validating this individual send.
    row = db.execute(text("""
        select i.*,g.full_name,c.contact_value,c.classification,c.method_type
        from public.guest_invitations i join public.guests g on g.id=i.guest_id
        join public.guest_contact_methods c on c.id=i.contact_method_id
        where i.id=:id
        for update of i, g, c
    """), {"id": invitation_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Invitation not found")
    if row["status"] not in ("awaiting_editorial_approval", "approved_for_sending"):
        if row["status"] in ("queued", "sending", "send_uncertain"):
            raise HTTPException(409, "A previous SMTP attempt is in progress or has an uncertain outcome. Reconcile it before any retry.")
        raise HTTPException(409, f"Invitation cannot be sent from status {row['status']}.")
    contact_hash = canonical_contact_hash(row["contact_value"])
    suppressed = db.execute(text("""
        select exists(select 1 from public.guest_do_not_contact
        where active and (guest_id=:guest or contact_hash=:hash)
        and (expires_at is null or expires_at>now())) as blocked
    """), {"guest": row["guest_id"], "hash": contact_hash}).scalar()
    if suppressed:
        db.execute(text("update public.guest_invitations set status='suppressed',updated_at=now() where id=:id"), {"id": invitation_id})
        db.commit()
        raise HTTPException(409, "Guest is suppressed by the do-not-contact register.")
    recent = db.execute(text("""
        select count(*) from public.guest_invitations
        where guest_id=:guest and contact_method_id=:contact and id<>:id
          and created_at>now()-interval '30 days'
          and status not in ('cancelled','suppressed','bounced')
    """), {"guest": row["guest_id"], "contact": row["contact_method_id"], "id": invitation_id}).scalar()
    if recent:
        raise HTTPException(429, "Contact-frequency limit reached.")
    if row["method_type"] != "professional_email" or not validate_public_professional_email(row["contact_value"], row["classification"]):
        raise HTTPException(409, "Invitation recipient is not a public professional email.")
    if not all(os.getenv(key) for key in ("GUEST_SMTP_HOST","GUEST_SMTP_USER","GUEST_SMTP_PASSWORD","GUEST_SMTP_FROM")):
        raise HTTPException(503, "Guest SMTP is not configured; the invitation has not entered a send attempt.")

    # Commit a durable claim before contacting SMTP. This prevents a restart or
    # second operator request from blindly repeating a message whose acceptance
    # response may be lost. A stale sending record becomes reconcilable after
    # ten minutes; an active SMTP call cannot be reconciled in parallel.
    db.execute(text("""
        update public.guest_invitations
        set status='sending',approved_by=:editor,approved_at=now(),updated_at=now()
        where id=:id
    """), {"editor": payload.approved_by.strip(), "id": invitation_id})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
        values (:id,:guest,'invitation_send_attempt_started',:old,'sending','editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": row["guest_id"], "old": row["status"],
           "editor": payload.approved_by.strip(),
           "details": __import__("json").dumps({"invitation_id": invitation_id,
               "note": "SMTP attempt claimed before external send; a stale sending state requires manual reconciliation."})})
    db.commit()

    try:
        message_id = send_smtp_message(recipient=row["contact_value"], subject=row["subject"], body=row["body"])
    except Exception as exc:
        # Do not restore a sendable state automatically: SMTP may have accepted
        # the message even if the client did not receive the final response.
        db.execute(text("""
            insert into public.guest_relationship_events
              (id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
            values (:id,:guest,'invitation_send_outcome_uncertain','sending','send_uncertain','system',:actor,cast(:details as jsonb))
        """), {"id": str(uuid4()), "guest": row["guest_id"], "actor": payload.approved_by.strip(),
               "details": __import__("json").dumps({"invitation_id": invitation_id,
                   "error": str(exc)[:600], "retry_blocked": True})})
        db.execute(text("""
            update public.guest_invitations set status='send_uncertain',updated_at=now()
            where id=:id and status='sending'
        """), {"id": invitation_id})
        db.commit()
        status_code = 503 if isinstance(exc, RuntimeError) else 502
        raise HTTPException(status_code,
            "SMTP did not return a confirmed result. The invitation is locked in send_uncertain for manual reconciliation; do not retry yet.") from exc

    db.execute(text("""
        update public.guest_invitations set status='sent',sent_at=now(),
        provider_message_id=:message,updated_at=now() where id=:id and status='sending'
    """), {"message": message_id, "id": invitation_id})
    db.execute(text("""
        update public.guests set relationship_status='invitation_sent',updated_at=now() where id=:id
    """), {"id": row["guest_id"]})
    db.execute(text("""
        insert into public.guest_relationship_events(id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
        values (:id,:guest,'invitation_sent','sending','sent','editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": row["guest_id"], "editor": payload.approved_by.strip(),
           "details": __import__("json").dumps({"invitation_id": invitation_id, "smtp_message_id": message_id})})
    db.commit()
    return {"sent": True, "status": "sent", "delivery_status": "not_confirmed", "message_id": message_id}


@router.post("/invitations/{invitation_id}/reconcile-send", dependencies=[Depends(require_guest_operator)])
def reconcile_invitation_send(
    invitation_id: str,
    payload: InvitationSendReconciliation,
    db: Session = Depends(get_db),
):
    row = db.execute(text("""
        select id,guest_id,status,
          (status='sending' and updated_at < now()-interval '10 minutes') as stale_sending
        from public.guest_invitations where id=:id for update
    """), {"id": invitation_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Invitation not found")
    effective_status = row["status"]
    if effective_status == "sending":
        if not row["stale_sending"]:
            raise HTTPException(409, "The SMTP attempt is still within its processing window. Reconcile only after ten minutes without a recorded outcome.")
        db.execute(text("""
            update public.guest_invitations set status='send_uncertain',updated_at=now()
            where id=:id and status='sending'
        """), {"id": invitation_id})
        effective_status = "send_uncertain"
    try:
        next_status = invitation_send_reconciliation_status(
            effective_status, payload.decision, payload.mail_system_checked
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if next_status == "sent":
        db.execute(text("""
            update public.guest_invitations
            set status='sent',sent_at=coalesce(sent_at,now()),updated_at=now()
            where id=:id
        """), {"id": invitation_id})
        db.execute(text("""
            update public.guests set relationship_status='invitation_sent',updated_at=now()
            where id=:id
        """), {"id": row["guest_id"]})
    else:
        db.execute(text("""
            update public.guest_invitations
            set status='approved_for_sending',updated_at=now()
            where id=:id
        """), {"id": invitation_id})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
        values (:id,:guest,'invitation_send_reconciled',:old,:new,'editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": row["guest_id"], "old": row["status"], "new": next_status,
           "editor": payload.reviewed_by.strip(),
           "details": __import__("json").dumps({"invitation_id": invitation_id,
               "decision": payload.decision, "review_note": payload.review_note.strip(),
               "mail_system_checked": payload.mail_system_checked})})
    db.commit()
    return {"invitation_id": invitation_id, "status": next_status,
            "retry_allowed": next_status == "approved_for_sending",
            "delivery_status": "not_confirmed" if next_status == "sent" else "not_sent_confirmed"}


@router.post("/mailbox/poll", dependencies=[Depends(require_guest_operator)])
def poll_guest_mailbox(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)):
    try:
        messages, mailbox = fetch_unread_guest_replies(limit)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Guest mailbox polling failed: {exc}") from exc
    processed = 0
    duplicates = 0
    unmatched = 0
    errors = []
    try:
        for message in messages:
            thread_ids = list(dict.fromkeys([message.thread_id, *message.references]))
            invitation = None
            for thread_id in thread_ids:
                invitation = db.execute(text("""
                    select id from public.guest_invitations
                    where lower(provider_message_id)=lower(:mid)
                    limit 1
                """), {"mid": thread_id}).mappings().first()
                if invitation:
                    break
            if not invitation:
                # Unknown mail stays unread for manual triage; never treat arbitrary inbound mail as a guest reply.
                unmatched += 1
                continue
            response_mid = message.message_id or f"imap:{message.uid}:{message.thread_id}"
            try:
                result = ingest_guest_response(GuestResponseInput(
                    invitation_id=invitation["id"],
                    provider_message_id=response_mid,
                    thread_id=message.thread_id,
                    subject=message.subject,
                    body=message.body,
                    received_at=message.received_at,
                ), db)
                if result.get("duplicate"):
                    duplicates += 1
                else:
                    processed += 1
                mark_guest_reply_seen(mailbox, message.uid)
            except Exception as exc:
                errors.append({"uid": message.uid, "error": str(exc)[:600]})
    finally:
        try:
            mailbox.logout()
        except Exception:
            pass
    return {
        "messages_checked": len(messages),
        "responses_processed": processed,
        "duplicates": duplicates,
        "unmatched_left_unread": unmatched,
        "errors": errors,
        "booking_confirmed_automatically": False,
    }


@router.post("/responses/{response_id}/review", dependencies=[Depends(require_guest_operator)])
def review_guest_response(response_id: str, payload: GuestResponseReview, db: Session = Depends(get_db)):
    response = db.execute(text("""
        select r.*,i.guest_id,i.id as invitation_id
        from public.guest_responses r
        join public.guest_invitations i on i.id=r.invitation_id
        where r.id=:id
    """), {"id": response_id}).mappings().first()
    if not response:
        raise HTTPException(404, "Guest response not found")
    status_map = {
        "acceptance": ("interested", "interested"),
        "decline": ("declined", "declined"),
        "reschedule": ("reschedule_requested", "negotiating_availability"),
        "request_information": ("requested_information", "requested_information"),
        "delegate": ("requested_information", "requested_information"),
        "meeting_format_question": ("requested_information", "requested_information"),
        "unsubscribe": ("suppressed", "do_not_contact"),
        "bounce": ("bounced", "awaiting_response"),
        "needs_human_review": ("awaiting_response", "awaiting_response"),
    }
    invitation_status, guest_status = status_map[payload.intent]
    if payload.intent in {"unsubscribe", "bounce"}:
        contact = db.execute(text("""
            select c.id, c.contact_value
            from public.guest_contact_methods c
            join public.guest_invitations i on i.contact_method_id=c.id
            where i.id=:invitation and c.guest_id=:guest
        """), {"invitation": response["invitation_id"], "guest": response["guest_id"]}).mappings().first()
        if contact:
            contact_hash = canonical_contact_hash(contact["contact_value"])
            if payload.intent == "unsubscribe":
                db.execute(text("""
                    insert into public.guest_do_not_contact
                      (id,guest_id,contact_hash,reason,source,active)
                    select :id,:guest,:hash,'Recipient requested no further invitations','editorial_review',true
                    where not exists (
                      select 1 from public.guest_do_not_contact
                      where active and guest_id=:guest
                        and (expires_at is null or expires_at>now())
                    )
                """), {"id": str(uuid4()), "guest": response["guest_id"], "hash": contact_hash})
                db.execute(text("""
                    update public.guest_contact_methods set active=false
                    where guest_id=:guest
                """), {"guest": response["guest_id"]})
            else:
                db.execute(text("""
                    insert into public.guest_do_not_contact
                      (id,guest_id,contact_hash,reason,source,active)
                    select :id,null,:hash,'Professional email address returned a delivery failure','editorial_review',true
                    where not exists (
                      select 1 from public.guest_do_not_contact
                      where active and contact_hash=:hash
                        and (expires_at is null or expires_at>now())
                    )
                """), {"id": str(uuid4()), "hash": contact_hash})
                db.execute(text("""
                    update public.guest_contact_methods set active=false
                    where id=:id
                """), {"id": contact["id"]})
    db.execute(text("""
        update public.guest_responses set intent=:intent,reviewed_by=:editor,
        reviewed_at=now(),review_note=:note,requires_human_review=false
        where id=:id
    """), {"intent": payload.intent, "editor": payload.reviewed_by,
           "note": payload.review_note, "id": response_id})
    db.execute(text("""
        update public.guest_invitations set status=:status,updated_at=now() where id=:id
    """), {"status": invitation_status, "id": response["invitation_id"]})
    db.execute(text("""
        update public.guests set relationship_status=:status,updated_at=now() where id=:id
    """), {"status": guest_status, "id": response["guest_id"]})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
        values (:id,:guest,'guest_response_reviewed',:old,:new,'editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": response["guest_id"], "old": None,
           "new": guest_status, "editor": payload.reviewed_by,
           "details": json.dumps({"response_id": response_id, "intent": payload.intent, "note": payload.review_note})})
    db.commit()
    return {"reviewed": True, "intent": payload.intent, "reviewed_by": payload.reviewed_by,
            "requires_human_review": False, "booking_confirmed": False}


@router.post("/responses/{response_id}/time-options", dependencies=[Depends(require_guest_operator)])
def record_guest_time_options(response_id: str, payload: GuestTimeOptions, db: Session = Depends(get_db)):
    response = db.execute(text("""
        select r.*,i.guest_id from public.guest_responses r
        join public.guest_invitations i on i.id=r.invitation_id
        where r.id=:id
    """), {"id": response_id}).mappings().first()
    if not response:
        raise HTTPException(404, "Guest response not found")
    if response["intent"] != "acceptance" or not response["reviewed_by"]:
        raise HTTPException(409, "An editor must first review the original reply as an acceptance.")
    interview = db.execute(text("""
        select i.id,i.proposed_start_at,i.end_at,ig.guest_id
        from public.interviews i join public.interview_guests ig on ig.interview_id=i.id
        where i.id=:interview and ig.guest_id=:guest and ig.invitation_id=:invitation
    """), {"interview": payload.interview_id, "guest": response["guest_id"],
           "invitation": response["invitation_id"]}).mappings().first()
    if not interview:
        raise HTTPException(404, "The interview is not linked to this guest and invitation.")
    if interview["proposed_start_at"] is None or interview["end_at"] is None:
        raise HTTPException(409, "Interview start and duration must be defined before collecting availability.")
    if interview["proposed_start_at"] <= datetime.now(timezone.utc):
        raise HTTPException(409, "A past interview proposal cannot collect availability.")
    duration = max(5, int((interview["end_at"] - interview["proposed_start_at"]).total_seconds() // 60))
    options = []
    for starts_at in payload.available_starts:
        if starts_at.tzinfo is None:
            raise HTTPException(422, "Every guest availability time must contain an explicit timezone.")
        if starts_at <= datetime.now(timezone.utc):
            raise HTTPException(422, "Past interview availability cannot be recorded.")
        ends_at = starts_at + timedelta(minutes=duration)
        options.append(starts_at.isoformat())
        db.execute(text("""
            insert into public.interview_availability
              (id,guest_id,interview_id,starts_at,ends_at,timezone_name,availability_status,source_response_id)
            values (:id,:guest,:interview,:start,:end,'Africa/Lagos','available',:response)
            on conflict do nothing
        """), {"id": str(uuid4()), "guest": response["guest_id"], "interview": payload.interview_id,
               "start": starts_at, "end": ends_at, "response": response_id})
    unique_options = list(dict.fromkeys(options))
    db.execute(text("""
        update public.guest_responses set proposed_times=cast(:times as jsonb) where id=:id
    """), {"times": json.dumps(unique_options), "id": response_id})
    db.execute(text("""
        insert into public.guest_relationship_events
          (id,guest_id,event_type,actor_type,actor_ref,details)
        values (:id,:guest,'guest_availability_recorded','editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": response["guest_id"], "editor": payload.recorded_by,
           "details": json.dumps({"response_id": response_id, "interview_id": payload.interview_id,
                                  "available_starts": unique_options})})
    db.commit()
    return {"recorded": True, "response_id": response_id,
            "availability_options": unique_options, "booking_confirmed": False}


@router.post("/responses/ingest", status_code=201, dependencies=[Depends(require_guest_operator)])
def ingest_guest_response(payload: GuestResponseInput, db: Session = Depends(get_db)):
    invitation = db.execute(text("select * from public.guest_invitations where id=:id"), {"id": payload.invitation_id}).mappings().first()
    if not invitation:
        raise HTTPException(404, "Invitation not found")
    prior = db.execute(text("select id from public.guest_responses where provider_message_id=:mid"), {"mid": payload.provider_message_id}).scalar()
    if prior:
        return {"id": prior, "duplicate": True}
    intent, confidence = classify_guest_reply(payload.subject or "", payload.body)
    response_id = str(uuid4())
    received = payload.received_at or datetime.now(timezone.utc)
    import json
    db.execute(text("""
        insert into public.guest_responses
          (id,invitation_id,provider_message_id,thread_id,subject,received_at,body_excerpt,intent,proposed_times,confidence,requires_human_review,processed_at)
        values (:id,:invitation,:mid,:thread,:subject,:received,:body,:intent,cast(:times as jsonb),:confidence,:requires_review,now())
    """), {
        "id": response_id, "invitation": payload.invitation_id, "mid": payload.provider_message_id,
        "thread": payload.thread_id, "subject": payload.subject, "received": received,
        "body": payload.body[:4000], "intent": intent, "times": json.dumps(payload.proposed_times),
        "confidence": confidence, "requires_review": guest_reply_requires_human_review(intent),
    })
    status_map = {
        "acceptance": ("interested", "interested"),
        "decline": ("declined", "declined"),
        "reschedule": ("reschedule_requested", "negotiating_availability"),
        "request_information": ("requested_information", "requested_information"),
        "delegate": ("requested_information", "requested_information"),
        "meeting_format_question": ("requested_information", "requested_information"),
        "unsubscribe": ("suppressed", "do_not_contact"),
        "needs_human_review": ("awaiting_response", "awaiting_response"),
        "bounce": ("bounced", "awaiting_response"),
    }
    invite_status, guest_status = status_map[intent]
    db.execute(text("update public.guest_invitations set status=:status,updated_at=now() where id=:id"),
               {"status": invite_status, "id": payload.invitation_id})
    db.execute(text("update public.guests set relationship_status=:status,updated_at=now() where id=:id"),
               {"status": guest_status, "id": invitation["guest_id"]})
    if intent in {"unsubscribe", "bounce"}:
        contact = db.execute(text("""
            select id,contact_value from public.guest_contact_methods where id=:id
        """), {"id": invitation["contact_method_id"]}).mappings().first()
        if contact:
            contact_hash = canonical_contact_hash(contact["contact_value"])
            if intent == "unsubscribe":
                db.execute(text("""
                    insert into public.guest_do_not_contact
                      (id,guest_id,contact_hash,reason,source,active)
                    select :id,:guest,:hash,'Recipient requested no further invitations','email_reply',true
                    where not exists (
                      select 1 from public.guest_do_not_contact
                      where active and guest_id=:guest
                        and (expires_at is null or expires_at>now())
                    )
                """), {"id": str(uuid4()), "guest": invitation["guest_id"], "hash": contact_hash})
                db.execute(text("""
                    update public.guest_contact_methods set active=false where guest_id=:guest
                """), {"guest": invitation["guest_id"]})
            else:
                db.execute(text("""
                    insert into public.guest_do_not_contact
                      (id,guest_id,contact_hash,reason,source,active)
                    select :id,null,:hash,'Professional email address returned a delivery failure','email_reply',true
                    where not exists (
                      select 1 from public.guest_do_not_contact
                      where active and contact_hash=:hash
                        and (expires_at is null or expires_at>now())
                    )
                """), {"id": str(uuid4()), "hash": contact_hash})
                db.execute(text("update public.guest_contact_methods set active=false where id=:id"),
                           {"id": contact["id"]})
    db.execute(text("""
        insert into public.guest_relationship_events(id,guest_id,event_type,previous_status,new_status,actor_type,details)
        values (:id,:guest,:event_type,:old,:new,'email_gateway',cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": invitation["guest_id"], "old": None,
           "new": guest_status,
           "event_type": "guest_opt_out_received" if intent == "unsubscribe" else
                         "guest_email_bounced" if intent == "bounce" else "guest_response_received",
           "details": json.dumps({"response_id": response_id, "intent": intent, "confidence": confidence,
                                  "contact_suppressed": intent in {"unsubscribe", "bounce"}})})
    db.commit()
    return {"id": response_id, "intent": intent, "confidence": confidence,
            "requires_human_review": guest_reply_requires_human_review(intent),
            "automatically_suppressed": intent in {"unsubscribe", "bounce"},
            "booking_confirmed": False}

@router.post("/interviews", status_code=201, dependencies=[Depends(require_guest_operator)])
def create_interview(payload: InterviewCreate, db: Session = Depends(get_db)):
    guest = db.execute(text("select id,full_name from public.guests where id=:id"), {"id": payload.guest_id}).mappings().first()
    if not guest:
        raise HTTPException(404, "Guest not found")
    if not db.execute(text("select id from public.programmes where id=:id and active"), {"id": payload.programme_id}).scalar():
        raise HTTPException(404, "Active programme not found")
    invitation = db.execute(text("""
        select id,status,programme_id from public.guest_invitations
        where id=:id and guest_id=:guest
    """), {"id": payload.invitation_id, "guest": payload.guest_id}).mappings().first()
    if not invitation:
        raise HTTPException(404, "The related invitation does not belong to this guest.")
    if invitation["status"] not in ("sent","delivered","awaiting_response","interested","requested_information","reschedule_requested"):
        raise HTTPException(409, "Only an invitation already sent to the guest can be linked to an interview proposal.")
    if payload.proposed_start_at.tzinfo is None:
        raise HTTPException(422, "Interview time must contain an explicit timezone.")
    end_at = payload.proposed_start_at + timedelta(minutes=payload.duration_minutes)
    conflict = db.execute(text("""
        select i.id from public.interviews i join public.interview_guests ig on ig.interview_id=i.id
        where ig.guest_id=:guest and i.status in ('awaiting_guest_confirmation','confirmed','waiting_for_guest','guest_joined','in_progress')
          and coalesce(i.confirmed_start_at,i.proposed_start_at)<:end_at
          and coalesce(i.end_at,coalesce(i.confirmed_start_at,i.proposed_start_at)+interval '4 hours')>:start_at
        limit 1
    """), {"guest": payload.guest_id, "start_at": payload.proposed_start_at, "end_at": end_at}).scalar()
    if conflict:
        raise HTTPException(409, "The guest already has a proposed or confirmed interview overlapping this time.")
    interview_id = str(uuid4())
    import json
    db.execute(text("""
        insert into public.interviews
          (id,programme_id,occurrence_id,topic,proposed_start_at,end_at,timezone_name,format,status,
           attendance_status,backup_programme,editorial_approved,technical_ready)
        values (:id,:programme,:occurrence,:topic,:start,:end,'Africa/Lagos',:format,
                'awaiting_guest_confirmation','not_expected',:backup,false,false)
    """), {"id": interview_id, "programme": payload.programme_id, "occurrence": payload.occurrence_id,
           "topic": payload.topic, "start": payload.proposed_start_at, "end": end_at,
           "format": payload.format, "backup": payload.backup_title})
    db.execute(text("""
        insert into public.interview_guests(interview_id,guest_id,invitation_id,confirmation_status)
        values (:interview,:guest,:invitation,'pending')
    """), {"interview": interview_id, "guest": payload.guest_id, "invitation": payload.invitation_id})
    fallback_id = str(uuid4())
    db.execute(text("""
        insert into public.programme_fallbacks(id,occurrence_id,interview_id,backup_type,backup_title,backup_rundown,trigger_after_minutes,status)
        values (:id,:occurrence,:interview,'prepared_analysis',:title,cast(:rundown as jsonb),:trigger,'prepared')
    """), {"id": fallback_id, "occurrence": payload.occurrence_id, "interview": interview_id,
           "title": payload.backup_title, "rundown": json.dumps(payload.backup_rundown),
           "trigger": payload.fallback_after_minutes})
    db.commit()
    return {"id": interview_id, "status": "awaiting_guest_confirmation",
            "fallback": {"id": fallback_id, "status": "prepared", "after_minutes": payload.fallback_after_minutes},
            "confirmed": False}

@router.post("/interviews/{interview_id}/confirm", dependencies=[Depends(require_guest_operator)])
def confirm_interview(interview_id: str, payload: GuestConfirmation, db: Session = Depends(get_db)):
    interview = db.execute(text("select * from public.interviews where id=:id"), {"id": interview_id}).mappings().first()
    if not interview:
        raise HTTPException(404, "Interview not found")
    if interview["status"] not in ("awaiting_guest_confirmation","proposed"):
        raise HTTPException(409, "Only an unconfirmed interview proposal can be confirmed.")
    response = db.execute(text("""
        select r.*,i.guest_id from public.guest_responses r
        join public.guest_invitations i on i.id=r.invitation_id
        join public.interview_guests ig on ig.interview_id=:interview
          and ig.guest_id=i.guest_id and ig.invitation_id=r.invitation_id
        where r.id=:response
    """), {"interview": interview_id, "response": payload.response_id}).mappings().first()
    if not response or response["intent"] != "acceptance" or not response["reviewed_by"]:
        raise HTTPException(409, "A human-reviewed guest acceptance is required before booking.")
    if payload.accepted_start_at.tzinfo is None:
        raise HTTPException(422, "The confirmed interview time must include an explicit timezone.")
    accepted_options = response["proposed_times"] or []
    if payload.accepted_start_at.isoformat() not in accepted_options:
        raise HTTPException(409, "The exact time must first be recorded as guest availability from this reviewed reply.")
    availability = db.execute(text("""
        select id from public.interview_availability
        where interview_id=:interview and guest_id=:guest
          and source_response_id=:response and starts_at=:start
          and availability_status='available'
        limit 1
    """), {"interview": interview_id, "guest": response["guest_id"],
           "response": payload.response_id, "start": payload.accepted_start_at}).scalar()
    if not availability:
        raise HTTPException(409, "The guest's exact availability is not recorded against this interview.")
    duration = int((interview["end_at"] - interview["proposed_start_at"]).total_seconds() // 60)
    end_at = payload.accepted_start_at + timedelta(minutes=max(5, duration))
    conflict = db.execute(text("""
        select i.id
        from public.interviews i
        join public.interview_guests ig on ig.interview_id=i.id
        where ig.guest_id=:guest and i.id<>:current
          and i.status in ('awaiting_guest_confirmation','confirmed','waiting_for_guest',
                           'guest_joined','guest_disconnected','in_progress')
          and coalesce(i.confirmed_start_at,i.proposed_start_at)<:end_at
          and coalesce(i.end_at,coalesce(i.confirmed_start_at,i.proposed_start_at)+interval '4 hours')>:start_at
        limit 1
    """), {"guest": response["guest_id"], "current": interview_id,
           "start_at": payload.accepted_start_at, "end_at": end_at}).scalar()
    if conflict:
        raise HTTPException(409, "The guest already has another interview overlapping this exact time.")
    db.execute(text("""
        update public.interviews set proposed_start_at=:start,confirmed_start_at=:start,end_at=:end,status='confirmed',
        updated_at=now() where id=:id
    """), {"start": payload.accepted_start_at, "end": end_at, "id": interview_id})
    db.execute(text("""
        update public.interview_guests set confirmation_status='confirmed'
        where interview_id=:interview and guest_id=:guest
    """), {"interview": interview_id, "guest": response["guest_id"]})
    db.execute(text("""
        update public.guests set relationship_status='meeting_scheduled',updated_at=now() where id=:id
    """), {"id": response["guest_id"]})
    db.commit()
    return {"confirmed": True, "status": "confirmed", "start_at": payload.accepted_start_at.isoformat(),
            "end_at": end_at.isoformat()}


@router.post("/interviews/{interview_id}/editorial-approval", dependencies=[Depends(require_guest_operator)])
def approve_interview_editorially(interview_id: str, payload: InterviewApproval, db: Session = Depends(get_db)):
    interview = db.execute(text("select id,status,editorial_approved from public.interviews where id=:id"),
                           {"id": interview_id}).mappings().first()
    if not interview:
        raise HTTPException(404, "Interview not found")
    if interview["status"] != "confirmed":
        raise HTTPException(409, "The guest must have an explicitly confirmed time before editorial approval.")
    db.execute(text("""
        update public.interviews set editorial_approved=true,updated_at=now() where id=:id
    """), {"id": interview_id})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,event_type,event_payload,occurred_at)
        select :id,m.id,'interview_editorially_approved',cast(:payload as jsonb),now()
        from public.meeting_rooms m where m.interview_id=:interview
    """), {"id": str(uuid4()), "payload": json.dumps({"approved_by": payload.approved_by}), "interview": interview_id})
    db.commit()
    return {"approved": True, "approved_by": payload.approved_by, "meeting_room_creation_unlocked": True}


@router.post("/interviews/{interview_id}/meeting-room", dependencies=[Depends(require_guest_operator)])
async def create_interview_meeting_room(
    interview_id: str,
    payload: MeetingRoomRequest,
    db: Session = Depends(get_db),
):
    interview = db.execute(text("select * from public.interviews where id=:id"),
                           {"id": interview_id}).mappings().first()
    if not interview:
        raise HTTPException(404, "Interview not found")
    if interview["status"] != "confirmed" or not interview["confirmed_start_at"]:
        raise HTTPException(409, "Only an interview with an explicitly agreed date and time can receive a meeting room.")
    if not interview["editorial_approved"]:
        raise HTTPException(409, "An editor must approve this interview before a meeting room is created.")
    if not APP_PUBLIC_URL or not APP_PUBLIC_URL.startswith("https://"):
        raise HTTPException(503, "APP_PUBLIC_URL must be a trusted HTTPS operator/guest domain before secure links can be issued.")
    provider = get_meeting_provider()
    if provider is None:
        raise HTTPException(503, "No self-hosted meeting provider is configured.")
    if getattr(provider, "configured", True) is False:
        raise HTTPException(503, "The selected meeting provider is not configured with server-side credentials.")
    existing = db.execute(text("""
        select id,status,provider_room_name from public.meeting_rooms
        where interview_id=:interview and status in ('provisioning','ready','active')
        order by created_at desc limit 1
    """), {"interview": interview_id}).mappings().first()
    if existing:
        raise HTTPException(409, "An active meeting room already exists for this interview. Reissue a guest access link instead of creating another room.")
    guest_rows = db.execute(text("""
        select g.id as guest_id,g.full_name
        from public.interview_guests ig join public.guests g on g.id=ig.guest_id
        where ig.interview_id=:id and ig.confirmation_status='confirmed'
        order by g.full_name
    """), {"id": interview_id}).mappings().all()
    if not guest_rows:
        raise HTTPException(409, "There are no explicitly confirmed guests assigned to this interview.")
    room_id = str(uuid4())
    room_name = "234news-" + uuid4().hex
    room_expiry = interview["end_at"] + timedelta(hours=1)
    try:
        details = await provider.create_room(
            room_name,
            max_participants=payload.max_participants,
            metadata={"interview_id": interview_id, "room_id": room_id, "organisation": "234 News"},
        )
        db.execute(text("""
            insert into public.meeting_rooms
              (id,interview_id,provider,provider_room_name,join_url,status,
               waiting_room_enabled,host_controls_enabled,expires_at)
            values (:id,:interview,:provider,:room,:url,'ready',true,true,:expires)
        """), {
            "id": room_id, "interview": interview_id, "provider": details.provider,
            "room": details.room_name, "url": details.public_url, "expires": room_expiry,
        })
        guest_links = []
        for guest in guest_rows:
            raw_code = secrets.token_urlsafe(32)
            code_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
            db.execute(text("""
                insert into public.meeting_room_guest_access
                  (id,meeting_room_id,guest_id,token_hash,expires_at)
                values (:id,:room,:guest,:hash,:expires)
            """), {
                "id": str(uuid4()), "room": room_id, "guest": guest["guest_id"],
                "hash": code_hash, "expires": room_expiry,
            })
            identity = "guest-" + guest["guest_id"]
            db.execute(text("""
                insert into public.meeting_participants
                  (id,meeting_room_id,guest_id,participant_identity,participant_role,connection_state)
                values (:id,:room,:guest,:identity,'guest','waiting_for_host_admission')
            """), {
                "id": str(uuid4()), "room": room_id, "guest": guest["guest_id"], "identity": identity,
            })
            guest_links.append({
                "guest_id": guest["guest_id"],
                "guest_name": guest["full_name"],
                "join_url": APP_PUBLIC_URL.rstrip("/") + "/api/guest-relations/guest/interview/" + raw_code,
                "expires_at": room_expiry.isoformat(),
                "admission": "waiting_for_producer",
            })
        db.execute(text("""
            insert into public.meeting_events(id,meeting_room_id,event_type,event_payload)
            values (:id,:room,'meeting_room_created',cast(:payload as jsonb))
        """), {"id": str(uuid4()), "room": room_id,
               "payload": json.dumps({"provider": details.provider, "guest_count": len(guest_links)})})
        db.commit()
    except Exception as exc:
        db.rollback()
        try:
            await provider.delete_room(room_name)
        except Exception:
            pass
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, f"Meeting room could not be provisioned: {str(exc)[:600]}") from exc
    return {
        "meeting_room_id": room_id,
        "provider": details.provider,
        "status": "ready",
        "server_url": details.public_url,
        "expires_at": room_expiry.isoformat(),
        "guest_links": guest_links,
        "recording": "disabled",
        "waiting_room": "guest tokens are withheld until the producer admits each guest",
        "warning": "Send these private access links only to their named guests. They are shown once and are not stored in plain text.",
    }


@router.post("/meeting-rooms/{room_id}/admit/{guest_id}", dependencies=[Depends(require_guest_operator)])
def admit_meeting_guest(room_id: str, guest_id: str, payload: InterviewApproval, db: Session = Depends(get_db)):
    access = db.execute(text("""
        select a.id,a.expires_at,a.admitted_at,m.status
        from public.meeting_room_guest_access a
        join public.meeting_rooms m on m.id=a.meeting_room_id
        where a.meeting_room_id=:room and a.guest_id=:guest
          and a.revoked_at is null and a.expires_at>now()
    """), {"room": room_id, "guest": guest_id}).mappings().first()
    if not access:
        raise HTTPException(404, "Active guest access link not found")
    if access["status"] not in ("ready", "active"):
        raise HTTPException(409, "Meeting room is not ready for admission.")
    db.execute(text("""
        update public.meeting_room_guest_access set admitted_at=coalesce(admitted_at,now()),
        admitted_by=:editor where id=:id
    """), {"editor": payload.approved_by, "id": access["id"]})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,event_type,event_payload)
        values (:id,:room,'guest_admitted_by_producer',cast(:payload as jsonb))
    """), {"id": str(uuid4()), "room": room_id,
           "payload": json.dumps({"guest_id": guest_id, "approved_by": payload.approved_by})})
    db.commit()
    return {"admitted": True, "guest_id": guest_id, "room_id": room_id}


@router.post("/public/meeting-access/{access_code}/token")
def exchange_guest_meeting_access(access_code: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{35,100}", access_code):
        raise HTTPException(404, "Meeting access link is invalid or expired.")
    code_hash = hashlib.sha256(access_code.encode("utf-8")).hexdigest()
    row = db.execute(text("""
        select a.id as access_id,a.guest_id,a.expires_at,a.admitted_at,
               m.id as meeting_room_id,m.provider,m.provider_room_name,m.join_url,m.status as room_status,
               i.id as interview_id,i.status as interview_status,i.confirmed_start_at,i.end_at,
               g.full_name
        from public.meeting_room_guest_access a
        join public.meeting_rooms m on m.id=a.meeting_room_id
        join public.interviews i on i.id=m.interview_id
        join public.guests g on g.id=a.guest_id
        where a.token_hash=:hash and a.revoked_at is null
    """), {"hash": code_hash}).mappings().first()
    if not row or row["expires_at"] <= datetime.now(timezone.utc):
        raise HTTPException(404, "Meeting access link is invalid or expired.")
    if row["room_status"] not in ("ready", "active") or row["interview_status"] not in ("confirmed", "in_progress", "guest_joined", "guest_disconnected"):
        raise HTTPException(409, "This interview is not currently available.")
    now = datetime.now(timezone.utc)
    earliest = row["confirmed_start_at"] - timedelta(minutes=20)
    latest = row["end_at"] + timedelta(hours=1)
    if now < earliest:
        raise HTTPException(425, "The meeting room is not open yet.")
    if now > latest:
        raise HTTPException(410, "The meeting room has expired.")
    if row["admitted_at"] is None:
        return {"status": "waiting_for_host", "message": "The producer has not admitted you yet."}
    provider = get_meeting_provider()
    if provider is None or provider.name != row["provider"]:
        raise HTTPException(503, "The interview meeting provider is unavailable.")
    if getattr(provider, "configured", True) is False:
        raise HTTPException(503, "The meeting service is not configured.")
    identity = "guest-" + row["guest_id"]
    try:
        token = provider.create_participant_token(
            row["provider_room_name"],
            identity=identity,
            display_name=row["full_name"],
            ttl_minutes=15,
            can_publish=True,
        )
    except Exception as exc:
        raise HTTPException(502, f"A secure meeting token could not be created: {str(exc)[:500]}") from exc
    db.execute(text("""
        update public.meeting_room_guest_access set last_used_at=now(),use_count=use_count+1
        where id=:id
    """), {"id": row["access_id"]})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,event_type,event_payload)
        values (:id,:room,'guest_meeting_token_issued',cast(:payload as jsonb))
    """), {"id": str(uuid4()), "room": row["meeting_room_id"],
           "payload": json.dumps({"guest_id": row["guest_id"]})})
    db.commit()
    return {
        "status": "admitted",
        "server_url": row["join_url"],
        "token": token,
        "expires_in_seconds": 900,
        "recording": False,
        "notice": "This interview is not being recorded by this meeting service.",
    }


@router.get("/meeting-rooms", dependencies=[Depends(require_guest_operator)])
def list_meeting_rooms(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 250))
    rows = db.execute(text("""
        select m.id,m.interview_id,m.provider,m.provider_room_name,m.join_url,m.status,
               m.expires_at,m.created_at,i.topic,i.confirmed_start_at,i.attendance_status,
               (select count(*) from public.meeting_room_guest_access a
                where a.meeting_room_id=m.id and a.revoked_at is null) as guest_access_count,
               (select count(*) from public.meeting_room_guest_access a
                where a.meeting_room_id=m.id and a.admitted_at is not null and a.revoked_at is null) as admitted_count
        from public.meeting_rooms m join public.interviews i on i.id=m.interview_id
        order by m.created_at desc limit :lim
    """), {"lim": limit}).mappings().all()
    return [dict(row) for row in rows]


@router.get("/guest/interview/{access_code}", response_class=HTMLResponse)
def guest_interview_page(access_code: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{35,100}", access_code):
        raise HTTPException(404, "Meeting access link is invalid or expired.")
    code_hash = hashlib.sha256(access_code.encode("utf-8")).hexdigest()
    valid = db.execute(text("""
        select 1 from public.meeting_room_guest_access a
        join public.meeting_rooms m on m.id=a.meeting_room_id
        where a.token_hash=:hash and a.revoked_at is null and a.expires_at>now()
          and m.status in ('ready','active')
    """), {"hash": code_hash}).scalar()
    if not valid:
        raise HTTPException(404, "Meeting access link is invalid or expired.")
    page_path = Path(__file__).resolve().parent / "static" / "guest-meeting.html"
    if not page_path.is_file():
        raise HTTPException(503, "Guest meeting page is not installed on this host.")
    page = page_path.read_text(encoding="utf-8").replace("__ACCESS_CODE__", access_code)
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

@router.get("/meeting-rooms/{room_id}/guests", dependencies=[Depends(require_guest_operator)])
def list_meeting_room_guests(room_id: str, db: Session = Depends(get_db)):
    rows = db.execute(text("""
        select a.guest_id,g.full_name,a.admitted_at,a.admitted_by,a.expires_at,
               a.last_used_at,a.use_count,a.revoked_at
        from public.meeting_room_guest_access a
        join public.guests g on g.id=a.guest_id
        where a.meeting_room_id=:room
        order by g.full_name
    """), {"room": room_id}).mappings().all()
    return [dict(row) for row in rows]


@router.post("/meeting-rooms/{room_id}/producer-link", dependencies=[Depends(require_guest_operator)])
def create_producer_meeting_link(room_id: str, payload: InterviewApproval, db: Session = Depends(get_db)):
    room = db.execute(text("""
        select m.*,i.editorial_approved,i.status as interview_status
        from public.meeting_rooms m join public.interviews i on i.id=m.interview_id
        where m.id=:id and m.provider='livekit' and m.status in ('ready','active')
    """), {"id": room_id}).mappings().first()
    if not room:
        raise HTTPException(404, "Active LiveKit meeting room not found.")
    if not room["editorial_approved"] or room["interview_status"] not in ("confirmed","guest_joined","guest_disconnected","in_progress"):
        raise HTTPException(409, "Interview editorial approval and guest confirmation are required.")
    provider = get_meeting_provider()
    if provider is None or getattr(provider, "configured", True) is False:
        raise HTTPException(503, "LiveKit is not configured on this server.")
    identity = "producer-" + uuid4().hex
    try:
        token = provider.create_participant_token(
            room["provider_room_name"],identity=identity,
            display_name="234 News Producer",ttl_minutes=15,
            can_publish=True,room_admin=True,
        )
    except Exception as exc:
        raise HTTPException(502, f"Producer token could not be created: {str(exc)[:500]}") from exc
    db.execute(text("""
        insert into public.meeting_participants
          (id,meeting_room_id,participant_identity,participant_role,connection_state)
        values (:id,:room,:identity,'producer','token_issued')
    """), {"id": str(uuid4()), "room": room_id, "identity": identity})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,event_type,event_payload)
        values (:id,:room,'producer_access_token_issued',cast(:payload as jsonb))
    """), {"id": str(uuid4()), "room": room_id,
           "payload": json.dumps({"approved_by": payload.approved_by, "ttl_minutes": 15})})
    db.commit()
    producer_url = (
        APP_PUBLIC_URL.rstrip("/") + "/api/guest-relations/producer/interview/" + room_id
        + "#server_url=" + quote(room["join_url"], safe="") + "&token=" + quote(token, safe="")
    )
    return {
        "producer_url": producer_url,
        "expires_in_seconds": 900,
        "permissions": "Room-scoped producer participant; token expires after 15 minutes.",
        "warning": "The fragment URL is a temporary bearer credential. Share it only with the assigned producer.",
    }


@router.post("/meeting-rooms/{room_id}/end", dependencies=[Depends(require_guest_operator)])
async def end_meeting_room(room_id: str, payload: InterviewApproval, db: Session = Depends(get_db)):
    room = db.execute(text("""
        select * from public.meeting_rooms where id=:id and status in ('ready','active')
    """), {"id": room_id}).mappings().first()
    if not room:
        raise HTTPException(404, "Active meeting room not found.")
    provider = get_meeting_provider()
    if provider is None or provider.name != room["provider"]:
        raise HTTPException(503, "The room's meeting provider is unavailable.")
    try:
        await provider.delete_room(room["provider_room_name"])
    except Exception as exc:
        raise HTTPException(502, f"Meeting room termination failed: {str(exc)[:500]}") from exc
    db.execute(text("update public.meeting_rooms set status='ended',ended_at=now() where id=:id"),
               {"id": room_id})
    db.execute(text("""
        update public.meeting_room_guest_access set revoked_at=coalesce(revoked_at,now())
        where meeting_room_id=:id
    """), {"id": room_id})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,event_type,event_payload)
        values (:id,:room,'meeting_room_terminated_by_producer',cast(:payload as jsonb))
    """), {"id": str(uuid4()), "room": room_id,
           "payload": json.dumps({"approved_by": payload.approved_by})})
    db.commit()
    return {"ended": True, "room_id": room_id, "guest_links_revoked": True}


@router.get("/producer/interview/{room_id}", response_class=HTMLResponse)
def producer_interview_page(room_id: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", room_id):
        raise HTTPException(404, "Meeting room not found.")
    room = db.execute(text("""
        select id from public.meeting_rooms where id=:id
          and provider='livekit' and status in ('ready','active') and expires_at>now()
    """), {"id": room_id}).scalar()
    if not room:
        raise HTTPException(404, "Meeting room not found or expired.")
    page_path = Path(__file__).resolve().parent / "static" / "meeting-producer.html"
    if not page_path.is_file():
        raise HTTPException(503, "Producer meeting page is not installed.")
    page = page_path.read_text(encoding="utf-8")
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/webhooks/livekit")
async def receive_livekit_webhook(request: Request, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    try:
        from livekit import api
    except ImportError as exc:
        raise HTTPException(503, "LiveKit SDK is not installed on this host.") from exc
    from app.config import LIVEKIT_API_KEY, LIVEKIT_API_SECRET
    if not LIVEKIT_API_KEY or not LIVEKIT_API_SECRET:
        raise HTTPException(503, "LiveKit webhook verification is not configured.")
    body = await request.body()
    bearer = (authorization or "").removeprefix("Bearer ").strip()
    if not bearer:
        raise HTTPException(401, "LiveKit webhook signature is required.")
    try:
        verified = api.WebhookReceiver(api.TokenVerifier(LIVEKIT_API_KEY, LIVEKIT_API_SECRET))
        event = verified.receive(body.decode("utf-8"), bearer)
    except Exception as exc:
        raise HTTPException(401, "LiveKit webhook signature verification failed.") from exc
    payload = json.loads(body.decode("utf-8"))
    event_type = str(payload.get("event") or "")
    room_name = str((payload.get("room") or {}).get("name") or "")
    identity = str((payload.get("participant") or {}).get("identity") or "")
    room = db.execute(text("select id,interview_id from public.meeting_rooms where provider='livekit' and provider_room_name=:name"),
                      {"name": room_name}).mappings().first()
    if not room:
        return {"accepted": True, "matched": False}
    participant = None
    if identity:
        participant = db.execute(text("""
            select id,guest_id,participant_role from public.meeting_participants
            where meeting_room_id=:room and participant_identity=:identity
        """), {"room": room["id"], "identity": identity}).mappings().first()
    if event_type == "participant_joined" and participant:
        db.execute(text("""
            update public.meeting_participants set joined_at=coalesce(joined_at,now()),
            left_at=null,connection_state='joined' where id=:id
        """), {"id": participant["id"]})
        db.execute(text("update public.meeting_rooms set status='active' where id=:id"), {"id": room["id"]})
        if participant["participant_role"] == "guest":
            db.execute(text("""
                update public.interviews set status='guest_joined',attendance_status='joined',updated_at=now()
                where id=:id
            """), {"id": room["interview_id"]})
    elif event_type == "participant_left" and participant:
        db.execute(text("""
            update public.meeting_participants set left_at=now(),connection_state='disconnected'
            where id=:id
        """), {"id": participant["id"]})
        if participant["participant_role"] == "guest":
            db.execute(text("""
                update public.interviews set status='guest_disconnected',
                attendance_status='temporarily_disconnected',updated_at=now() where id=:id
            """), {"id": room["interview_id"]})
    elif event_type == "room_finished":
        db.execute(text("update public.meeting_rooms set status='ended',ended_at=now() where id=:id"),
                   {"id": room["id"]})
    db.execute(text("""
        insert into public.meeting_events(id,meeting_room_id,participant_id,event_type,event_payload)
        values (:id,:room,:participant,:type,cast(:payload as jsonb))
    """), {"id": str(uuid4()), "room": room["id"], "participant": participant["id"] if participant else None,
           "type": event_type or "unknown", "payload": json.dumps({
               "event_id": getattr(event, "id", None), "participant_identity": identity
           })})
    db.commit()
    return {"accepted": True, "matched": True, "event": event_type}

@router.post("/interviews/{interview_id}/attendance", dependencies=[Depends(require_guest_operator)])
def update_interview_attendance(interview_id: str, payload: AttendanceUpdate, db: Session = Depends(get_db)):
    interview = db.execute(text("select * from public.interviews where id=:id"), {"id": interview_id}).mappings().first()
    if not interview:
        raise HTTPException(404, "Interview not found")
    status = payload.status
    if status == "absent":
        if not interview["confirmed_start_at"]:
            raise HTTPException(409, "An unconfirmed proposed guest cannot be marked absent.")
        fallback = db.execute(text("select * from public.programme_fallbacks where interview_id=:id and status='prepared'"),
                              {"id": interview_id}).mappings().first()
        if not fallback:
            raise HTTPException(409, "No prepared fallback exists.")
        minimum_wait = int(fallback["trigger_after_minutes"] or 5)
        eligible_at = interview["confirmed_start_at"] + timedelta(minutes=minimum_wait)
        if datetime.now(timezone.utc) < eligible_at:
            raise HTTPException(409, f"Wait until {eligible_at.isoformat()} before marking the guest absent.")
        db.execute(text("update public.programme_fallbacks set status='activated',activated_at=now() where id=:id"),
                   {"id": fallback["id"]})
        db.execute(text("update public.interviews set status='fallback_activated',attendance_status='absent',updated_at=now() where id=:id"),
                   {"id": interview_id})
        db.commit()
        return {"attendance": "absent", "fallback_activated": True, "fallback_id": fallback["id"]}
    mapped = {
        "waiting_for_guest": ("waiting_for_guest", "waiting_for_guest"),
        "joined": ("guest_joined", "joined"),
        "connection_problems": ("guest_disconnected", "connection_problems"),
        "temporarily_disconnected": ("guest_disconnected", "temporarily_disconnected"),
        "cancelled": ("cancelled", "cancelled"),
        "in_progress": ("in_progress", "in_progress"),
        "completed": ("completed", "completed"),
    }
    interview_status, attendance = mapped[status]
    db.execute(text("update public.interviews set status=:status,attendance_status=:attendance,updated_at=now() where id=:id"),
               {"status": interview_status, "attendance": attendance, "id": interview_id})
    db.commit()
    return {"attendance": attendance, "interview_status": interview_status, "fallback_activated": False}
