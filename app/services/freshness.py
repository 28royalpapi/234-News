from __future__ import annotations

from datetime import datetime, timezone


def classify_freshness(
    published_at: datetime | None,
    freshness_window_minutes: int,
    reported_delay_minutes: int = 0,
    now: datetime | None = None,
) -> dict:
    """Classify an observation without calling periodic or delayed data 'live'."""
    if freshness_window_minutes <= 0:
        raise ValueError("freshness_window_minutes must be positive")
    if reported_delay_minutes < 0:
        raise ValueError("reported_delay_minutes cannot be negative")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if published_at is None:
        return {"classification": "timestamp_unknown", "is_live": False, "age_minutes": None}
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age = (current - published_at.astimezone(timezone.utc)).total_seconds() / 60
    if age < -5:
        return {"classification": "future_timestamp_review", "is_live": False, "age_minutes": round(age, 1)}
    if reported_delay_minutes > 0:
        label = "delayed"
    elif age > freshness_window_minutes:
        label = "stale"
    else:
        label = "recent_as_of_source_timestamp"
    return {
        "classification": label,
        "is_live": False,
        "age_minutes": max(0, round(age, 1)),
    }



def classify_source_freshness(
    last_success_at: datetime | None,
    crawl_interval_minutes: int,
    now: datetime | None = None,
) -> dict:
    """Classify when a publisher next needs checking; never imply its content is live."""
    if crawl_interval_minutes < 5:
        raise ValueError("crawl_interval_minutes must be at least five")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if last_success_at is None:
        return {
            "classification": "not_checked",
            "age_minutes": None,
            "due": True,
            "outdated": False,
        }
    if last_success_at.tzinfo is None:
        last_success_at = last_success_at.replace(tzinfo=timezone.utc)
    age = max(
        0,
        (current - last_success_at.astimezone(timezone.utc)).total_seconds() / 60,
    )
    if age <= crawl_interval_minutes:
        label = "fresh"
    elif age <= crawl_interval_minutes * 2:
        label = "due"
    else:
        label = "outdated"
    return {
        "classification": label,
        "age_minutes": round(age, 1),
        "due": age > crawl_interval_minutes,
        "outdated": age > crawl_interval_minutes * 2,
    }
