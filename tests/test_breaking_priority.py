from datetime import datetime, timedelta, timezone

from app.services.breaking_priority import classify_breaking_priority


NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


def test_recent_kidnapping_lead_is_escalated_for_human_review():
    result = classify_breaking_priority(
        "Gunmen kidnap students in northern Nigeria",
        "Police say an investigation is under way.",
        NOW - timedelta(minutes=12),
        now=NOW,
    )
    assert result["priority"] == "urgent_review"
    assert result["desk"] == "national_security"
    assert result["requires_editorial_confirmation"] is True


def test_recent_routine_technology_story_is_not_breaking():
    result = classify_breaking_priority(
        "Nigerian startup launches new fintech app",
        published_at=NOW - timedelta(minutes=4),
        now=NOW,
    )
    assert result["priority"] == "standard"


def test_old_incident_is_not_mislabelled_breaking():
    result = classify_breaking_priority(
        "Building collapse reported in Lagos",
        published_at=NOW - timedelta(hours=9),
        now=NOW,
    )
    assert result["priority"] == "standard"


def test_unknown_timestamp_is_not_mislabelled_breaking():
    result = classify_breaking_priority(
        "Bomb blast reported in Nigeria",
        published_at=None,
        now=NOW,
    )
    assert result["priority"] == "standard"
    assert "unknown" in result["reason"].lower()


def test_future_timestamp_is_not_mislabelled_breaking():
    result = classify_breaking_priority(
        "Plane crash reported",
        published_at=NOW + timedelta(hours=1),
        now=NOW,
    )
    assert result["priority"] == "standard"


def test_naive_clock_is_rejected():
    try:
        classify_breaking_priority("Headline", published_at=NOW, now=datetime(2026, 12, 26))
    except ValueError:
        return
    raise AssertionError("A timezone-naive clock must be rejected")
