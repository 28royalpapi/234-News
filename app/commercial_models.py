from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Advertiser(Base):
    __tablename__ = "advertisers"
    __table_args__ = (Index("ix_advertisers_status_brand", "status", "brand_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    legal_name: Mapped[str] = mapped_column(String(240))
    brand_name: Mapped[str] = mapped_column(String(180))
    industry: Mapped[str] = mapped_column(String(120), default="other")
    website: Mapped[str] = mapped_column(String(1200), default="")
    country: Mapped[str] = mapped_column(String(80), default="Nigeria")
    status: Mapped[str] = mapped_column(String(32), default="prospect")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdvertiserContact(Base):
    __tablename__ = "advertiser_contacts"
    __table_args__ = (Index("ix_advertiser_contacts_advertiser", "advertiser_id", "is_primary"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    advertiser_id: Mapped[str] = mapped_column(ForeignKey("advertisers.id", ondelete="CASCADE"))
    full_name: Mapped[str] = mapped_column(String(180))
    role: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    preferred_channel: Mapped[str] = mapped_column(String(32), default="email")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_permission_recorded: Mapped[bool] = mapped_column(Boolean, default=False)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdvertisingAgency(Base):
    __tablename__ = "advertising_agencies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(240), unique=True)
    website: Mapped[str] = mapped_column(String(1200), default="")
    contact_name: Mapped[str] = mapped_column(String(180), default="")
    contact_email: Mapped[str] = mapped_column(String(320), default="")
    contact_phone: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(32), default="prospect")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SponsorshipPackage(Base):
    __tablename__ = "sponsorship_packages"
    __table_args__ = (
        UniqueConstraint("programme_id", "package_type", name="uq_sponsorship_package_programme_type"),
        Index("ix_sponsorship_packages_status", "status", "programme_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(140), unique=True)
    programme_id: Mapped[str] = mapped_column(ForeignKey("programmes.id", ondelete="CASCADE"))
    package_type: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    deliverables: Mapped[list] = mapped_column(JSON, default=list)
    base_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    quote_required: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(32), default="active")
    editorial_review_required: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignDeal(Base):
    __tablename__ = "campaign_deals"
    __table_args__ = (
        Index("ix_campaign_deals_status_dates", "status", "start_date", "end_date"),
        Index("ix_campaign_deals_advertiser", "advertiser_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    reference: Mapped[str] = mapped_column(String(48), unique=True)
    advertiser_id: Mapped[str] = mapped_column(ForeignKey("advertisers.id", ondelete="RESTRICT"))
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("advertising_agencies.id", ondelete="SET NULL"), nullable=True)
    campaign_name: Mapped[str] = mapped_column(String(240))
    objective: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    proposed_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    agreed_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    contract_uri: Mapped[str] = mapped_column(String(1200), default="")
    editorial_independence_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignPlacement(Base):
    __tablename__ = "campaign_placements"
    __table_args__ = (
        UniqueConstraint("programme_occurrence_id", "placement_key", name="uq_campaign_placement_occurrence_key"),
        Index("ix_campaign_placements_deal_status", "deal_id", "status"),
        Index("ix_campaign_placements_programme_time", "programme_id", "scheduled_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(ForeignKey("campaign_deals.id", ondelete="CASCADE"))
    package_id: Mapped[str] = mapped_column(ForeignKey("sponsorship_packages.id", ondelete="RESTRICT"))
    programme_id: Mapped[str] = mapped_column(ForeignKey("programmes.id", ondelete="RESTRICT"))
    programme_occurrence_id: Mapped[str] = mapped_column(ForeignKey("programme_occurrences.id", ondelete="RESTRICT"))
    placement_key: Mapped[str] = mapped_column(String(100))
    placement_type: Mapped[str] = mapped_column(String(60))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int] = mapped_column(Integer, default=15)
    sponsor_label: Mapped[str] = mapped_column(String(240))
    creative_asset_uri: Mapped[str] = mapped_column(String(1200), default="")
    creative_rights_status: Mapped[str] = mapped_column(String(32), default="pending_review")
    label_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="reserved")
    reviewed_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(180), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignDelivery(Base):
    __tablename__ = "campaign_deliveries"
    __table_args__ = (UniqueConstraint("placement_id", name="uq_campaign_delivery_placement"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    placement_id: Mapped[str] = mapped_column(ForeignKey("campaign_placements.id", ondelete="CASCADE"))
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_duration_seconds: Mapped[int] = mapped_column(Integer)
    proof_uri: Mapped[str] = mapped_column(String(1200))
    measurement_source: Mapped[str] = mapped_column(String(180), default="")
    measurement_method: Mapped[str] = mapped_column(String(120), default="")
    impressions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unique_viewers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audience_report_uri: Mapped[str] = mapped_column(String(1200), default="")
    verified_by: Mapped[str] = mapped_column(String(180))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CommercialInvoice(Base):
    __tablename__ = "commercial_invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_commercial_invoice_number"),
        Index("ix_commercial_invoices_status_due", "status", "due_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(ForeignKey("campaign_deals.id", ondelete="RESTRICT"))
    invoice_number: Mapped[str] = mapped_column(String(80))
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    status: Mapped[str] = mapped_column(String(24), default="issued")
    description: Mapped[str] = mapped_column(Text, default="")
    issued_by: Mapped[str] = mapped_column(String(180))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CommercialPayment(Base):
    __tablename__ = "commercial_payments"
    __table_args__ = (UniqueConstraint("payment_reference", name="uq_commercial_payment_reference"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("commercial_invoices.id", ondelete="RESTRICT"))
    payment_reference: Mapped[str] = mapped_column(String(120))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payment_method: Mapped[str] = mapped_column(String(60))
    proof_uri: Mapped[str] = mapped_column(String(1200), default="")
    reconciled_by: Mapped[str] = mapped_column(String(180))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignDealReview(Base):
    __tablename__ = "campaign_deal_reviews"
    __table_args__ = (Index("ix_campaign_deal_reviews_deal", "deal_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(ForeignKey("campaign_deals.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    editorial_independence_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignPlacementReview(Base):
    __tablename__ = "campaign_placement_reviews"
    __table_args__ = (Index("ix_campaign_placement_reviews_placement", "placement_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    placement_id: Mapped[str] = mapped_column(ForeignKey("campaign_placements.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(180))
    decision: Mapped[str] = mapped_column(String(24))
    creative_rights_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    sponsor_label_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    brand_safety_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
