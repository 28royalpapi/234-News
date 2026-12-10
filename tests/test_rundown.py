from app.services.rundown import ENERGY_30_MIN, allocate_segments


def test_energy_africa_30_minute_template_sums_exactly():
    segments = allocate_segments(30, "Energy Africa")
    assert segments == ENERGY_30_MIN
    assert sum(minutes for _, minutes in segments) == 30


def test_generic_rundown_sums_to_requested_duration():
    for target in (15, 30, 45, 60):
        assert sum(minutes for _, minutes in allocate_segments(target)) == target


def test_rundown_never_has_zero_or_negative_segments():
    assert all(minutes > 0 for _, minutes in allocate_segments(15))


def test_generated_rundown_reports_gap_until_evidence_linked_script_exists():
    from datetime import datetime, time, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base
    from app.models import Programme, ProgrammeOccurrence, ProgrammeSlot, RundownSegment
    from app.services.rundown import generate_draft_rundown

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="rundown-test", name="Rundown Test", default_duration_minutes=30
        )
        db.add(programme)
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026, 12, 14, 7, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.commit()

        rundown = generate_draft_rundown(db, occurrence)
        segments = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == rundown.id
        ).all()
        assert sum(segment.duration_minutes for segment in segments) == 30
        assert rundown.shortage_minutes == 30
        assert rundown.status == "draft_needs_editorial_content"
        assert all(not segment.narration for segment in segments)
        assert all(segment.editorial_status == "needs_research" for segment in segments)
    finally:
        db.close()
        engine.dispose()
