from datetime import datetime, timezone

import pytest

from app.services.freshness import classify_freshness


NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def test_recent_value_is_as_of_not_live():
    result = classify_freshness(
        datetime(2026, 12, 9, 11, 50, tzinfo=timezone.utc),
        freshness_window_minutes=60,
        now=NOW,
    )
    assert result["classification"] == "recent_as_of_source_timestamp"
    assert result["is_live"] is False
    assert result["age_minutes"] == 10


def test_reported_delay_is_never_called_live():
    result = classify_freshness(
        datetime(2026, 12, 9, 11, 59, tzinfo=timezone.utc),
        freshness_window_minutes=60,
        reported_delay_minutes=15,
        now=NOW,
    )
    assert result["classification"] == "delayed"
    assert result["is_live"] is False


def test_old_value_is_stale():
    result = classify_freshness(
        datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc),
        freshness_window_minutes=60,
        now=NOW,
    )
    assert result["classification"] == "stale"


def test_missing_publication_timestamp_is_unknown():
    result = classify_freshness(None, 60, now=NOW)
    assert result["classification"] == "timestamp_unknown"
    assert result["age_minutes"] is None


def test_future_publication_timestamp_requires_review():
    result = classify_freshness(
        datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc),
        freshness_window_minutes=60,
        now=NOW,
    )
    assert result["classification"] == "future_timestamp_review"


def test_naive_now_is_rejected():
    with pytest.raises(ValueError):
        classify_freshness(datetime(2026, 12, 9, 11, 0), 60, now=datetime(2026, 12, 9, 12, 0))



def test_source_freshness_marks_due_and_outdated_independently_of_last_status():
    from app.services.freshness import classify_source_freshness

    recent = classify_source_freshness(
        datetime(2026,12,9,11,30,tzinfo=timezone.utc), 60, now=NOW
    )
    due = classify_source_freshness(
        datetime(2026,12,9,10,30,tzinfo=timezone.utc), 60, now=NOW
    )
    outdated = classify_source_freshness(
        datetime(2026,12,9,9,0,tzinfo=timezone.utc), 60, now=NOW
    )
    unchecked = classify_source_freshness(None, 60, now=NOW)
    assert recent["classification"] == "fresh"
    assert due["classification"] == "due"
    assert outdated["classification"] == "outdated"
    assert outdated["outdated"] is True
    assert unchecked["classification"] == "not_checked"
