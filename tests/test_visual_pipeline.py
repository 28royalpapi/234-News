from datetime import datetime, time, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.services.visual_pipeline as visual_pipeline
from app.db import Base
from app.models import (
    Article, Evidence, Programme, ProgrammeOccurrence, ProgrammeSlot,
    ResearchAssignment, ResearchDesk, ResearchFinding, Source, Story, VisualAsset,
)


@pytest.mark.asyncio
async def test_scheduled_visual_research_saves_story_linked_unapproved_candidates(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="Test Publisher", url="https://publisher.example/",
            source_type="news_publisher", category="energy",
            authority_level="secondary",
        )
        programme = Programme(
            slug="visual-test", name="Visual Test",
            default_duration_minutes=30,
        )
        desk = ResearchDesk(
            slug="energy-oil-gas", name="Energy Desk",
            remit="Energy", keywords=["refinery"], scope=["Nigeria"],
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
        story = Story(
            headline="Dangote Refinery announces operations update",
            summary="Unverified source-derived candidate.",
            category=desk.slug, verification_status="unverified",
            editorial_status="needs_review", requires_editorial_review=True,
        )
        db.add_all([assignment, story])
        db.flush()
        article = Article(
            source_id=source.id,
            title=story.headline,
            canonical_url="https://publisher.example/refinery",
            original_url="https://publisher.example/refinery",
            publisher=source.name,
            retrieved_at=datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc),
            text="The refinery published an operations update for the Nigerian energy sector.",
            content_hash="c" * 64,
            title_signature="d" * 64,
            syndication_group="group-refinery",
            feed_summary=False,
        )
        db.add(article)
        db.flush()
        db.add_all([
            Evidence(
                story_id=story.id, article_id=article.id,
                claim_text=story.headline, evidence_excerpt=article.text,
                source_url=article.original_url, evidence_role="supporting",
                independent_source_key=article.syndication_group,
            ),
            ResearchFinding(
                assignment_id=assignment.id, article_id=article.id,
                desk_slug=desk.slug, relevance_score=50,
                matched_terms=["refinery"], disposition="priority_review",
            ),
        ])
        db.commit()

        async def fake_search(query, limit=8):
            assert "Dangote Refinery" in query
            assert limit == 5
            return [{
                "media_type": "bitmap",
                "source_url": "https://upload.wikimedia.org/example.jpg",
                "source_page_url": "https://commons.wikimedia.org/wiki/File:Example.jpg",
                "creator": "Example Creator",
                "description": "Illustrative refinery-site image",
                "licence_status": "cc_by_sa",
                "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "attribution_requirements": "Credit Example Creator",
                "file_upload_timestamp": datetime(2023, 1, 1, tzinfo=timezone.utc),
            }]

        monkeypatch.setattr(visual_pipeline, "search_commons", fake_search)
        result = await visual_pipeline.research_occurrence_visuals(db, occurrence.id)

        assert result["stories_checked"] == 1
        assert result["candidates_saved"] == 1
        assert result["rights_cleared"] == 0
        asset = db.query(VisualAsset).one()
        assert asset.story_id == story.id
        assert asset.reuse_approved is False
        assert asset.illustrative_only is True
        assert "event time" in asset.relevance
    finally:
        db.close()
        engine.dispose()
