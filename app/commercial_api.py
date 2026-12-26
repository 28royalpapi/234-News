from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import APP_ENV, NEWSROOM_API_KEY
from app.db import get_db
from app.models import Programme, ProgrammeOccurrence, ProgrammeSlot
from app.commercial_models import (
    Advertiser, AdvertiserContact, AdvertisingAgency, SponsorshipPackage,
    CampaignDealReview, CampaignPlacementReview,
    CampaignDeal, CampaignPlacement, CampaignDelivery, CommercialInvoice,
    CommercialPayment,
)

router = APIRouter(prefix="/api/commercial", tags=["commercial management"])


def require_commercial_operator(x_newsroom_key: str | None = Header(default=None)) -> None:
    if APP_ENV == "production" and not NEWSROOM_API_KEY:
        raise HTTPException(503, "Commercial operator access key is not configured")
    if NEWSROOM_API_KEY and not secrets.compare_digest(x_newsroom_key or "", NEWSROOM_API_KEY):
        raise HTTPException(401, "Valid X-Newsroom-Key header required")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _decimal(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


def _advertiser(row: Advertiser) -> dict:
    return {
        "id": row.id, "legal_name": row.legal_name, "brand_name": row.brand_name,
        "industry": row.industry, "website": row.website, "country": row.country,
        "status": row.status, "notes": row.notes, "created_at": row.created_at.isoformat(),
    }


def _package(row: SponsorshipPackage, programme_name: str | None = None) -> dict:
    return {
        "id": row.id, "slug": row.slug, "programme_id": row.programme_id,
        "programme": programme_name, "package_type": row.package_type, "name": row.name,
        "description": row.description, "deliverables": row.deliverables,
        "base_price": _decimal(row.base_price), "currency": row.currency,
        "quote_required": row.quote_required, "status": row.status,
    }


def _deal(row: CampaignDeal, advertiser_name: str | None = None) -> dict:
    return {
        "id": row.id, "reference": row.reference, "advertiser_id": row.advertiser_id,
        "advertiser": advertiser_name, "agency_id": row.agency_id,
        "campaign_name": row.campaign_name, "objective": row.objective,
        "start_date": row.start_date.isoformat(), "end_date": row.end_date.isoformat(),
        "proposed_amount": _decimal(row.proposed_amount),
        "agreed_amount": _decimal(row.agreed_amount), "currency": row.currency,
        "status": row.status, "contract_uri": row.contract_uri,
        "editorial_independence_acknowledged": row.editorial_independence_acknowledged,
        "approved_by": row.approved_by,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "activated_by": row.activated_by,
        "activated_at": row.activated_at.isoformat() if row.activated_at else None,
        "notes": row.notes,
    }


def _placement(row: CampaignPlacement, programme_name: str | None = None) -> dict:
    return {
        "id": row.id, "deal_id": row.deal_id, "package_id": row.package_id,
        "programme_id": row.programme_id, "programme": programme_name, "programme_occurrence_id": row.programme_occurrence_id,
        "placement_key": row.placement_key, "placement_type": row.placement_type,
        "scheduled_at": row.scheduled_at.isoformat(), "duration_seconds": row.duration_seconds,
        "sponsor_label": row.sponsor_label, "creative_asset_uri": row.creative_asset_uri,
        "creative_rights_status": row.creative_rights_status, "label_reviewed": row.label_reviewed,
        "status": row.status, "approved_by": row.approved_by,
    }


class AdvertiserCreate(BaseModel):
    legal_name: str = Field(min_length=2, max_length=240)
    brand_name: str = Field(min_length=2, max_length=180)
    industry: str = Field(default="other", max_length=120)
    website: str = Field(default="", max_length=1200)
    country: str = Field(default="Nigeria", max_length=80)
    notes: str = Field(default="", max_length=4000)


class AdvertiserContactCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    role: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=320)
    phone: str = Field(default="", max_length=80)
    preferred_channel: str = Field(default="email", pattern=r"^(email|phone|official_form|other)$")
    is_primary: bool = False
    contact_permission_recorded: bool = False
    do_not_contact: bool = False
    notes: str = Field(default="", max_length=3000)


class AgencyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    website: str = Field(default="", max_length=1200)
    contact_name: str = Field(default="", max_length=180)
    contact_email: str = Field(default="", max_length=320)
    contact_phone: str = Field(default="", max_length=80)
    notes: str = Field(default="", max_length=3000)


class DealCreate(BaseModel):
    advertiser_id: str
    agency_id: str | None = None
    campaign_name: str = Field(min_length=3, max_length=240)
    objective: str = Field(default="", max_length=5000)
    start_date: date
    end_date: date
    proposed_amount: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")
    notes: str = Field(default="", max_length=5000)


class DealReview(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    approve: bool
    editorial_independence_acknowledged: bool = False
    review_note: str = Field(default="", max_length=4000)


class DealActivation(BaseModel):
    activated_by: str = Field(min_length=2, max_length=180)
    agreed_amount: Decimal = Field(gt=0)
    contract_uri: str = Field(min_length=8, max_length=1200)
    note: str = Field(default="", max_length=3000)


class PlacementCreate(BaseModel):
    deal_id: str
    package_id: str
    programme_occurrence_id: str
    placement_key: str = Field(min_length=2, max_length=100)
    placement_type: str = Field(min_length=2, max_length=60)
    scheduled_at: datetime
    duration_seconds: int = Field(default=15, ge=1, le=1800)
    sponsor_label: str = Field(min_length=2, max_length=240)
    creative_asset_uri: str = Field(min_length=8, max_length=1200)
    notes: str = Field(default="", max_length=3000)


class PlacementReview(BaseModel):
    reviewer_name: str = Field(min_length=2, max_length=180)
    decision: str = Field(pattern=r"^(approve|reject|hold)$")
    creative_rights_checked: bool = False
    sponsor_label_checked: bool = False
    brand_safety_checked: bool = False
    review_note: str = Field(default="", max_length=4000)


class DeliveryCreate(BaseModel):
    delivered_at: datetime
    actual_duration_seconds: int = Field(ge=1, le=1800)
    proof_uri: str = Field(min_length=8, max_length=1200)
    measurement_source: str = Field(default="", max_length=180)
    measurement_method: str = Field(default="", max_length=120)
    impressions: int | None = Field(default=None, ge=0)
    unique_viewers: int | None = Field(default=None, ge=0)
    completed_views: int | None = Field(default=None, ge=0)
    audience_report_uri: str = Field(default="", max_length=1200)
    verified_by: str = Field(min_length=2, max_length=180)
    notes: str = Field(default="", max_length=3000)


class InvoiceCreate(BaseModel):
    deal_id: str
    invoice_number: str = Field(min_length=3, max_length=80)
    issue_date: date
    due_date: date
    net_amount: Decimal = Field(gt=0)
    tax_amount: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")
    description: str = Field(default="", max_length=3000)
    issued_by: str = Field(min_length=2, max_length=180)


class PaymentCreate(BaseModel):
    payment_reference: str = Field(min_length=3, max_length=120)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")
    paid_at: datetime
    payment_method: str = Field(min_length=2, max_length=60)
    proof_uri: str = Field(default="", max_length=1200)
    reconciled_by: str = Field(min_length=2, max_length=180)
    notes: str = Field(default="", max_length=3000)


@router.get("/summary", dependencies=[Depends(require_commercial_operator)])
def commercial_summary(db: Session = Depends(get_db)):
    advertisers = db.query(func.count(Advertiser.id)).scalar() or 0
    packages = db.query(func.count(SponsorshipPackage.id)).filter(SponsorshipPackage.status == "active").scalar() or 0
    active_deals = db.query(func.count(CampaignDeal.id)).filter(CampaignDeal.status == "active").scalar() or 0
    reserved = db.query(func.count(CampaignPlacement.id)).filter(CampaignPlacement.status.in_(("reserved", "creative_review", "approved"))).scalar() or 0
    delivered = db.query(func.count(CampaignDelivery.id)).scalar() or 0
    invoice_rows = db.query(
        CommercialInvoice.currency,
        func.coalesce(func.sum(CommercialInvoice.total_amount), 0).label("invoiced"),
    ).filter(CommercialInvoice.status != "cancelled").group_by(CommercialInvoice.currency).all()
    payment_rows = db.query(
        CommercialPayment.currency,
        func.coalesce(func.sum(CommercialPayment.amount), 0).label("paid"),
    ).group_by(CommercialPayment.currency).all()
    invoices_by_currency = {row.currency: Decimal(row.invoiced) for row in invoice_rows}
    payments_by_currency = {row.currency: Decimal(row.paid) for row in payment_rows}
    currencies = sorted(set(invoices_by_currency) | set(payments_by_currency))
    financial_totals = [{
        "currency": currency,
        "invoiced": str(invoices_by_currency.get(currency, Decimal("0"))),
        "payments_reconciled": str(payments_by_currency.get(currency, Decimal("0"))),
        "outstanding": str(invoices_by_currency.get(currency, Decimal("0")) - payments_by_currency.get(currency, Decimal("0"))),
    } for currency in currencies]
    return {
        "advertisers": int(advertisers), "active_sponsorship_packages": int(packages),
        "active_campaigns": int(active_deals), "reserved_placements": int(reserved),
        "verified_deliveries": int(delivered),
        "financial_totals": financial_totals,
        "pricing_note": "Programme packages are quote-based. No fixed price or audience guarantee is assumed.",
    }


@router.get("/advertisers", dependencies=[Depends(require_commercial_operator)])
def list_advertisers(status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Advertiser)
    if status:
        query = query.filter(Advertiser.status == status)
    return [_advertiser(row) for row in query.order_by(Advertiser.brand_name).limit(500).all()]


@router.post("/advertisers", dependencies=[Depends(require_commercial_operator)], status_code=201)
def create_advertiser(payload: AdvertiserCreate, db: Session = Depends(get_db)):
    row = Advertiser(
        legal_name=payload.legal_name.strip(), brand_name=payload.brand_name.strip(),
        industry=payload.industry.strip().lower(), website=payload.website.strip(),
        country=payload.country.strip(), notes=payload.notes.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _advertiser(row)


@router.post("/advertisers/{advertiser_id}/contacts", dependencies=[Depends(require_commercial_operator)], status_code=201)
def add_advertiser_contact(advertiser_id: str, payload: AdvertiserContactCreate, db: Session = Depends(get_db)):
    advertiser = db.query(Advertiser).filter(Advertiser.id == advertiser_id).first()
    if not advertiser:
        raise HTTPException(404, "Advertiser not found")
    if payload.is_primary:
        db.query(AdvertiserContact).filter(
            AdvertiserContact.advertiser_id == advertiser.id
        ).update({AdvertiserContact.is_primary: False})
    row = AdvertiserContact(advertiser_id=advertiser.id, **payload.model_dump())
    db.add(row)
    db.commit()
    return {"created": True, "contact_id": row.id, "advertiser_id": advertiser.id}


@router.get("/agencies", dependencies=[Depends(require_commercial_operator)])
def list_agencies(db: Session = Depends(get_db)):
    rows = db.query(AdvertisingAgency).order_by(AdvertisingAgency.name).limit(500).all()
    return [{
        "id": r.id, "name": r.name, "website": r.website, "contact_name": r.contact_name,
        "contact_email": r.contact_email, "status": r.status,
    } for r in rows]


@router.post("/agencies", dependencies=[Depends(require_commercial_operator)], status_code=201)
def create_agency(payload: AgencyCreate, db: Session = Depends(get_db)):
    if db.query(AdvertisingAgency).filter(func.lower(AdvertisingAgency.name) == payload.name.lower()).first():
        raise HTTPException(409, "Advertising agency already exists")
    row = AdvertisingAgency(**payload.model_dump())
    db.add(row)
    db.commit()
    return {"created": True, "agency_id": row.id, "name": row.name}


@router.get("/packages", dependencies=[Depends(require_commercial_operator)])
def list_packages(programme_id: str | None = None, db: Session = Depends(get_db)):
    query = db.query(SponsorshipPackage, Programme.name).join(
        Programme, Programme.id == SponsorshipPackage.programme_id
    ).filter(SponsorshipPackage.status == "active")
    if programme_id:
        query = query.filter(SponsorshipPackage.programme_id == programme_id)
    return [_package(row, name) for row, name in query.order_by(Programme.name, SponsorshipPackage.package_type).all()]


@router.get("/deals", dependencies=[Depends(require_commercial_operator)])
def list_deals(status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(CampaignDeal, Advertiser.brand_name).join(
        Advertiser, Advertiser.id == CampaignDeal.advertiser_id
    )
    if status:
        query = query.filter(CampaignDeal.status == status)
    return [_deal(row, brand) for row, brand in query.order_by(CampaignDeal.created_at.desc()).limit(500).all()]


@router.post("/deals", dependencies=[Depends(require_commercial_operator)], status_code=201)
def create_deal(payload: DealCreate, db: Session = Depends(get_db)):
    advertiser = db.query(Advertiser).filter(Advertiser.id == payload.advertiser_id).first()
    if not advertiser or advertiser.status in {"do_not_trade", "inactive"}:
        raise HTTPException(409, "Advertiser does not exist or is not eligible to trade")
    if payload.agency_id and not db.query(AdvertisingAgency).filter(AdvertisingAgency.id == payload.agency_id).first():
        raise HTTPException(404, "Advertising agency not found")
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Campaign end date must not precede its start date")
    row = CampaignDeal(
        reference="234-CMP-" + uuid4().hex[:10].upper(),
        status="draft", **payload.model_dump(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _deal(row, advertiser.brand_name)


@router.post("/deals/{deal_id}/submit", dependencies=[Depends(require_commercial_operator)])
def submit_deal(deal_id: str, db: Session = Depends(get_db)):
    row = db.query(CampaignDeal).filter(CampaignDeal.id == deal_id).first()
    if not row:
        raise HTTPException(404, "Campaign deal not found")
    if row.status != "draft":
        raise HTTPException(409, "Only a draft deal can be submitted")
    row.status = "proposed"
    row.updated_at = utcnow()
    db.commit()
    return {"submitted": True, "reference": row.reference, "status": row.status}


@router.post("/deals/{deal_id}/review", dependencies=[Depends(require_commercial_operator)])
def review_deal(deal_id: str, payload: DealReview, db: Session = Depends(get_db)):
    row = db.query(CampaignDeal).filter(CampaignDeal.id == deal_id).first()
    if not row:
        raise HTTPException(404, "Campaign deal not found")
    if row.status != "proposed":
        raise HTTPException(409, "Only a proposed deal can be reviewed")
    row.reviewed_by = payload.reviewer_name.strip()
    row.reviewed_at = utcnow()
    if payload.approve:
        if not payload.editorial_independence_acknowledged:
            raise HTTPException(422, "Reviewer must acknowledge that sponsorship cannot influence editorial coverage")
        row.status = "approved"
        row.editorial_independence_acknowledged = True
        row.approved_by = payload.reviewer_name.strip()
        row.approved_at = utcnow()
    else:
        row.status = "rejected"
        row.approved_by = None
        row.approved_at = None
    db.add(CampaignDealReview(
        deal_id=row.id, reviewer_name=payload.reviewer_name.strip(),
        decision="approve" if payload.approve else "reject",
        editorial_independence_acknowledged=payload.editorial_independence_acknowledged,
        review_note=payload.review_note.strip(),
    ))
    if payload.review_note.strip():
        row.notes = (row.notes + "\n" + f"Review: {payload.review_note.strip()}").strip()
    row.updated_at = utcnow()
    db.commit()
    return {"reviewed": True, "reference": row.reference, "status": row.status}


@router.post("/deals/{deal_id}/activate", dependencies=[Depends(require_commercial_operator)])
def activate_deal(deal_id: str, payload: DealActivation, db: Session = Depends(get_db)):
    row = db.query(CampaignDeal).filter(CampaignDeal.id == deal_id).first()
    if not row:
        raise HTTPException(404, "Campaign deal not found")
    if row.status != "approved":
        raise HTTPException(409, "A campaign must be approved before activation")
    if not row.editorial_independence_acknowledged or not row.approved_by:
        raise HTTPException(409, "Editorial independence approval is missing")
    row.status = "active"
    row.agreed_amount = payload.agreed_amount
    row.contract_uri = payload.contract_uri.strip()
    row.activated_by = payload.activated_by.strip()
    row.activated_at = utcnow()
    row.updated_at = utcnow()
    if payload.note.strip():
        row.notes = (row.notes + "\n" + f"Activation: {payload.note.strip()}").strip()
    db.commit()
    return {"activated": True, "reference": row.reference, "status": row.status, "agreed_amount": str(row.agreed_amount)}


@router.get("/occurrences", dependencies=[Depends(require_commercial_operator)])
def list_bookable_occurrences(
    days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
):
    now = utcnow()
    rows = db.query(ProgrammeOccurrence, ProgrammeSlot, Programme).join(
        ProgrammeSlot, ProgrammeSlot.id == ProgrammeOccurrence.slot_id
    ).join(
        Programme, Programme.id == ProgrammeSlot.programme_id
    ).filter(
        ProgrammeOccurrence.start_at >= now,
        ProgrammeOccurrence.start_at <= now + timedelta(days=days),
        ProgrammeOccurrence.status.notin_(("cancelled", "archived")),
        Programme.active.is_(True),
    ).order_by(ProgrammeOccurrence.start_at).limit(500).all()
    return [{
        "id": occurrence.id,
        "programme_id": programme.id,
        "programme": programme.name,
        "programme_slug": programme.slug,
        "start_at": occurrence.start_at.isoformat(),
        "end_at": occurrence.end_at.isoformat(),
        "timezone_name": occurrence.timezone_name,
        "status": occurrence.status,
    } for occurrence, slot, programme in rows]


@router.get("/placements", dependencies=[Depends(require_commercial_operator)])
def list_placements(status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(CampaignPlacement, Programme.name).join(Programme, Programme.id == CampaignPlacement.programme_id)
    if status:
        query = query.filter(CampaignPlacement.status == status)
    return [_placement(row, programme_name) for row, programme_name in query.order_by(CampaignPlacement.scheduled_at.desc()).limit(500).all()]


@router.post("/placements", dependencies=[Depends(require_commercial_operator)], status_code=201)
def create_placement(payload: PlacementCreate, db: Session = Depends(get_db)):
    deal = db.query(CampaignDeal).filter(CampaignDeal.id == payload.deal_id).first()
    if not deal or deal.status != "active":
        raise HTTPException(409, "A placement requires an active approved campaign deal")
    package = db.query(SponsorshipPackage).filter(
        SponsorshipPackage.id == payload.package_id, SponsorshipPackage.status == "active"
    ).first()
    if not package:
        raise HTTPException(404, "Active sponsorship package not found")
    occurrence = db.query(ProgrammeOccurrence, ProgrammeSlot).join(
        ProgrammeSlot, ProgrammeSlot.id == ProgrammeOccurrence.slot_id
    ).filter(ProgrammeOccurrence.id == payload.programme_occurrence_id).with_for_update().first()
    if not occurrence:
        raise HTTPException(404, "Programme occurrence not found")
    programme_slot = occurrence[1]
    if package.programme_id != programme_slot.programme_id:
        raise HTTPException(409, "Sponsorship package does not belong to the selected programme")
    if not deal.start_date <= payload.scheduled_at.date() <= deal.end_date:
        raise HTTPException(409, "Placement time is outside the contracted campaign dates")
    if payload.scheduled_at.tzinfo is None or payload.scheduled_at.utcoffset() is None:
        raise HTTPException(422, "Placement time must include an explicit timezone")
    if payload.scheduled_at < occurrence[0].start_at or payload.scheduled_at >= occurrence[0].end_at:
        raise HTTPException(409, "Placement time must fall inside the selected programme occurrence")
    placement_end = payload.scheduled_at + timedelta(seconds=payload.duration_seconds)
    if placement_end > occurrence[0].end_at:
        raise HTTPException(409, "The full placement duration must fit inside the programme occurrence")
    if db.query(CampaignPlacement).filter(
        CampaignPlacement.programme_occurrence_id == occurrence[0].id,
        CampaignPlacement.placement_key == payload.placement_key,
    ).first():
        raise HTTPException(409, "That placement position is already reserved for this programme occurrence")
    existing_placements = db.query(CampaignPlacement).filter(
        CampaignPlacement.programme_occurrence_id == occurrence[0].id,
        CampaignPlacement.status.notin_(("cancelled", "missed")),
    ).all()
    for existing in existing_placements:
        existing_end = existing.scheduled_at + timedelta(seconds=existing.duration_seconds)
        if payload.scheduled_at < existing_end and existing.scheduled_at < placement_end:
            raise HTTPException(409, "The requested ad time overlaps another reserved placement")
    row = CampaignPlacement(
        deal_id=deal.id, package_id=package.id, programme_id=programme_slot.programme_id,
        programme_occurrence_id=occurrence[0].id, placement_key=payload.placement_key,
        placement_type=payload.placement_type, scheduled_at=payload.scheduled_at,
        duration_seconds=payload.duration_seconds, sponsor_label=payload.sponsor_label.strip(),
        creative_asset_uri=payload.creative_asset_uri.strip(), status="creative_review",
        creative_rights_status="pending_review", label_reviewed=False, notes=payload.notes.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _placement(row)


@router.post("/placements/{placement_id}/review", dependencies=[Depends(require_commercial_operator)])
def review_placement(placement_id: str, payload: PlacementReview, db: Session = Depends(get_db)):
    row = db.query(CampaignPlacement).filter(CampaignPlacement.id == placement_id).first()
    if not row:
        raise HTTPException(404, "Campaign placement not found")
    if row.status not in {"creative_review", "reserved"}:
        raise HTTPException(409, "Placement is not awaiting creative review")
    row.reviewed_by = payload.reviewer_name.strip()
    row.reviewed_at = utcnow()
    if payload.decision == "approve":
        missing = [
            name for name, ok in (
                ("creative rights", payload.creative_rights_checked),
                ("sponsor label", payload.sponsor_label_checked),
                ("brand safety", payload.brand_safety_checked),
            ) if not ok
        ]
        if missing:
            raise HTTPException(422, "Placement approval requires: " + ", ".join(missing))
        row.creative_rights_status = "cleared"
        row.label_reviewed = True
        row.status = "approved"
        row.approved_by = payload.reviewer_name.strip()
        row.approved_at = utcnow()
    elif payload.decision == "reject":
        row.creative_rights_status = "rejected"
        row.status = "cancelled"
        row.approved_by = None
        row.approved_at = None
    db.add(CampaignPlacementReview(
        placement_id=row.id, reviewer_name=payload.reviewer_name.strip(),
        decision=payload.decision, creative_rights_checked=payload.creative_rights_checked,
        sponsor_label_checked=payload.sponsor_label_checked, brand_safety_checked=payload.brand_safety_checked,
        review_note=payload.review_note.strip(),
    ))
    if payload.review_note.strip():
        row.notes = (row.notes + "\n" + f"Review: {payload.review_note.strip()}").strip()
    row.updated_at = utcnow()
    db.commit()
    return {"reviewed": True, "placement_id": row.id, "status": row.status}


@router.post("/placements/{placement_id}/delivery", dependencies=[Depends(require_commercial_operator)], status_code=201)
def record_delivery(placement_id: str, payload: DeliveryCreate, db: Session = Depends(get_db)):
    row = db.query(CampaignPlacement).filter(CampaignPlacement.id == placement_id).first()
    if not row:
        raise HTTPException(404, "Campaign placement not found")
    if row.status != "approved":
        raise HTTPException(409, "Only an approved placement can be recorded as delivered")
    if payload.delivered_at.tzinfo is None or payload.delivered_at.utcoffset() is None:
        raise HTTPException(422, "Delivery timestamp must include an explicit timezone")
    if db.query(CampaignDelivery).filter(CampaignDelivery.placement_id == row.id).first():
        raise HTTPException(409, "Delivery evidence already exists for this placement")
    reported_metrics = any(value is not None for value in (payload.impressions, payload.unique_viewers, payload.completed_views))
    if reported_metrics and (not payload.measurement_source.strip() or not payload.measurement_method.strip() or not payload.audience_report_uri.strip()):
        raise HTTPException(422, "Audience metrics require a named measurement source, method and supporting report URI")
    delivery = CampaignDelivery(placement_id=row.id, **payload.model_dump())
    db.add(delivery)
    row.status = "delivered"
    row.updated_at = utcnow()
    db.commit()
    db.refresh(delivery)
    return {"recorded": True, "delivery_id": delivery.id, "placement_id": row.id}


@router.get("/invoices", dependencies=[Depends(require_commercial_operator)])
def list_invoices(status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(CommercialInvoice)
    if status:
        query = query.filter(CommercialInvoice.status == status)
    rows = query.order_by(CommercialInvoice.issue_date.desc()).limit(500).all()
    return [{
        "id": r.id, "deal_id": r.deal_id, "invoice_number": r.invoice_number,
        "issue_date": r.issue_date.isoformat(), "due_date": r.due_date.isoformat(),
        "net_amount": str(r.net_amount), "tax_amount": str(r.tax_amount),
        "total_amount": str(r.total_amount), "currency": r.currency, "status": r.status,
    } for r in rows]


@router.post("/invoices", dependencies=[Depends(require_commercial_operator)], status_code=201)
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db)):
    deal = db.query(CampaignDeal).filter(CampaignDeal.id == payload.deal_id).first()
    if not deal or deal.status not in {"active", "completed"}:
        raise HTTPException(409, "An invoice requires an approved active or completed deal")
    if payload.due_date < payload.issue_date:
        raise HTTPException(422, "Invoice due date must not precede its issue date")
    if payload.currency != deal.currency:
        raise HTTPException(409, "Invoice currency must match the contracted campaign currency")
    if db.query(CommercialInvoice).filter(CommercialInvoice.invoice_number == payload.invoice_number).first():
        raise HTTPException(409, "Invoice number already exists")
    total = payload.net_amount + payload.tax_amount
    row = CommercialInvoice(
        deal_id=deal.id, invoice_number=payload.invoice_number.strip(),
        issue_date=payload.issue_date, due_date=payload.due_date,
        net_amount=payload.net_amount, tax_amount=payload.tax_amount, total_amount=total,
        currency=payload.currency, description=payload.description.strip(),
        issued_by=payload.issued_by.strip(), status="issued",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"created": True, "invoice_id": row.id, "invoice_number": row.invoice_number, "total_amount": str(total)}


@router.get("/invoices/{invoice_id}/payments", dependencies=[Depends(require_commercial_operator)])
def list_invoice_payments(invoice_id: str, db: Session = Depends(get_db)):
    invoice = db.query(CommercialInvoice).filter(CommercialInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    rows = db.query(CommercialPayment).filter(CommercialPayment.invoice_id == invoice.id).order_by(CommercialPayment.paid_at).all()
    return [{
        "id": p.id, "payment_reference": p.payment_reference, "amount": str(p.amount),
        "currency": p.currency, "paid_at": p.paid_at.isoformat(), "payment_method": p.payment_method,
        "proof_uri": p.proof_uri, "reconciled_by": p.reconciled_by,
    } for p in rows]


@router.post("/invoices/{invoice_id}/payments", dependencies=[Depends(require_commercial_operator)], status_code=201)
def record_payment(invoice_id: str, payload: PaymentCreate, db: Session = Depends(get_db)):
    invoice = db.query(CommercialInvoice).filter(CommercialInvoice.id == invoice_id).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if invoice.status == "cancelled":
        raise HTTPException(409, "A cancelled invoice cannot receive payments")
    if payload.paid_at.tzinfo is None or payload.paid_at.utcoffset() is None:
        raise HTTPException(422, "Payment timestamp must include an explicit timezone")
    if payload.currency != invoice.currency:
        raise HTTPException(409, "Payment currency must match invoice currency")
    if db.query(CommercialPayment).filter(CommercialPayment.payment_reference == payload.payment_reference).first():
        raise HTTPException(409, "Payment reference already exists")
    paid = db.query(func.coalesce(func.sum(CommercialPayment.amount), 0)).filter(
        CommercialPayment.invoice_id == invoice.id
    ).scalar()
    outstanding = Decimal(invoice.total_amount) - Decimal(paid)
    if payload.amount > outstanding:
        raise HTTPException(409, f"Payment exceeds outstanding invoice balance of {outstanding}")
    row = CommercialPayment(invoice_id=invoice.id, **payload.model_dump())
    db.add(row)
    new_paid = Decimal(paid) + payload.amount
    invoice.status = "paid" if new_paid == Decimal(invoice.total_amount) else "part_paid"
    db.commit()
    return {
        "recorded": True, "payment_reference": row.payment_reference,
        "amount_paid": str(new_paid), "outstanding_balance": str(Decimal(invoice.total_amount) - new_paid),
        "invoice_status": invoice.status,
    }


@router.get("/deals/{deal_id}/reviews", dependencies=[Depends(require_commercial_operator)])
def list_deal_reviews(deal_id: str, db: Session = Depends(get_db)):
    if not db.query(CampaignDeal.id).filter(CampaignDeal.id == deal_id).first():
        raise HTTPException(404, "Campaign deal not found")
    rows = db.query(CampaignDealReview).filter(
        CampaignDealReview.deal_id == deal_id
    ).order_by(CampaignDealReview.created_at.desc()).all()
    return [{
        "id": r.id, "reviewer_name": r.reviewer_name, "decision": r.decision,
        "editorial_independence_acknowledged": r.editorial_independence_acknowledged,
        "review_note": r.review_note, "created_at": r.created_at.isoformat(),
    } for r in rows]


@router.get("/placements/{placement_id}/reviews", dependencies=[Depends(require_commercial_operator)])
def list_placement_reviews(placement_id: str, db: Session = Depends(get_db)):
    if not db.query(CampaignPlacement.id).filter(CampaignPlacement.id == placement_id).first():
        raise HTTPException(404, "Campaign placement not found")
    rows = db.query(CampaignPlacementReview).filter(
        CampaignPlacementReview.placement_id == placement_id
    ).order_by(CampaignPlacementReview.created_at.desc()).all()
    return [{
        "id": r.id, "reviewer_name": r.reviewer_name, "decision": r.decision,
        "creative_rights_checked": r.creative_rights_checked,
        "sponsor_label_checked": r.sponsor_label_checked,
        "brand_safety_checked": r.brand_safety_checked,
        "review_note": r.review_note, "created_at": r.created_at.isoformat(),
    } for r in rows]
@router.get("/placements/{placement_id}/delivery", dependencies=[Depends(require_commercial_operator)])
def get_placement_delivery(placement_id: str, db: Session = Depends(get_db)):
    delivery = db.query(CampaignDelivery).filter(CampaignDelivery.placement_id == placement_id).first()
    if not delivery:
        raise HTTPException(404, "No delivery evidence found for placement")
    return {
        "id": delivery.id, "placement_id": delivery.placement_id,
        "delivered_at": delivery.delivered_at.isoformat(),
        "actual_duration_seconds": delivery.actual_duration_seconds,
        "proof_uri": delivery.proof_uri, "measurement_source": delivery.measurement_source,
        "measurement_method": delivery.measurement_method, "impressions": delivery.impressions,
        "unique_viewers": delivery.unique_viewers, "completed_views": delivery.completed_views,
        "audience_report_uri": delivery.audience_report_uri, "verified_by": delivery.verified_by,
    }
