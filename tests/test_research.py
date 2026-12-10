from datetime import datetime, time, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import (
    Article, Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment,
    ResearchDesk, ResearchFinding, Source,
)
from app.services.research import refresh_occurrence_research


def test_occurrence_research_creates_traceable_desk_candidates():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="energy-test", name="Energy Test", default_duration_minutes=30
        )
        desk = ResearchDesk(
            slug="energy-oil-gas", name="Energy, Oil and Gas",
            remit="Energy reporting", keywords=["refinery", "oil production", "gas supply"],
            scope=["energy"],
        )
        db.add_all([programme, desk])
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30, active=True,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id, start_at=datetime(2026, 12, 14, 7, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()
        assignment = ResearchAssignment(
            occurrence_id=occurrence.id, desk_slug=desk.slug,
            due_at=datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc),
        )
        source = Source(
            name="Official Energy Agency", url="https://agency.example/",
            source_type="primary_institution", category="energy",
            authority_level="primary", description="official test source",
        )
        db.add(source)
        db.flush()
        article = Article(
            source_id=source.id,
            title="Nigeria refinery increases domestic production",
            canonical_url="https://agency.example/story",
            original_url="https://agency.example/story",
            publisher="Official Energy Agency",
            published_at=datetime(2026, 12, 9, 9, tzinfo=timezone.utc),
            retrieved_at=datetime.now(timezone.utc),
            text=("The refinery reports stronger oil production and improved gas supply. " * 10),
            feed_summary=False,
            extraction_method="http_trafilatura",
            content_hash="a" * 64,
            title_signature="b" * 64,
        )
        db.add_all([assignment, article])
        db.commit()

        result = refresh_occurrence_research(db, occurrence)
        finding = db.query(ResearchFinding).one()
        db.refresh(assignment)
        assert result["assignments_checked"] == 1
        assert result["candidates_added"] == 1
        assert assignment.status == "ready_for_review"
        assert finding.article_id == article.id
        assert finding.desk_slug == desk.slug
        assert finding.relevance_score >= 35
        assert "refinery" in finding.matched_terms
        assert finding.disposition == "candidate"
    finally:
        db.close()
        engine.dispose()
