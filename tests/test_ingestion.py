from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.services.ingestion as ingestion
from app.db import Base
from app.models import Source


@pytest.mark.asyncio
async def test_scheduled_ingestion_respects_source_crawl_intervals(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    now = datetime.now(timezone.utc)
    db.add_all([
        Source(
            name="Not Due", url="https://not-due.example/",
            source_type="publisher", category="general", authority_level="secondary",
            crawl_interval_minutes=30, last_checked_at=now - timedelta(minutes=10),
        ),
        Source(
            name="Due", url="https://due.example/",
            source_type="publisher", category="general", authority_level="secondary",
            crawl_interval_minutes=60, last_checked_at=now - timedelta(minutes=61),
        ),
        Source(
            name="Never Checked", url="https://never-checked.example/",
            source_type="publisher", category="general", authority_level="secondary",
            crawl_interval_minutes=30, last_checked_at=None,
        ),
    ])
    db.commit()

    async def no_articles(source_url, source_name, limit=8, feed_url=None):
        return []

    monkeypatch.setattr(ingestion, "discover_and_crawl", no_articles)
    try:
        scheduled = await ingestion.run_ingestion(db, limit_sources=10)
        assert scheduled["sources_attempted"] == 2
        assert scheduled["sources_skipped_not_due"] == 1
        assert {row["source"] for row in scheduled["results"]} == {
            "Due", "Never Checked"
        }

        manual = await ingestion.run_ingestion(db, limit_sources=10, force=True)
        assert manual["sources_attempted"] == 3
        assert manual["sources_skipped_not_due"] == 0
    finally:
        db.close()
        engine.dispose()



@pytest.mark.asyncio
async def test_failed_publisher_is_recorded_and_other_sources_continue(monkeypatch):
    from app.models import Article, CrawlEvent, Evidence, Story
    from app.services.crawler import CrawledArticle

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    db.add_all([
        Source(
            name="Unavailable Publisher", url="https://unavailable.example/",
            source_type="news_publisher", category="general",
            authority_level="secondary", crawl_interval_minutes=60,
        ),
        Source(
            name="Available Publisher", url="https://available.example/",
            source_type="news_publisher", category="general",
            authority_level="secondary", crawl_interval_minutes=60,
        ),
    ])
    db.commit()

    async def mixed_results(source_url, source_name, limit=8, feed_url=None):
        if "unavailable" in source_url:
            raise RuntimeError("simulated temporary publisher outage")
        return [CrawledArticle(
            url="https://available.example/report",
            title="Infrastructure report published",
            text="The agency published an infrastructure report with a new reference period.",
            publisher=source_name,
            extraction_method="http_trafilatura",
        )]

    monkeypatch.setattr(ingestion, "discover_and_crawl", mixed_results)
    try:
        result = await ingestion.run_ingestion(db, limit_sources=2, force=True)
        assert result["sources_attempted"] == 2
        assert result["articles_saved"] == 1
        statuses = {row["source"]: row["status"] for row in result["results"]}
        assert statuses == {
            "Unavailable Publisher": "failed",
            "Available Publisher": "success",
        }

        unavailable = db.query(Source).filter(
            Source.name == "Unavailable Publisher"
        ).one()
        available = db.query(Source).filter(
            Source.name == "Available Publisher"
        ).one()
        assert unavailable.last_status == "failed"
        assert "simulated temporary publisher outage" in unavailable.last_error
        assert available.last_status == "success"
        assert db.query(Article).count() == 1
        assert db.query(Story).count() == 1
        assert db.query(Evidence).count() == 1
        story = db.query(Story).one()
        evidence = db.query(Evidence).one()
        assert story.verification_status == "unverified"
        assert story.requires_editorial_review is True
        assert evidence.article_id == db.query(Article).one().id
        assert "infrastructure report" in evidence.evidence_excerpt.lower()
        assert evidence.source_url == db.query(Article).one().original_url

        # Re-fetching the same canonical article updates retrieval time but never
        # duplicates its story dossier or evidence row.
        replay = await ingestion.run_ingestion(db, limit_sources=2, force=True)
        assert replay["articles_saved"] == 0
        assert db.query(Article).count() == 1
        assert db.query(Story).count() == 1
        assert db.query(Evidence).count() == 1

        failed_event = db.query(CrawlEvent).filter(
            CrawlEvent.source_id == unavailable.id
        ).order_by(CrawlEvent.started_at.desc()).first()
        assert failed_event.status == "failed"
        assert failed_event.completed_at is not None
        successful_event = db.query(CrawlEvent).filter(
            CrawlEvent.source_id == available.id
        ).order_by(CrawlEvent.started_at.desc()).first()
        assert successful_event.status == "success"
    finally:
        db.close()
        engine.dispose()


@pytest.mark.asyncio
async def test_robots_blocked_source_is_distinct_from_failure_and_other_sources_continue(monkeypatch):
    from app.models import CrawlEvent, Evidence, Story
    from app.services.crawler import CrawledArticle

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    db.add_all([
        Source(
            name="Robots Blocked Publisher", url="https://blocked.example/",
            source_type="news_publisher", category="general",
            authority_level="secondary", crawl_interval_minutes=60,
        ),
        Source(
            name="Allowed Publisher", url="https://allowed.example/",
            source_type="news_publisher", category="general",
            authority_level="secondary", crawl_interval_minutes=60,
        ),
    ])
    db.commit()

    async def mixed_results(source_url, source_name, limit=8, feed_url=None):
        if "blocked" in source_url:
            raise PermissionError("robots.txt disallows crawling this publisher")
        return [CrawledArticle(
            url="https://allowed.example/report",
            title="Allowed source report",
            text="The agency published a source report with confirmed publication metadata.",
            publisher=source_name,
            extraction_method="http_trafilatura",
        )]

    monkeypatch.setattr(ingestion, "discover_and_crawl", mixed_results)
    try:
        result = await ingestion.run_ingestion(db, limit_sources=2, force=True)
        statuses = {row["source"]: row["status"] for row in result["results"]}
        assert statuses == {
            "Robots Blocked Publisher": "blocked",
            "Allowed Publisher": "success",
        }
        blocked = db.query(Source).filter(
            Source.name == "Robots Blocked Publisher"
        ).one()
        assert blocked.last_status == "blocked"
        assert "robots.txt disallows" in blocked.last_error
        blocked_event = db.query(CrawlEvent).filter(
            CrawlEvent.source_id == blocked.id
        ).one()
        assert blocked_event.status == "blocked"
        assert blocked_event.completed_at is not None
        assert db.query(Story).count() == 1
        assert db.query(Evidence).count() == 1
    finally:
        db.close()
        engine.dispose()
