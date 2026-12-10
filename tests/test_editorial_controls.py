from datetime import datetime, timezone
import hashlib

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.main import StoryCorrectionCreate, StoryVerify, VisualAssetCreate, correct_story, create_visual_asset, verify_story
from app.models import Article, Evidence, Source, Story, StoryCorrection, VisualAsset


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def add_source_article(db, name, authority, group):
    source = Source(
        name=name,
        url=f"https://{name.lower().replace(' ', '-')}.example/",
        source_type="primary_institution" if authority == "primary" else "news_publisher",
        category="general",
        authority_level=authority,
        description="editorial control test source",
    )
    db.add(source)
    db.flush()
    article = Article(
        source_id=source.id,
        title=f"Report from {name}",
        canonical_url=source.url + "report",
        original_url=source.url + "report",
        publisher=name,
        retrieved_at=datetime.now(timezone.utc),
        text="Source text used for verification tests.",
        content_hash=hashlib.sha256((group + "-content").encode()).hexdigest(),
        title_signature=hashlib.sha256((group + "-title").encode()).hexdigest(),
        syndication_group=group,
        extraction_method="http_trafilatura",
    )
    db.add(article)
    db.flush()
    return source, article


def add_story(db):
    story = Story(
        headline="Public agency announces a new infrastructure policy",
        summary="Test story summary",
        category="infrastructure",
        requires_editorial_review=True,
    )
    db.add(story)
    db.commit()
    return story


def test_corroboration_requires_two_independent_syndication_groups(db_session):
    story = add_story(db_session)
    _, first = add_source_article(db_session, "Publisher One", "secondary", "same-group")
    _, syndicated_copy = add_source_article(db_session, "Publisher Two", "secondary", "same-group")
    for article in (first, syndicated_copy):
        db_session.add(Evidence(
            story_id=story.id,
            article_id=article.id,
            claim_text="The agency announced the policy.",
            evidence_excerpt="The agency announced the policy in a statement.",
            source_url=article.original_url,
            evidence_role="supporting",
            independent_source_key=article.syndication_group,
        ))
    db_session.commit()

    with pytest.raises(HTTPException) as error:
        verify_story(story.id, StoryVerify(status="corroborated"), db_session)
    assert error.value.status_code == 409


def test_corroboration_accepts_two_distinct_source_groups(db_session):
    story = add_story(db_session)
    _, first = add_source_article(db_session, "Publisher One", "secondary", "group-one")
    _, second = add_source_article(db_session, "Publisher Two", "secondary", "group-two")
    for article in (first, second):
        db_session.add(Evidence(
            story_id=story.id,
            article_id=article.id,
            claim_text="The agency announced the policy.",
            evidence_excerpt="The agency announced the policy in a statement.",
            source_url=article.original_url,
            evidence_role="supporting",
            independent_source_key=article.syndication_group,
        ))
    db_session.commit()

    result = verify_story(story.id, StoryVerify(status="corroborated"), db_session)
    db_session.refresh(story)
    assert result["verification_status"] == "corroborated"
    assert story.verification_status == "corroborated"


def test_primary_confirmation_requires_registered_primary_source(db_session):
    story = add_story(db_session)
    _, article = add_source_article(db_session, "Publisher", "secondary", "publisher-group")
    db_session.add(Evidence(
        story_id=story.id,
        article_id=article.id,
        claim_text="A project was approved.",
        evidence_excerpt="The report says the project was approved.",
        source_url=article.original_url,
        evidence_role="primary",
        independent_source_key="publisher-group",
    ))
    db_session.commit()

    with pytest.raises(HTTPException) as error:
        verify_story(story.id, StoryVerify(status="confirmed_by_primary_evidence"), db_session)
    assert error.value.status_code == 409


def test_primary_confirmation_accepts_primary_institutional_evidence(db_session):
    story = add_story(db_session)
    _, article = add_source_article(db_session, "Official Commission", "primary", "official-group")
    db_session.add(Evidence(
        story_id=story.id,
        article_id=article.id,
        claim_text="A project was approved.",
        evidence_excerpt="The commission's official order approves the project.",
        source_url=article.original_url,
        evidence_role="primary",
        independent_source_key="official-group",
    ))
    db_session.commit()

    result = verify_story(
        story.id, StoryVerify(status="confirmed_by_primary_evidence"), db_session
    )
    assert result["verification_status"] == "confirmed_by_primary_evidence"


def test_correction_endpoint_preserves_previous_and_revised_versions(db_session):
    story = add_story(db_session)
    original_headline = story.headline
    result = correct_story(story.id, StoryCorrectionCreate(
        revised_headline="Agency announces revised infrastructure policy",
        revised_summary="Updated summary after checking the official document.",
        reason="The original headline overstated the scope of the announcement.",
        corrected_by="test-editor",
    ), db_session)
    db_session.refresh(story)
    correction = db_session.query(StoryCorrection).one()
    assert result["correction_recorded"] is True
    assert correction.previous_headline == original_headline
    assert correction.revised_headline == story.headline
    assert story.verification_status == "corrected"


def test_unknown_visual_license_cannot_be_approved(db_session):
    with pytest.raises(HTTPException) as error:
        create_visual_asset(VisualAssetCreate(
            media_type="image",
            source_url="https://upload.wikimedia.org/example.jpg",
            licence_status="unknown",
            reuse_approved=True,
        ), db_session)
    assert error.value.status_code == 409
    assert db_session.query(VisualAsset).count() == 0


def test_visual_candidate_is_saved_unapproved_by_default(db_session):
    result = create_visual_asset(VisualAssetCreate(
        media_type="image",
        source_url="https://upload.wikimedia.org/example.jpg",
        licence_status="cc_by",
        reuse_approved=False,
        illustrative_only=True,
    ), db_session)
    asset = db_session.query(VisualAsset).one()
    assert result["reuse_approved"] is False
    assert asset.licence_status == "cc_by"
    assert asset.illustrative_only is True
