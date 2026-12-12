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
