from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.main import RundownEditorialReviewRequest, review_rundown
from app.models import Rundown, RundownEditorialReview
from app.services.rundown_review import assess_rundown_readiness


def build_rundown():
    rundown = SimpleNamespace(target_duration_minutes=30)
    segment = SimpleNamespace(
        id="segment-1",
        position=1,
        title="Verified news bulletin",
        duration_minutes=30,
        narration=" ".join(["verified"] * 12),
        target_narration_words=12,
        transition_instructions="Cut from presenter to approved visual and return.",
        evidence_refs=["article-1"],
        visual_cues=[{"asset_id":"visual-1"}],
    )
    return rundown, segment


def test_rundown_preflight_passes_only_with_full_text_verified_sources_and_cleared_visuals():
    rundown, segment = build_rundown()
    result = assess_rundown_readiness(
        rundown,
        [segment],
        verified_article_ids={"article-1"},
        full_text_article_ids={"article-1"},
        cleared_visual_ids={"visual-1"},
        interview_ready=True,
    )
    assert result["ready"] is True
    assert result["editorially_complete"] is True
    assert result["broadcast_ready"] is False
    assert result["segment_total_minutes"] == 30
    assert result["blockers"] == []


def test_rundown_preflight_blocks_missing_sources_visual_rights_and_script_content():
    rundown, segment = build_rundown()
    segment.narration = "too short"
    segment.transition_instructions = ""
    segment.evidence_refs = ["article-unverified"]
    segment.visual_cues = [{"asset_id":"visual-not-cleared"}]
    result = assess_rundown_readiness(
        rundown,
        [segment],
        verified_article_ids=set(),
        full_text_article_ids=set(),
        cleared_visual_ids=set(),
        interview_ready=True,
    )
    assert result["ready"] is False
    assert result["broadcast_ready"] is False
    joined = " ".join(result["blockers"])
    assert "narration" in joined
    assert "Transition" in joined
    assert "verified story" in joined
    assert "full text" in joined
    assert "rights-cleared" in joined


def test_rundown_preflight_blocks_interview_segments_without_confirmed_consented_guest():
    rundown, segment = build_rundown()
    segment.title = "The Big Conversation interview"
    result = assess_rundown_readiness(
        rundown,
        [segment],
        verified_article_ids={"article-1"},
        full_text_article_ids={"article-1"},
        cleared_visual_ids={"visual-1"},
        interview_ready=False,
    )
    assert result["ready"] is False
    assert any("confirmed, consented and technically ready guest" in item for item in result["blockers"])


def test_rundown_preflight_requires_exact_programme_timing_and_segments():
    rundown, segment = build_rundown()
    segment.duration_minutes = 25
    result = assess_rundown_readiness(
        rundown,
        [segment],
        verified_article_ids={"article-1"},
        full_text_article_ids={"article-1"},
        cleared_visual_ids={"visual-1"},
        interview_ready=True,
    )
    assert result["ready"] is False
    assert any("not the 30-minute programme target" in item for item in result["blockers"])

    empty = assess_rundown_readiness(
        rundown,
        [],
        verified_article_ids=set(),
        full_text_article_ids=set(),
        cleared_visual_ids=set(),
        interview_ready=False,
    )
    assert empty["ready"] is False
    assert any("no segments" in item for item in empty["blockers"])


def test_rundown_approval_is_audited_and_blocked_when_preflight_fails():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = session_factory()
    rundown = Rundown(
        id="rundown-test",
        occurrence_id="occurrence-test",
        target_duration_minutes=30,
        shortage_minutes=0,
        status="draft_needs_editorial_content",
    )
    db.add(rundown)
    db.commit()
    payload = RundownEditorialReviewRequest(
        decision="approve",
        reviewer_name="CI Rundown Editor",
        timing_checked=True,
        script_checked=True,
        source_evidence_checked=True,
        visual_rights_checked=True,
        guest_booking_checked=True,
        review_note="CI verifies that an empty rundown cannot be approved.",
    )
    try:
        with pytest.raises(HTTPException) as error:
            review_rundown("rundown-test", payload, db)
        assert error.value.status_code == 409
        saved = db.query(RundownEditorialReview).filter(
            RundownEditorialReview.rundown_id == "rundown-test"
        ).one()
        refreshed = db.query(Rundown).filter(Rundown.id == "rundown-test").one()
        assert saved.decision == "approval_blocked"
        assert any("no segments" in item for item in saved.blockers)
        assert refreshed.status == "draft_needs_editorial_content"
    finally:
        db.close()


def test_rundown_hold_decision_is_audited_without_faking_approval():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = session_factory()
    db.add(Rundown(
        id="rundown-hold-test",
        occurrence_id="occurrence-hold-test",
        target_duration_minutes=30,
        shortage_minutes=30,
        status="draft_needs_editorial_content",
    ))
    db.commit()
    payload = RundownEditorialReviewRequest(
        decision="hold",
        reviewer_name="CI Rundown Editor",
        review_note="Hold this rundown until research and scripts are complete.",
    )
    try:
        result = review_rundown("rundown-hold-test", payload, db)
        saved = db.query(RundownEditorialReview).filter(
            RundownEditorialReview.rundown_id == "rundown-hold-test"
        ).one()
        rundown = db.query(Rundown).filter(Rundown.id == "rundown-hold-test").one()
        assert result["decision"] == "hold"
        assert result["broadcast_ready"] is False
        assert saved.decision == "hold"
        assert rundown.status == "editorial_hold"
    finally:
        db.close()
