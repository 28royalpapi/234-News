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
