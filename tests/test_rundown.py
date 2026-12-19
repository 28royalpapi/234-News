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
        Article, Evidence, Programme, ProgrammeOccurrence, ProgrammeSlot,
        ResearchAssignment, ResearchDesk, ResearchFinding, RundownSegment, Source,
        Story, VisualAsset,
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
        story = Story(
            headline=article.title, summary="Unverified test source lead.",
            category=desk.slug, verification_status="unverified",
            editorial_status="needs_review", requires_editorial_review=True,
        )
        db.add(story)
        db.flush()
        db.add(Evidence(
            story_id=story.id, article_id=article.id,
            claim_text=article.title,
            evidence_excerpt=article.text,
            source_url=article.original_url,
            evidence_role="supporting",
            independent_source_key=article.syndication_group,
        ))
        visual = VisualAsset(
            story_id=story.id, media_type="image",
            source_url="https://upload.wikimedia.org/example.jpg",
            source_page_url="https://commons.wikimedia.org/wiki/File:Example.jpg",
            creator="Test Creator", description="Illustrative test visual",
            relevance="Context only", licence_status="cc_by_sa",
            license_url="https://creativecommons.org/licenses/by-sa/4.0/",
            attribution_requirements="Credit Test Creator",
            reuse_approved=False, illustrative_only=True,
        )
        db.add(visual)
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
        assert rows[0].visual_cues[0]["asset_id"] == visual.id
        assert rows[0].visual_cues[0]["reuse_approved"] is False
        assert rows[0].visual_cues[0]["production_action"] == "hold_pending_rights_and_editorial_review"
        assert rows[0].target_narration_words == 284
        assert rows[0].speaking_rate_wpm == 135
        assert rows[0].transition_instructions.startswith("Open on presenter")
    finally:
        db.close()
        engine.dispose()



def test_rundown_readiness_blocks_empty_scripts_unverified_evidence_and_uncleared_visuals():
    from types import SimpleNamespace
    from app.services.rundown_review import assess_rundown_readiness
    rundown = SimpleNamespace(target_duration_minutes=6, shortage_minutes=6)
    segment = SimpleNamespace(id="s1",position=1,title="Lead report",duration_minutes=6,
        narration="",target_narration_words=120,transition_instructions="Return to presenter.",
        evidence_refs=["a1"],visual_cues=[{"asset_id":"v1"}])
    result=assess_rundown_readiness(rundown,[segment],verified_article_ids=set(),
        full_text_article_ids=set(),cleared_visual_ids=set(),interview_ready=False)
    assert not result["ready"] and result["shortage_minutes"]==6
    assert any("narration" in x.lower() for x in result["blockers"])
    assert any("verified story" in x.lower() for x in result["blockers"])
    assert any("rights-cleared" in x.lower() for x in result["blockers"])


def test_rundown_readiness_passes_only_with_complete_script_verified_full_text_and_cleared_media():
    from types import SimpleNamespace
    from app.services.rundown_review import assess_rundown_readiness
    rundown=SimpleNamespace(target_duration_minutes=6,shortage_minutes=6)
    segment=SimpleNamespace(id="s1",position=1,title="Lead report",duration_minutes=6,
        narration=" ".join(["verified"]*120),target_narration_words=120,
        transition_instructions="Return to presenter.",evidence_refs=["a1"],visual_cues=[{"asset_id":"v1"}])
    result=assess_rundown_readiness(rundown,[segment],verified_article_ids={"a1"},
        full_text_article_ids={"a1"},cleared_visual_ids={"v1"},interview_ready=False)
    assert result["ready"] and result["shortage_minutes"]==0 and result["blockers"]==[]


def test_interview_rundown_segment_requires_confirmed_consented_technical_guest():
    from types import SimpleNamespace
    from app.services.rundown_review import assess_rundown_readiness
    rundown=SimpleNamespace(target_duration_minutes=6,shortage_minutes=0)
    segment=SimpleNamespace(id="s1",position=1,title="Interview or discussion",duration_minutes=6,
        narration=" ".join(["introduction"]*50),target_narration_words=50,
        transition_instructions="Introduce guest.",evidence_refs=["a1"],visual_cues=[{"asset_id":"v1"}])
    result=assess_rundown_readiness(rundown,[segment],verified_article_ids={"a1"},
        full_text_article_ids={"a1"},cleared_visual_ids={"v1"},interview_ready=False)
    assert not result["ready"]
    assert any("confirmed" in x.lower() and "guest" in x.lower() for x in result["blockers"])
