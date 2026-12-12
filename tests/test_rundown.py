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
        candidate_story = Story(
            headline="Potential match requiring editor review",
            summary="Candidate-only relationship must not populate broadcast cues.",
            category=desk.slug, verification_status="unverified",
            editorial_status="needs_review", requires_editorial_review=True,
        )
        db.add(candidate_story)
        db.flush()
        db.add(Evidence(
            story_id=candidate_story.id, article_id=article.id,
            claim_text="Potential match only",
            evidence_excerpt=article.text,
            source_url=article.original_url,
            evidence_role="candidate_link",
            independent_source_key="wire-candidate",
        ))
        candidate_visual = VisualAsset(
            story_id=candidate_story.id, media_type="image",
            source_url="https://upload.wikimedia.org/candidate.jpg",
            source_page_url="https://commons.wikimedia.org/wiki/File:Candidate.jpg",
            creator="Candidate Creator", description="Candidate-only visual",
            relevance="Potentially related", licence_status="unknown",
            attribution_requirements="Not reviewed",
            reuse_approved=False, illustrative_only=True,
        )
        db.add(candidate_visual)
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
        assert all(cue.get("asset_id") != candidate_visual.id for cue in rows[0].visual_cues)

        # Reuse clearance may allow a still image to appear as a clearly labelled
        # illustration without converting it into evidence of the current event.
        visual.reuse_approved = True
        db.commit()
        refreshed_visual = generate_draft_rundown(db, occurrence)
        refreshed_visual_rows = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == refreshed_visual.id
        ).order_by(RundownSegment.position).all()
        assert refreshed_visual_rows[0].visual_cues[0]["production_action"] == (
            "eligible_for_producer_review_as_labelled_illustration"
        )
        assert refreshed_visual_rows[0].visual_cues[0]["illustrative_only"] is True
        assert refreshed_visual_rows[0].visual_cues[0]["event_authenticity"] == (
            "illustrative_only_not_event_evidence"
        )

        # A later research checkpoint may refresh the rundown but must never
        # replace narration already entered by an editor.
        rows[0].narration = "Editor-approved wording remains intact after research refresh."
        rows[0].editorial_status = "script_needs_editorial_review"
        db.commit()
        refreshed = generate_draft_rundown(db, occurrence)
        refreshed_rows = db.query(RundownSegment).filter(
            RundownSegment.rundown_id == refreshed.id
        ).order_by(RundownSegment.position).all()
        assert refreshed_rows[0].narration == (
            "Editor-approved wording remains intact after research refresh."
        )
        assert refreshed_rows[0].editorial_status == "script_needs_editorial_review"
        assert sum(row.duration_minutes for row in refreshed_rows) == 30
        assert refreshed.shortage_minutes == 30
    finally:
        db.close()
        engine.dispose()
