from types import SimpleNamespace

import pytest

from app.services.visual_rights import validate_event_authenticity, validate_visual_clearance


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



def test_event_specific_use_requires_separate_date_location_and_subject_confirmation():
    candidate = asset(
        reuse_approved=True,
        creator="Creator",
        location="Lagos, Nigeria",
        published_at=__import__("datetime").datetime(2026, 12, 10),
    )
    incomplete = SimpleNamespace(
        event_date_confirmed=False,
        event_location_confirmed=True,
        depicts_reported_event=True,
    )
    with pytest.raises(ValueError, match="event_date_confirmed"):
        validate_event_authenticity(candidate, incomplete)


def test_rights_approved_illustrative_image_is_not_event_authentic_without_separate_checks():
    candidate = asset(
        reuse_approved=True,
        illustrative_only=True,
        creator="Creator",
        location="Lagos, Nigeria",
        published_at=__import__("datetime").datetime(2026, 12, 10),
    )
    incomplete = SimpleNamespace(
        event_date_confirmed=False,
        event_location_confirmed=False,
        depicts_reported_event=False,
    )
    with pytest.raises(ValueError):
        validate_event_authenticity(candidate, incomplete)
    assert candidate.illustrative_only is True


def test_event_specific_use_requires_reuse_rights_separately():
    candidate = asset(
        reuse_approved=False,
        creator="Creator",
        location="Lagos, Nigeria",
        published_at=__import__("datetime").datetime(2026, 12, 10),
    )
    complete = SimpleNamespace(
        event_date_confirmed=True,
        event_location_confirmed=True,
        depicts_reported_event=True,
    )
    with pytest.raises(ValueError, match="reuse rights"):
        validate_event_authenticity(candidate, complete)


def test_valid_event_authenticity_requires_both_rights_and_verified_provenance():
    candidate = asset(
        reuse_approved=True,
        creator="Creator",
        location="Lagos, Nigeria",
        published_at=__import__("datetime").datetime(2026, 12, 10),
    )
    complete = SimpleNamespace(
        event_date_confirmed=True,
        event_location_confirmed=True,
        depicts_reported_event=True,
    )
    validate_event_authenticity(candidate, complete)
