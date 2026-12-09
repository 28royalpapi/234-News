from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.services.editorial import research_deadlines, resolve_theme

LAGOS = ZoneInfo("Africa/Lagos")


@pytest.mark.parametrize("weekday,theme", [
    (0, "Energy Africa"),
    (1, "Nigeria Politics & Governance"),
    (2, "Business, Economy & Markets"),
    (3, "Technology & Innovation"),
    (4, "Africa & Global Affairs"),
    (5, "People & Communities"),
    (6, "The Week in Review"),
])
def test_weekly_themes(weekday, theme):
    assert resolve_theme(weekday) == theme


def test_breaking_news_overrides_theme():
    assert resolve_theme(0, "National emergency") == "Breaking News — National emergency"


def test_advance_research_deadlines_are_lagos_aware():
    start = datetime(2026, 12, 14, 8, 0, tzinfo=LAGOS)
    rows = research_deadlines(start, 30)
    assert [row["stage"] for row in rows] == [
        "T_MINUS_24H", "T_MINUS_6H", "T_MINUS_2H", "T_MINUS_30M", "ON_AIR", "AFTER_BROADCAST"
    ]
    assert rows[0]["scheduled_at"] == datetime(2026, 12, 13, 8, 0, tzinfo=LAGOS)
    assert rows[3]["scheduled_at"] == datetime(2026, 12, 14, 7, 30, tzinfo=LAGOS)
    assert rows[-1]["scheduled_at"] == datetime(2026, 12, 14, 8, 30, tzinfo=LAGOS)


def test_naive_broadcast_time_is_rejected():
    with pytest.raises(ValueError):
        research_deadlines(datetime(2026, 12, 14, 8, 0), 30)
