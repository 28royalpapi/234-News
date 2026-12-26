from app.commercial_models import (
    Advertiser,
    AdvertiserContact,
    AdvertisingAgency,
    SponsorshipPackage,
    CampaignDeal,
    CampaignPlacement,
    CampaignDelivery,
    CampaignDealReview,
    CampaignPlacementReview,
    CommercialInvoice,
    CommercialPayment,
)


def test_commercial_model_registry_contains_all_revenue_stages():
    expected = {
        "advertisers", "advertiser_contacts", "advertising_agencies",
        "sponsorship_packages", "campaign_deals", "campaign_placements",
        "campaign_deliveries", "campaign_deal_reviews", "campaign_placement_reviews",
        "commercial_invoices", "commercial_payments",
    }
    actual = {
        Advertiser.__tablename__, AdvertiserContact.__tablename__, AdvertisingAgency.__tablename__,
        SponsorshipPackage.__tablename__, CampaignDeal.__tablename__, CampaignPlacement.__tablename__,
        CampaignDelivery.__tablename__, CampaignDealReview.__tablename__, CampaignPlacementReview.__tablename__,
        CommercialInvoice.__tablename__, CommercialPayment.__tablename__,
    }
    assert actual == expected


def test_sponsorship_packages_are_quote_only_by_default():
    columns = SponsorshipPackage.__table__.columns
    assert columns["base_price"].nullable is True
    assert columns["quote_required"].default.arg is True
    assert columns["editorial_review_required"].default.arg is True


def test_campaign_deals_do_not_start_approved_or_active():
    assert CampaignDeal.__table__.c.status.default.arg == "draft"
    assert CampaignDeal.__table__.c.editorial_independence_acknowledged.default.arg is False
    assert CampaignDeal.__table__.c.agreed_amount.nullable is True


def test_campaign_placements_start_unapproved_and_need_rights_review():
    columns = CampaignPlacement.__table__.columns
    assert columns["creative_rights_status"].default.arg == "pending_review"
    assert columns["label_reviewed"].default.arg is False
    assert columns["status"].default.arg == "reserved"


def test_delivery_measurements_may_be_missing_until_actually_measured():
    columns = CampaignDelivery.__table__.columns
    assert columns["impressions"].nullable is True
    assert columns["unique_viewers"].nullable is True
    assert columns["completed_views"].nullable is True


def test_campaign_reviews_store_named_approvals_and_editorial_separation():
    assert CampaignDealReview.__table__.c.reviewer_name.nullable is False
    assert CampaignDealReview.__table__.c.editorial_independence_acknowledged.nullable is False
    assert CampaignPlacementReview.__table__.c.creative_rights_checked.nullable is False
    assert CampaignPlacementReview.__table__.c.sponsor_label_checked.nullable is False
    assert CampaignPlacementReview.__table__.c.brand_safety_checked.nullable is False


def test_invoice_and_payment_records_require_reconciliation():
    assert CommercialInvoice.__table__.c.issued_by.nullable is False
    assert CommercialPayment.__table__.c.reconciled_by.nullable is False
    assert any(
        isinstance(constraint, __import__("sqlalchemy").UniqueConstraint)
        and "payment_reference" in {column.name for column in constraint.columns}
        for constraint in CommercialPayment.__table__.constraints
    )
