from app.services.director import desk_slugs_for_programme


def test_sector_watch_uses_weekly_theme_desks():
    assert desk_slugs_for_programme("daily-sector-watch", 0, True) == [
        "energy-oil-gas", "electricity-infrastructure", "agriculture-environment"
    ]
    assert desk_slugs_for_programme("daily-sector-watch", 3, True) == [
        "technology-ai", "science-innovation"
    ]


def test_week_in_review_has_all_twelve_desks():
    result = desk_slugs_for_programme("daily-deep-dive", 6, True)
    assert len(result) == 12


def test_sports_culture_routes_to_relevant_desks():
    assert desk_slugs_for_programme("sports-culture", 2) == ["sports", "entertainment-culture"]



def test_breaking_news_override_reassigns_all_twelve_desks_at_high_priority():
    from datetime import datetime, time, timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base
    from app.models import Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment, ResearchDesk
    from app.services.director import assign_occurrence_desks

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="daily-sector-watch", name="Daily Sector Watch",
            default_duration_minutes=30, theme_aware=True,
        )
        db.add(programme)
        for slug in (
            "nigerian-politics","african-international","energy-oil-gas",
            "electricity-infrastructure","business-corporate","financial-markets",
            "technology-ai","science-innovation","education-health",
            "agriculture-environment","sports","entertainment-culture",
        ):
            db.add(ResearchDesk(
                slug=slug,name=slug,remit="specialist reporting",
                keywords=[],scope=[],active=True,
            ))
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id,weekday=0,start_time=time(8,0),
            duration_minutes=30,active=True,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026,12,14,7,0,tzinfo=timezone.utc),
            end_at=datetime(2026,12,14,7,30,tzinfo=timezone.utc),
            breaking_news_override=True,
            breaking_news_headline="Major national breaking development",
            breaking_news_reason="Urgent public-interest story overrides scheduled theme.",
            breaking_news_by="Test editor",
            breaking_news_at=datetime(2026,12,13,7,0,tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()

        created = assign_occurrence_desks(db,occurrence)
        db.flush()
        rows = db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrence.id
        ).all()
        assert created == 12
        assert len(rows) == 12
        assert all(row.priority == "high" for row in rows)
        assert all("BREAKING NEWS OVERRIDE" in row.instructions for row in rows)
        assert all("Major national breaking development" in row.instructions for row in rows)
        assert all(row.status == "assigned" for row in rows)
        assert all(
            (row.due_at.replace(tzinfo=timezone.utc) if row.due_at.tzinfo is None else row.due_at)
            <= datetime.now(timezone.utc)
            for row in rows
        )
    finally:
        db.close()
        engine.dispose()
