from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pytest
from fastapi import HTTPException

from app.db import Base
from app.main import StoryLinkCandidateReview, review_story_link_candidate
from app.models import (
    Article, EditorialDecision, Evidence, Source, Story, StoryLinkCandidate,
)


def build_candidate_review_case(candidate_publisher="Independent Outlet"):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = session_factory()

    first_source = Source(
        name="First Publisher Registry Entry",
        url="https://first-publisher.example/",
        source_type="news_publisher",
        category="general",
        authority_level="secondary",
    )
    candidate_source = Source(
        name="Second Publisher Registry Entry",
        url="https://second-publisher.example/",
        source_type="news_publisher",
        category="general",
        authority_level="secondary",
    )
    db.add_all([first_source, candidate_source])
    db.flush()

    first_article = Article(
        source_id=first_source.id,
        title="First independent report",
        canonical_url="https://first-publisher.example/first-report",
        original_url="https://first-publisher.example/first-report",
        publisher="First Publisher",
        text="A full article containing independently reported details about the event. " * 15,
        content_hash="1" * 64,
        title_signature="2" * 64,
        syndication_group="first-group",
    )
    candidate_article = Article(
        source_id=candidate_source.id,
        title="Second independent report",
        canonical_url="https://second-publisher.example/second-report",
        original_url="https://second-publisher.example/second-report",
        publisher=candidate_publisher,
        text="A second full article containing separately gathered details about the event. " * 15,
        content_hash="3" * 64,
        title_signature="4" * 64,
        syndication_group="second-group",
    )
    db.add_all([first_article, candidate_article])
    db.flush()

    story = Story(
        headline="Test story for independent collaboration",
        summary="Two separate outlets report on the same event.",
        category="general",
        verification_status="developing",
        editorial_status="needs_review",
        requires_editorial_review=True,
    )
    db.add(story)
    db.flush()

    first_evidence = Evidence(
        story_id=story.id,
        article_id=first_article.id,
        claim_text="First publisher's report",
        evidence_excerpt=first_article.text[:500],
        source_url=first_article.original_url,
        evidence_role="supporting",
        independent_source_key="first-group",
    )
    candidate_evidence = Evidence(
        story_id=story.id,
        article_id=candidate_article.id,
        claim_text="Potential second report",
        evidence_excerpt=candidate_article.text[:500],
        source_url=candidate_article.original_url,
        evidence_role="candidate_link",
        independent_source_key="second-group",
    )
    candidate = StoryLinkCandidate(
        candidate_story_id=story.id,
        candidate_article_id=candidate_article.id,
        match_score=85,
        match_reason="Integration test candidate match.",
        status="pending_review",
    )
    db.add_all([first_evidence, candidate_evidence, candidate])
    db.commit()
    return db, story.id, candidate.id, candidate_evidence.id


def review_payload(**overrides):
    values = {
        "decision": "accept",
        "reviewed_by": "CI Editorial Editor",
        "review_note": "The original report was checked and independently sourced.",
        "evidence_role": "supporting",
        "publisher_independence_confirmed": True,
    }
    values.update(overrides)
    return StoryLinkCandidateReview(**values)


def test_candidate_review_links_a_genuinely_independent_full_text_report():
    db, story_id, candidate_id, evidence_id = build_candidate_review_case()
    try:
        result = review_story_link_candidate(
            candidate_id, review_payload(), db
        )

        assert result["reviewed"] is True
        assert result["evidence_linked"] is True
        assert result["independent_source_groups"] == 2
        assert result["verification_status"] == "corroborated"
        assert result["editorial_approval_still_required"] is True

        story = db.query(Story).filter(Story.id == story_id).one()
        candidate = db.query(StoryLinkCandidate).filter(
            StoryLinkCandidate.id == candidate_id
        ).one()
        evidence = db.query(Evidence).filter(Evidence.id == evidence_id).one()
        audit = db.query(EditorialDecision).filter(
            EditorialDecision.story_id == story_id
        ).one()

        assert story.verification_status == "corroborated"
        assert story.editorial_status == "needs_review"
        assert story.requires_editorial_review is True
        assert candidate.status == "accepted"
        assert evidence.evidence_role == "supporting"
        assert audit.decision == "story_link_accept"
        assert audit.editor_name == "CI Editorial Editor"
    finally:
        db.close()


def test_candidate_from_same_publisher_name_is_not_counted_as_independent():
    db, story_id, candidate_id, evidence_id = build_candidate_review_case(
        candidate_publisher="FIRST-PUBLISHER"
    )
    try:
        with pytest.raises(HTTPException) as error:
            review_story_link_candidate(
                candidate_id, review_payload(), db
            )

        assert error.value.status_code == 409
        assert "publisher host or syndication family" in error.value.detail
        candidate = db.query(StoryLinkCandidate).filter(
            StoryLinkCandidate.id == candidate_id
        ).one()
        evidence = db.query(Evidence).filter(Evidence.id == evidence_id).one()
        story = db.query(Story).filter(Story.id == story_id).one()
        assert candidate.status == "pending_review"
        assert evidence.evidence_role == "candidate_link"
        assert story.verification_status == "developing"
        assert db.query(EditorialDecision).filter(
            EditorialDecision.story_id == story_id
        ).count() == 0
    finally:
        db.close()


def test_candidate_supporting_acceptance_requires_editor_independence_confirmation():
    db, _, candidate_id, _ = build_candidate_review_case()
    try:
        with pytest.raises(HTTPException) as error:
            review_story_link_candidate(
                candidate_id,
                review_payload(publisher_independence_confirmed=False),
                db,
            )
        assert error.value.status_code == 409
        assert "not copied or syndicated" in error.value.detail
    finally:
        db.close()
