from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query
import httpx
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import APP_ENV, NEWSROOM_API_KEY
from app.db import get_db
from app.services.guest_discovery import discover_professional_candidates, verify_public_professional_email_on_source
from app.services.guest_mailbox import fetch_unread_guest_replies, mark_guest_reply_seen
from app.services.guest_research import guest_research_messages, validate_guest_profile_payload
from app.services.llm_provider import get_structured_provider
from app.config import OLLAMA_TIMEOUT_SECONDS
from app.services.guest_relations import (
    build_invitation_body, canonical_contact_hash, classify_guest_reply,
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

class GuestResponseInput(BaseModel):
    invitation_id: str
    provider_message_id: str = Field(min_length=3, max_length=500)
    thread_id: str | None = Field(default=None, max_length=500)
    subject: str | None = Field(default=None, max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    received_at: datetime | None = None
    proposed_times: list[str] = Field(default_factory=list, max_length=10)

class InterviewCreate(BaseModel):
    guest_id: str
    programme_id: str
    occurrence_id: str | None = None
    invitation_id: str | None = None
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

class AttendanceUpdate(BaseModel):
    status: str = Field(pattern=r"^(waiting_for_guest|joined|connection_problems|temporarily_disconnected|absent|cancelled|in_progress|completed)$")
    note: str | None = Field(default=None, max_length=1000)

@router.get("/summary", dependencies=[Depends(require_guest_operator)])
def guest_summary(db: Session = Depends(get_db)):
    guests = db.execute(text("select relationship_status, count(*)::int as n from public.guests group by relationship_status")).mappings().all()
    invitations = db.execute(text("select status, count(*)::int as n from public.guest_invitations group by status")).mappings().all()
    interviews = db.execute(text("select status, count(*)::int as n from public.interviews group by status")).mappings().all()
    return {
        "guests": {row["relationship_status"]: row["n"] for row in guests},
        "invitations": {row["status"]: row["n"] for row in invitations},
        "interviews": {row["status"]: row["n"] for row in interviews},
        "email": {
            "provider": "SMTP/IMAP adapter",
            "smtp_configured": all(os.getenv(key) for key in ("GUEST_SMTP_HOST","GUEST_SMTP_USER","GUEST_SMTP_PASSWORD","GUEST_SMTP_FROM")),
            "imap_configured": all(os.getenv(key) for key in ("GUEST_IMAP_HOST","GUEST_IMAP_USER","GUEST_IMAP_PASSWORD")),
        },
        "meetings": {"provider": "LiveKit/Jitsi abstraction", "configured": False},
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
        select i.id,i.topic,i.subject,i.status,i.proposed_start_at,i.duration_minutes,
               i.format,i.created_at,g.full_name,p.name as programme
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
               r.requires_human_review,r.processed_at,g.id as guest_id,g.full_name,
               i.topic,i.status as invitation_status,p.name as programme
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
        select i.id,i.topic,i.status,i.attendance_status,i.proposed_start_at,
               i.confirmed_start_at,i.end_at,i.format,i.recording_consent_status,
               p.name as programme,g.full_name
        from public.interviews i
        left join public.programmes p on p.id=i.programme_id
        left join public.interview_guests ig on ig.interview_id=i.id
        left join public.guests g on g.id=ig.guest_id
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
    row = db.execute(text("""
        select i.*,g.full_name,c.contact_value,c.classification,c.method_type
        from public.guest_invitations i join public.guests g on g.id=i.guest_id
        join public.guest_contact_methods c on c.id=i.contact_method_id
        where i.id=:id
    """), {"id": invitation_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Invitation not found")
    if row["status"] not in ("awaiting_editorial_approval", "draft"):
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
    try:
        message_id = send_smtp_message(recipient=row["contact_value"], subject=row["subject"], body=row["body"])
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"SMTP send failed: {exc}") from exc
    db.execute(text("""
        update public.guest_invitations set status='sent',approved_by=:editor,approved_at=now(),
        sent_at=now(),provider_message_id=:message,updated_at=now() where id=:id
    """), {"editor": payload.approved_by, "message": message_id, "id": invitation_id})
    db.execute(text("""
        update public.guests set relationship_status='invitation_sent',updated_at=now() where id=:id
    """), {"id": row["guest_id"]})
    db.execute(text("""
        insert into public.guest_relationship_events(id,guest_id,event_type,previous_status,new_status,actor_type,actor_ref,details)
        values (:id,:guest,'invitation_sent','invitation_prepared','invitation_sent','editor',:editor,cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": row["guest_id"], "editor": payload.approved_by,
           "details": __import__("json").dumps({"invitation_id": invitation_id, "smtp_message_id": message_id})})
    db.commit()
    return {"sent": True, "status": "sent", "delivery_status": "not_confirmed", "message_id": message_id}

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
        values (:id,:invitation,:mid,:thread,:subject,:received,:body,:intent,cast(:times as jsonb),:confidence,true,now())
    """), {
        "id": response_id, "invitation": payload.invitation_id, "mid": payload.provider_message_id,
        "thread": payload.thread_id, "subject": payload.subject, "received": received,
        "body": payload.body[:4000], "intent": intent, "times": json.dumps(payload.proposed_times),
        "confidence": confidence,
    })
    status_map = {
        "acceptance": ("interested", "interested"),
        "decline": ("declined", "declined"),
        "reschedule": ("reschedule_requested", "negotiating_availability"),
        "request_information": ("requested_information", "requested_information"),
        "delegate": ("requested_information", "requested_information"),
        "meeting_format_question": ("requested_information", "requested_information"),
        "unsubscribe": ("cancelled", "do_not_contact"),
        "needs_human_review": ("awaiting_response", "awaiting_response"),
        "bounce": ("bounced", "awaiting_response"),
    }
    invite_status, guest_status = status_map[intent]
    db.execute(text("update public.guest_invitations set status=:status,updated_at=now() where id=:id"),
               {"status": invite_status, "id": payload.invitation_id})
    db.execute(text("update public.guests set relationship_status=:status,updated_at=now() where id=:id"),
               {"status": guest_status, "id": invitation["guest_id"]})
    if intent == "unsubscribe":
        contact = db.execute(text("select contact_value from public.guest_contact_methods where id=:id"),
                              {"id": invitation["contact_method_id"]}).scalar()
        db.execute(text("""
            insert into public.guest_do_not_contact(id,guest_id,contact_hash,reason,source,active)
            values (:id,:guest,:hash,'Recipient requested no further invitations','email_reply',true)
        """), {"id": str(uuid4()), "guest": invitation["guest_id"],
               "hash": canonical_contact_hash(contact or "")})
    db.execute(text("""
        insert into public.guest_relationship_events(id,guest_id,event_type,previous_status,new_status,actor_type,details)
        values (:id,:guest,'guest_response_received',:old,:new,'email_gateway',cast(:details as jsonb))
    """), {"id": str(uuid4()), "guest": invitation["guest_id"], "old": None,
           "new": guest_status, "details": json.dumps({"response_id": response_id, "intent": intent, "confidence": confidence})})
    db.commit()
    return {"id": response_id, "intent": intent, "confidence": confidence,
            "requires_human_review": True, "booking_confirmed": False}

@router.post("/interviews", status_code=201, dependencies=[Depends(require_guest_operator)])
def create_interview(payload: InterviewCreate, db: Session = Depends(get_db)):
    guest = db.execute(text("select id,full_name from public.guests where id=:id"), {"id": payload.guest_id}).mappings().first()
    if not guest:
        raise HTTPException(404, "Guest not found")
    if not db.execute(text("select id from public.programmes where id=:id and active"), {"id": payload.programme_id}).scalar():
        raise HTTPException(404, "Active programme not found")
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
    response = db.execute(text("""
        select r.*,i.guest_id from public.guest_responses r
        join public.guest_invitations i on i.id=r.invitation_id
        join public.interview_guests ig on ig.interview_id=:interview and ig.guest_id=i.guest_id
        where r.id=:response
    """), {"interview": interview_id, "response": payload.response_id}).mappings().first()
    if not response or response["intent"] != "acceptance":
        raise HTTPException(409, "A recorded guest acceptance is required; interest or a reschedule request is insufficient.")
    if payload.accepted_start_at.tzinfo is None or payload.accepted_start_at != interview["proposed_start_at"]:
        raise HTTPException(409, "The exact confirmed time must match the proposed time. Create a new proposal to reschedule.")
    import json
    accepted_options = response["proposed_times"] or []
    if payload.accepted_start_at.isoformat() not in accepted_options:
        raise HTTPException(409, "The guest reply must explicitly contain or be recorded against this exact accepted date and time.")
    duration = int((interview["end_at"] - interview["proposed_start_at"]).total_seconds() // 60)
    end_at = payload.accepted_start_at + timedelta(minutes=max(5, duration))
    db.execute(text("""
        update public.interviews set confirmed_start_at=:start,end_at=:end,status='confirmed',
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
