from datetime import datetime, time, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import (
    Article, Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment,
    ResearchDesk, ResearchFinding, Source,
)
from app.services.ollama import _evidence_for_assignment


def test_research_evidence_pack_prioritises_registered_primary_sources():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        secondary = Source(
            name="Secondary Publisher", url="https://publisher.example/",
            source_type="news_publisher", category="energy", authority_level="secondary",
        )
        primary = Source(
            name="NUPRC", url="https://nuprc.example/",
            source_type="regulator", category="energy", authority_level="primary",
        )
        programme = Programme(
            slug="energy-test", name="Energy Test", default_duration_minutes=30,
        )
        desk = ResearchDesk(
            slug="energy-oil-gas", name="Energy Desk", remit="Energy",
            keywords=["production"], scope=["Nigeria"],
        )
        db.add_all([secondary, primary, programme, desk])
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
        db.add(assignment)
        db.flush()
        db.add_all([
            Article(
                source_id=secondary.id, title="Production report",
                canonical_url="https://publisher.example/report",
                original_url="https://publisher.example/report",
                publisher=secondary.name,
                retrieved_at=datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc),
                text="Oil production increased according to secondary reporting.",
                content_hash="a" * 64, title_signature="b" * 64,
                syndication_group="secondary-group",
            ),
            Article(
                source_id=primary.id, title="Production data release",
                canonical_url="https://nuprc.example/report",
                original_url="https://nuprc.example/report",
                publisher=primary.name,
                retrieved_at=datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc),
                text="The regulator published official oil production data.",
                content_hash="c" * 64, title_signature="d" * 64,
                syndication_group="primary-group",
            ),
        ])
        db.flush()
        articles = db.query(Article).all()
        for article in articles:
            db.add(ResearchFinding(
                assignment_id=assignment.id, article_id=article.id,
                desk_slug=desk.slug, relevance_score=50,
                matched_terms=["production"], disposition="priority_review",
            ))
        db.commit()

        result = _evidence_for_assignment(db, assignment.id, limit=1)
        assert len(result) == 1
        assert result[0]["publisher"] == "NUPRC"
        assert result[0]["source_authority"] == "primary"
        assert result[0]["is_registered_primary_source"] is True
    finally:
        db.close()
        engine.dispose()
