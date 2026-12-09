from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import NEWSROOM_TZ

THEME_BY_WEEKDAY = {
    0: "Energy Africa",
    1: "Nigeria Politics & Governance",
    2: "Business, Economy & Markets",
    3: "Technology & Innovation",
    4: "Africa & Global Affairs",
    5: "People & Communities",
    6: "The Week in Review",
}

RESEARCH_OFFSETS = [
    ("T_MINUS_24H", timedelta(hours=24)),
    ("T_MINUS_6H", timedelta(hours=6)),
    ("T_MINUS_2H", timedelta(hours=2)),
    ("T_MINUS_30M", timedelta(minutes=30)),
    ("ON_AIR", timedelta(0)),
    ("AFTER_BROADCAST", None),
]


def resolve_theme(day: int | date, breaking_news: str | None = None) -> str:
    if breaking_news and breaking_news.strip():
        return f"Breaking News — {breaking_news.strip()}"
    weekday = day.weekday() if isinstance(day, date) else int(day)
    if weekday not in THEME_BY_WEEKDAY:
        raise ValueError("weekday must be between 0 (Monday) and 6 (Sunday)")
    return THEME_BY_WEEKDAY[weekday]


def research_deadlines(broadcast_start: datetime, duration_minutes: int) -> list[dict]:
    if broadcast_start.tzinfo is None:
        raise ValueError("broadcast_start must be timezone-aware")
    if duration_minutes <= 0:
        raise ValueError("duration_minutes must be positive")
    start = broadcast_start.astimezone(NEWSROOM_TZ)
    rows = []
    for stage, offset in RESEARCH_OFFSETS:
        when = start + duration_minutes * 0 * timedelta(minutes=1) if offset is None else start - offset
        if stage == "AFTER_BROADCAST":
            when = start + timedelta(minutes=duration_minutes)
        rows.append({"stage": stage, "scheduled_at": when})
    return rows


def occurrence_start(day: date, slot_time: time, tz: ZoneInfo = NEWSROOM_TZ) -> datetime:
    return datetime.combine(day, slot_time.replace(tzinfo=None), tz)
