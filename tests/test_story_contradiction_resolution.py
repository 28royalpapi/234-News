from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.main import EvidenceContradictionResolution, resolve_contradictory_evidence
from app.models import Article, EditorialDecision, Evidence, Source, Story


def build_story_with_contradictory_evidence():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = session_factory()

    primary_source = Source(
        name="Registered Regulator",
        url="https://regulator.example/",
        source_type="regulator",
        category="general",
        authority_level="regulator",
    )
    secondary_source = Source(
        name="Independent Publisher",
        url="https://publisher.example/",
        source_type="news_publisher",
        category="general",
        authority_level="secondary",
    )
    db.add_all([primary_source, secondary_source])
    db.flush()

    primary_article = Article(
        source_id=primary_source.id,
        title="Official report",
        canonical_url="https://regulator.example/report",
        original_url="https://regulator.example/report",
        publisher="Registered Regulator",
        text="Official source article with enough full text to qualify as primary evidence. " * 12,
        content_hash="a" * 64,
        title_signature="b" * 64,
    )
    conflicting_article = Article(
        source_id=secondary_source.id,
        title="Conflicting report",
        canonical_url="https://publisher.example/report",
        original_url="https://publisher.example/report",
        publisher="Independent Publisher",
        text="Secondary source article containing a conflicting account of the reported facts. " * 12,
        content_hash="c" * 64,
        title_signature="d" * 64,
    )
    db.add_all([primary_article, conflicting_article])
    db.flush()

    story = Story(
        headline="Test story",
        summary="An integration test dossier.",
        category="general",
        verification_status="disputed",
        editorial_status="needs_review",
        requires_editorial_review=True,
    )
    db.add(story)
    db.flush()

    primary_evidence = Evidence(
        story_id=story.id,
        article_id=primary_article.id,
        claim_text="Official primary report",
        evidence_excerpt=primary_article.text[:300],
        source_url=primary_article.original_url,
        evidence_role="primary",
        independent_source_key="primary-report",
    )
    contradictory_evidence = Evidence(
        story_id=story.id,
        article_id=conflicting_article.id,
        claim_text="Conflicting publisher report",
        evidence_excerpt=conflicting_article.text[:300],
        source_url=conflicting_article.original_url,
        evidence_role="contradictory",
        independent_source_key="conflicting-report",
    )
    db.add_all([primary_evidence, contradictory_evidence])
    db.commit()
    return db, story.id, contradictory_evidence.id


def test_resolving_conflicting_evidence_recomputes_status_and_audits_editor_decision():
    db, story_id, evidence_id = build_story_with_contradictory_evidence()
    try:
        result = resolve_contradictory_evidence(
            evidence_id,
            EvidenceContradictionResolution(
                resolution="retain_as_context",
                editor_name="CI Editorial Editor",
                reason="The official primary document was rechecked and the conflicting item is context only.",
            ),
            db,
        )

        assert result["resolved"] is True
        assert result["evidence_role"] == "context"
        assert result["verification_status"] == "confirmed_by_primary_evidence"
        assert result["other_contradictions_remain"] is False
        assert result["editorial_approval_required"] is True

        story = db.query(Story).filter(Story.id == story_id).one()
        assert story.verification_status == "confirmed_by_primary_evidence"
        assert story.editorial_status == "needs_review"
        assert story.requires_editorial_review is True

        audit = db.query(EditorialDecision).filter(
            EditorialDecision.story_id == story_id
        ).one()
        assert audit.decision == "contradiction_resolved"
        assert audit.editor_name == "CI Editorial Editor"
        assert "reclassified as context" in audit.reason
    finally:
        db.close()


def test_resolving_one_conflict_does_not_clear_another_unresolved_conflict():
    db, story_id, evidence_id = build_story_with_contradictory_evidence()
    try:
        story = db.query(Story).filter(Story.id == story_id).one()
        conflicting = db.query(Evidence).filter(Evidence.id == evidence_id).one()
        duplicate_conflict = Evidence(
            story_id=story.id,
            article_id=conflicting.article_id,
            claim_text="Second conflicting record",
            evidence_excerpt=conflicting.evidence_excerpt,
            source_url=conflicting.source_url,
            evidence_role="contradictory",
            independent_source_key="second-conflict",
        )
        db.add(duplicate_conflict)
        db.commit()

        result = resolve_contradictory_evidence(
            evidence_id,
            EvidenceContradictionResolution(
                resolution="reject_evidence",
                editor_name="CI Editorial Editor",
                reason="The reviewed account was unsupported after checking the original source.",
            ),
            db,
        )

        assert result["resolved"] is True
        assert result["evidence_role"] == "rejected_candidate"
        assert result["verification_status"] == "disputed"
        assert result["other_contradictions_remain"] is True
    finally:
        db.close()
