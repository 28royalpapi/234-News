from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pytest
from fastapi import HTTPException

from app.db import Base
from app.main import StoryLinkCandidateReview, review_story_link_candidate
from app.models import (
    Article, EditorialDecision, Evidence, Source, Story, StoryLinkCandidate,
)


def build_candidate_case(candidate_host="second-publisher.example"):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = session_factory()

    first_source = Source(
        name="First Publisher",
        url="https://first-publisher.example/",
        source_type="news_publisher",
        category="general",
        authority_level="secondary",
    )
    candidate_source = Source(
        name="Candidate Publisher",
        url="https://candidate-publisher-registry.example/",
        source_type="news_publisher",
        category="general",
        authority_level="secondary",
    )
    db.add_all([first_source, candidate_source])
    db.flush()

    first_text = "First publisher independently reported this developing event with its own reporting details. " * 16
    candidate_text = "Candidate publisher independently reported this developing event using its own interviews. " * 16
    first_article = Article(
        source_id=first_source.id,
        title="First independent report",
        canonical_url="https://first-publisher.example/first-report",
        original_url="https://first-publisher.example/first-report",
        publisher="First Publisher",
        retrieved_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        text=first_text,
        content_hash="1" * 64,
        title_signature="2" * 64,
        syndication_group="first-reporting-group",
    )
    candidate_article = Article(
        source_id=candidate_source.id,
        title="Second independent report",
        canonical_url=f"https://{candidate_host}/second-report",
        original_url=f"https://{candidate_host}/second-report",
        publisher="Candidate Publisher",
        retrieved_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        text=candidate_text,
        content_hash="3" * 64,
        title_signature="4" * 64,
        syndication_group="second-reporting-group",
    )
    db.add_all([first_article, candidate_article])
    db.flush()

    story = Story(
        headline="Test story for independent reporting",
        summary="Two outlets may have independently reported the same event.",
        category="general",
        verification_status="developing",
        editorial_status="needs_review",
        requires_editorial_review=True,
    )
    db.add(story)
    db.flush()

    db.add_all([
        Evidence(
            story_id=story.id,
            article_id=first_article.id,
            claim_text="First publisher's report",
            evidence_excerpt=first_text[:500],
            source_url=first_article.original_url,
            evidence_role="supporting",
            independent_source_key="syndication:first-reporting-group",
        ),
        Evidence(
            story_id=story.id,
            article_id=candidate_article.id,
            claim_text="Potential second report",
            evidence_excerpt=candidate_text[:500],
            source_url=candidate_article.original_url,
            evidence_role="candidate_link",
            independent_source_key="syndication:second-reporting-group",
        ),
    ])
    candidate = StoryLinkCandidate(
        candidate_story_id=story.id,
        candidate_article_id=candidate_article.id,
        match_score=95,
        match_reason="Potential related full-text report.",
        status="pending_review",
    )
    db.add(candidate)
    db.commit()
    return db, story.id, candidate.id, candidate_article.id


def payload(**overrides):
    values = {
        "decision": "accept",
        "reviewed_by": "CI Editorial Editor",
        "review_note": "The original report and publisher independence were checked.",
        "evidence_role": "supporting",
        "publisher_independence_confirmed": True,
    }
    values.update(overrides)
    return StoryLinkCandidateReview(**values)


def test_story_link_accepts_independent_full_text_report_but_keeps_editorial_review():
    db, story_id, candidate_id, article_id = build_candidate_case()
    try:
        result = review_story_link_candidate(candidate_id, payload(), db)
        story = db.query(Story).filter(Story.id == story_id).one()
        candidate = db.query(StoryLinkCandidate).filter(StoryLinkCandidate.id == candidate_id).one()
        evidence = db.query(Evidence).filter(
            Evidence.story_id == story_id, Evidence.article_id == article_id
        ).one()

        assert result["reviewed"] is True
        assert result["evidence_linked"] is True
        assert result["independent_source_groups"] == 2
        assert result["verification_status"] == "corroborated"
        assert result["editorial_approval_still_required"] is True
        assert story.verification_status == "corroborated"
        assert story.editorial_status == "needs_review"
        assert story.requires_editorial_review is True
        assert candidate.status == "accepted"
        assert candidate.reviewed_by == "CI Editorial Editor"
        assert evidence.evidence_role == "supporting"
        assert db.query(EditorialDecision).filter(
            EditorialDecision.story_id == story_id,
            EditorialDecision.decision == "story_link_accept",
        ).count() == 1
    finally:
        db.close()


def test_story_link_rejects_same_publisher_host_as_existing_evidence():
    db, story_id, candidate_id, _article_id = build_candidate_case(
        candidate_host="first-publisher.example"
    )
    try:
        with pytest.raises(HTTPException) as error:
            review_story_link_candidate(candidate_id, payload(), db)
        assert error.value.status_code == 409
        assert "shares a publisher or syndication group" in error.value.detail
        candidate = db.query(StoryLinkCandidate).filter(StoryLinkCandidate.id == candidate_id).one()
        story = db.query(Story).filter(Story.id == story_id).one()
        assert candidate.status == "pending_review"
        assert story.verification_status == "developing"
        assert db.query(EditorialDecision).filter(
            EditorialDecision.story_id == story_id
        ).count() == 0
    finally:
        db.close()


def test_story_link_rejects_supporting_acceptance_without_independence_acknowledgement():
    db, _story_id, candidate_id, _article_id = build_candidate_case()
    try:
        with pytest.raises(HTTPException) as error:
            review_story_link_candidate(
                candidate_id,
                payload(publisher_independence_confirmed=False),
                db,
            )
        assert error.value.status_code == 422
        assert "explicitly confirm" in error.value.detail
    finally:
        db.close()


def test_rejecting_story_link_never_changes_story_verification():
    db, story_id, candidate_id, article_id = build_candidate_case()
    try:
        result = review_story_link_candidate(
            candidate_id,
            payload(decision="reject", publisher_independence_confirmed=False),
            db,
        )
        candidate = db.query(StoryLinkCandidate).filter(StoryLinkCandidate.id == candidate_id).one()
        evidence = db.query(Evidence).filter(
            Evidence.story_id == story_id, Evidence.article_id == article_id
        ).one()
        story = db.query(Story).filter(Story.id == story_id).one()
        assert result["decision"] == "rejected"
        assert candidate.status == "rejected"
        assert evidence.evidence_role == "rejected_candidate"
        assert story.verification_status == "developing"
        assert story.editorial_status == "needs_review"
    finally:
        db.close()
