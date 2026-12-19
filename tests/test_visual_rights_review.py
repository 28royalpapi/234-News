from types import SimpleNamespace

import pytest

from app.services.visual_rights import validate_visual_clearance


def review(**overrides):
    payload = {
        "source_page_checked": True,
        "licence_checked": True,
        "attribution_checked": True,
        "event_relevance_checked": True,
        "event_date_checked_or_unavailable": True,
    }
    payload.update(overrides)
    return payload


def asset(**overrides):
    value = {
        "licence_status": "cc_by",
        "source_page_url": "https://commons.wikimedia.org/wiki/File:Example",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution_requirements": "Credit creator; link CC BY 4.0",
        "illustrative_only": True,
    }
    value.update(overrides)
    return SimpleNamespace(**value)


def test_rights_clearance_requires_all_independent_checks():
    for field in (
        "source_page_checked",
        "licence_checked",
        "attribution_checked",
        "event_relevance_checked",
        "event_date_checked_or_unavailable",
    ):
        with pytest.raises(ValueError, match="checks"):
            validate_visual_clearance(asset(), review(**{field: False}))


def test_unknown_or_restricted_licence_cannot_be_cleared():
    with pytest.raises(ValueError, match="licence"):
        validate_visual_clearance(asset(licence_status="unknown"), review())


def test_missing_source_page_or_attribution_cannot_be_cleared():
    with pytest.raises(ValueError):
        validate_visual_clearance(asset(source_page_url=None), review())
    with pytest.raises(ValueError):
        validate_visual_clearance(asset(attribution_requirements=""), review())


def test_rights_clearance_does_not_turn_illustrative_media_into_event_evidence():
    original = asset(illustrative_only=True)
    validate_visual_clearance(original, review())
    assert original.illustrative_only is True


def test_permission_granted_does_not_require_a_public_licence_url():
    candidate = asset(licence_status="permission_granted", license_url=None)
    validate_visual_clearance(candidate, review())


def test_visual_rights_audit_model_persists_checklist_in_sqlite():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base
    from app.models import VisualAsset, VisualAssetRightsReview

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        asset = VisualAsset(
            media_type="image",
            source_url="https://upload.wikimedia.org/example.jpg",
            source_page_url="https://commons.wikimedia.org/wiki/File:Example",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            creator="Example Creator",
            location="Lagos, Nigeria",
            description="Test illustration",
            relevance="Test only",
            licence_status="cc_by",
            attribution_requirements="Credit the creator.",
            reuse_approved=True,
            illustrative_only=True,
        )
        db.add(asset)
        db.flush()
        review = VisualAssetRightsReview(
            visual_asset_id=asset.id,
            reviewer="CI Rights Editor",
            decision="cleared",
            licence_status="cc_by",
            source_page_url=asset.source_page_url,
            license_url=asset.license_url,
            attribution_requirements=asset.attribution_requirements,
            illustrative_only=True,
            review_note="All independent review checks were completed.",
            source_page_checked=True,
            licence_checked=True,
            attribution_checked=True,
            event_relevance_checked=True,
            event_date_checked_or_unavailable=True,
        )
        db.add(review)
        db.commit()
        saved = db.query(VisualAssetRightsReview).one()
        assert saved.reviewer == "CI Rights Editor"
        assert saved.decision == "cleared"
        assert saved.source_page_checked is True
        assert saved.event_date_checked_or_unavailable is True
        assert db.query(VisualAsset).one().illustrative_only is True
    finally:
        db.close()
        engine.dispose()



def test_public_domain_file_without_standalone_licence_url_requires_official_commons_file_page():
    candidate = asset(
        licence_status="public_domain",
        license_url=None,
        source_page_url="https://commons.wikimedia.org/wiki/File:Public_domain_example",
    )
    validate_visual_clearance(candidate, review())


def test_public_domain_without_licence_url_cannot_use_an_unverified_generic_source_page():
    candidate = asset(
        licence_status="public_domain",
        license_url=None,
        source_page_url="https://unrelated.example/public-domain-claim",
    )
    with pytest.raises(ValueError, match="Wikimedia Commons file page"):
        validate_visual_clearance(candidate, review())
