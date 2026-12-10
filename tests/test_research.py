from datetime import datetime, time, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import (
    Article, Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment,
    ResearchDesk, ResearchFinding, Source,
)
from app.services.research import process_occurrence_assignments, score_article_for_desk


def test_keyword_triage_uses_word_boundaries_and_title_weighting():
    score, terms = score_article_for_desk(
        "Refinery operations resume",
        "The company published an operational statement.",
        ["refinery", "gas"],
    )
    assert score == 25
    assert terms == ["refinery"]


def test_assignment_processing_creates_idempotent_source_linked_findings():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="Test Publisher", url="https://publisher.example/",
            source_type="news_publisher", category="energy",
            authority_level="secondary",
        )
        programme = Programme(
            slug="energy-test", name="Energy Test", default_duration_minutes=30,
        )
        desk = ResearchDesk(
            slug="energy-oil-gas", name="Energy Desk", remit="Energy reporting",
            keywords=["refinery", "petroleum"], scope=["energy"], active=True,
        )
        db.add_all([source, programme, desk])
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30, active=True,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()
        assignment = ResearchAssignment(
            occurrence_id=occurrence.id, desk_slug=desk.slug,
            due_at=datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc),
        )
        article = Article(
            source_id=source.id,
            title="Refinery restarts operations",
            canonical_url="https://publisher.example/refinery",
            original_url="https://publisher.example/refinery",
            publisher="Test Publisher",
            retrieved_at=datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc),
            text="The refinery announced new petroleum processing capacity.",
            content_hash="a" * 64,
            title_signature="b" * 64,
        )
        db.add_all([assignment, article])
        db.commit()

        result = process_occurrence_assignments(db, occurrence.id)
        assert result["assignments_processed"] == 1
        assert result["findings"] == 1
        assert db.query(ResearchFinding).count() == 1
        assert assignment.status == "ready_for_review"

        process_occurrence_assignments(db, occurrence.id)
        assert db.query(ResearchFinding).count() == 1
    finally:
        db.close()
        engine.dispose()
