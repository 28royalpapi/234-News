import asyncio
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Article, CrawlEvent, Source
from app.services.crawler import CrawledArticle
import app.services.ingestion as ingestion


def test_ingestion_fetches_sources_in_parallel_and_isolates_failures(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    active = 0
    peak = 0

    sources = [
        Source(
            name=f"Publisher {index}",
            url=f"https://publisher{index}.example/",
            source_type="news_publisher",
            category="general",
            authority_level="secondary",
            description="test source",
            active=True,
        )
        for index in range(3)
    ]
    db.add_all(sources)
    db.commit()

    async def fake_discover(url, source_name, limit):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.02)
        active -= 1
        if "publisher1" in url:
            raise RuntimeError("simulated upstream failure")
        return [CrawledArticle(
            url=url + "story",
            title="Central bank announces new policy",
            text="The central bank announced a new policy affecting the Nigerian economy. " * 12,
            publisher=source_name,
            published_at=datetime(2026, 12, 9, 10, tzinfo=timezone.utc),
        )]

    monkeypatch.setattr(ingestion, "discover_and_crawl", fake_discover)
    monkeypatch.setattr(ingestion, "INGESTION_CONCURRENCY", 3)
    monkeypatch.setattr(ingestion, "CRAWL_MAX_ARTICLES_PER_SOURCE", 4)

    try:
        result = asyncio.run(ingestion.run_ingestion(db, limit_sources=3))
        assert result["sources_attempted"] == 3
        assert result["articles_saved"] == 2
        assert result["concurrency"] == 3
        assert peak == 3
        assert sorted(row["status"] for row in result["results"]) == [
            "failed", "success", "success"
        ]
        assert db.query(CrawlEvent).count() == 3
        assert db.query(Article).count() == 2
        saved = db.query(Article).order_by(Article.original_url).all()
        assert saved[0].syndication_group == saved[1].syndication_group
        assert db.query(Source).filter(Source.last_status == "failed").count() == 1
        assert db.query(Source).filter(Source.last_status == "success").count() == 2
    finally:
        db.close()
        engine.dispose()
