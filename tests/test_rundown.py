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



def test_generated_rundown_links_deduplicated_source_candidates_without_claiming_ready():
    from datetime import datetime, time, timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base
    from app.models import (
        Article, Programme, ProgrammeOccurrence, ProgrammeSlot,
        ResearchAssignment, ResearchDesk, ResearchFinding, RundownSegment, Source,
    )
    from app.services.rundown import generate_draft_rundown

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="Test Publisher", url="https://publisher.example/",
            source_type="news_publisher", category="general",
            authority_level="secondary",
        )
        programme = Programme(
            slug="test-programme", name="Test Programme",
            default_duration_minutes=30, theme_aware=False,
        )
        desk = ResearchDesk(
            slug="test-desk", name="Test Desk", remit="Test remit",
            keywords=["policy"], scope=["Nigeria"], active=True,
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
        db.add(assignment)
        db.flush()
        article = Article(
            source_id=source.id, title="Government announces new policy",
            canonical_url="https://publisher.example/policy",
            original_url="https://publisher.example/policy",
            publisher="Test Publisher",
            retrieved_at=datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc),
            text="The ministry announced a new policy framework.",
            content_hash="a" * 64, title_signature="b" * 64,
            syndication_group="group-policy",
        )
        db.add(article)
        db.flush()
        finding = ResearchFinding(
            assignment_id=assignment.id, article_id=article.id,
            desk_slug=desk.slug, relevance_score=50,
            matched_terms=["policy"], disposition="priority_review",
        )
        db.add(finding)
        db.commit()

        rundown = generate_draft_rundown(db, occurrence)
        rows = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == rundown.id
        ).order_by(RundownSegment.position).all()
        assert sum(row.duration_minutes for row in rows) == 30
        assert rundown.shortage_minutes == 30
        assert rundown.status == "draft_needs_editorial_content"
        assert rows[0].evidence_refs == [article.id]
        assert rows[0].facts[0]["editorial_status"] == "unverified_candidate"
        assert rows[0].editorial_status == "needs_verification"
        assert rows[0].narration == ""
        assert rows[0].target_narration_words == 189
        assert rows[0].speaking_rate_wpm == 135
        assert rows[0].transition_instructions.startswith("Open on presenter")
    finally:
        db.close()
        engine.dispose()
