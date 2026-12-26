from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit


def latest_observation_review_summary(review_rows) -> dict[str, dict]:
    """Summarise the newest audit decision and review count by observation ID."""
    summary: dict[str, dict] = {}
    for review in review_rows:
        item = summary.setdefault(
            review.observation_id,
            {"latest_review": review, "review_count": 0},
        )
        item["review_count"] += 1
    return summary


def normalized_observation_value(value: str | None) -> str | None:
    """Normalize a single numeric value without guessing units or reference periods."""
    raw = (value or "").strip()
    if not raw:
        return None
    raw = raw.replace(",", "").replace("\u00a0", " ").strip()
    raw = re.sub(r"^(?:NGN|USD|N|\$|₦)\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*(?:%|percent|per cent)$", "", raw, flags=re.IGNORECASE).strip()
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", raw):
        return None
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    if number == 0:
        return "0"
    normalized = number.normalize()
    return format(normalized, "f")


def normalized_host(url: str | None) -> str | None:
    """Return a normalized hostname, rejecting malformed/non-web URLs."""
    try:
        parsed = urlsplit((url or "").strip())
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return None
        return parsed.hostname.lower().removeprefix("www.")
    except ValueError:
        return None


def observation_url_matches_source(observation, source) -> bool:
    """Require an observation URL to use its registered source hostname."""
    observation_host = normalized_host(getattr(observation, "source_url", None))
    registered_host = normalized_host(getattr(source, "url", None))
    return bool(observation_host and registered_host and observation_host == registered_host)
