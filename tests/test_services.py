from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from app.services import build_rundown, themes_for_week, schedule_research
from app.database import Base, engine, SessionLocal
from app.models import Programme, ResearchTask

def test_weekly_themes_are_seven_distinct_days():
    themes = themes_for_week()
    assert len(themes) == 7
    assert [x["day"] for x in themes] == ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
    assert themes[0]["theme"] == "Energy Africa"
    assert themes[6]["theme"] == "The Week in Review"

def test_rundown_must_match_target_duration():
    segments = [{"title":"Opening","duration_minutes":2},{"title":"Main report","duration_minutes":6}]
    assert build_rundown("Test", 8, segments)["total_minutes"] == 8
    with pytest.raises(ValueError): build_rundown("Test", 10, segments)

def test_research_schedule_uses_wat_offsets_and_all_four_checkpoints():
    Base.metadata.create_all(engine)
    db=SessionLocal()
    try:
        at=datetime(2026,12,14,8,0,tzinfo=ZoneInfo("Africa/Lagos"))
        tasks=schedule_research(db,"Energy Africa",at)
        assert len(tasks)==4
        due={t.stage:t.due_at for t in tasks}
        assert due["t_minus_24h"].hour==8 and due["t_minus_24h"].day==13
        assert due["t_minus_6h"].hour==2
        assert due["t_minus_2h"].hour==6
        assert due["t_minus_30m"].hour==7 and due["t_minus_30m"].minute==30
        db.query(ResearchTask).delete(); db.commit()
    finally: db.close()

def test_unknown_media_rights_never_clear_for_broadcast():
    from app.models import MediaAsset
    item=MediaAsset(url="https://example.org/image.jpg", rights_status="unknown")
    assert item.cleared_for_broadcast is False
    item.rights_status="cleared"
    assert item.cleared_for_broadcast is True
