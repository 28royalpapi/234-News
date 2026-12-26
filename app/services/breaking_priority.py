from __future__ import annotations

import re
from datetime import datetime, timezone

# Deliberately narrow, high-signal phrases. This is a triage aid, not a fact checker.
_ALERT_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("national_security", (
        r"terrorist attack", r"suicide bombing", r"bomb blast", r"explosion",
        r"mass shooting", r"gunmen attack", r"bandits? attack", r"kidnap(?:ped|ping)",
        r"abduct(?:ed|ion)", r"boko haram", r"iswap", r"insurgents? attack",
        r"communal clash", r"school attack", r"worshippers? attack",
    )),
    ("major_disaster", (
        r"building collapse", r"major fire", r"market fire", r"train derailment",
        r"plane crash", r"fatal road crash", r"dam collapse", r"major flooding",
        r"flood emergency", r"oil spill",
    )),
    ("national_emergency", (
        r"state of emergency", r"military coup", r"coup attempt",
        r"national grid collapse", r"nationwide blackout",
        r"president (?:resigns|resigned|declares emergency)",
    )),
)
_INCIDENT_CONTEXT = re.compile(
    r"attack|blast|explosion|crash|collapse|fire|flood|kidnap|abduct|"
    r"emergency|coup|derail|spill|blackout|killed|injured|rescued",
    re.IGNORECASE,
)


def classify_breaking_priority(
    headline: str,
    summary: str = "",
    published_at: datetime | None = None,
    now: datetime | None = None,
) -> dict:
    """Flag urgent-looking, recent leads for human triage; never verify or publish them."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if published_at is None:
        return {
            "priority": "standard",
            "desk": None,
            "matched_terms": [],
            "requires_editorial_confirmation": False,
            "reason": "Publication time is unknown; do not label this lead breaking.",
        }
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age_minutes = (current - published_at.astimezone(timezone.utc)).total_seconds() / 60
    if age_minutes < -5:
        return {
            "priority": "standard",
            "desk": None,
            "matched_terms": [],
            "requires_editorial_confirmation": False,
            "reason": "Future-dated source timestamp requires review.",
        }
    if age_minutes > 360:
        return {
            "priority": "standard",
            "desk": None,
            "matched_terms": [],
            "requires_editorial_confirmation": False,
            "reason": "Outside the six-hour breaking triage window.",
        }

    text = f"{headline or ''} {summary or ''}"
    for desk, patterns in _ALERT_PATTERNS:
        hits = [pattern for pattern in patterns if re.search(pattern, text, re.IGNORECASE)]
        if hits and _INCIDENT_CONTEXT.search(text):
            return {
                "priority": "urgent_review",
                "desk": desk,
                "matched_terms": hits,
                "requires_editorial_confirmation": True,
                "reason": "Recent high-impact incident language detected; verify independently and assess schedule interruption.",
                "age_minutes": max(0, round(age_minutes, 1)),
            }
    return {
        "priority": "standard",
        "desk": None,
        "matched_terms": [],
        "requires_editorial_confirmation": False,
        "reason": "No high-signal breaking pattern detected.",
        "age_minutes": max(0, round(age_minutes, 1)),
    }
