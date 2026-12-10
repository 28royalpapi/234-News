from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Article, CrawlEvent, Source
from app.services.ingestion import run_ingestion


SOURCES = [
    ("Channels Television", "https://www.channelstv.com/"),
    ("Premium Times", "https://www.premiumtimesng.com/"),
    ("TheCable", "https://www.thecable.ng/"),
    ("BusinessDay", "https://businessday.ng/"),
    ("National Bureau of Statistics", "https://www.nigerianstat.gov.ng/"),
]


async def main() -> int:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        for name, url in SOURCES:
            db.add(Source(
                name=name,
                url=url,
                source_type="news_publisher" if name != "National Bureau of Statistics" else "primary_institution",
                category="economy" if name == "National Bureau of Statistics" else "general",
                authority_level="primary" if name == "National Bureau of Statistics" else "secondary",
                description="Live-source acceptance smoke test; temporary SQLite storage only.",
                active=True,
                crawl_interval_minutes=60,
            ))
        db.commit()

        result = await run_ingestion(db, limit_sources=len(SOURCES), force=True)
        articles = db.query(Article).order_by(Article.publisher, Article.retrieved_at).all()
        events = db.query(CrawlEvent).order_by(CrawlEvent.started_at).all()

        payload = {
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "storage": "temporary in-memory SQLite used by the real ingestion service; not production Supabase",
            "sources_tested": len(SOURCES),
            "sources_attempted": result["sources_attempted"],
            "sources_with_articles": sum(row["status"] == "success" and row["found"] > 0 for row in result["results"]),
            "articles_saved": len(articles),
            "crawl_events": len(events),
            "deduplication_check": {
                "articles_saved": len(articles),
                "unique_canonical_urls": len({article.canonical_url for article in articles}),
                "unique_content_hashes": len({article.content_hash for article in articles}),
            },
            "source_results": result["results"],
            "articles": [{
                "id": article.id,
                "source": article.publisher,
                "title": article.title,
                "url": article.original_url,
                "published_at": article.published_at.isoformat() if article.published_at else None,
                "updated_at": article.updated_at.isoformat() if article.updated_at else None,
                "retrieved_at": article.retrieved_at.isoformat(),
                "author": article.author,
                "publisher": article.publisher,
                "canonical_url": article.canonical_url,
                "original_publisher_url": article.original_publisher_url,
                "word_count": len((article.text or "").split()),
                "feed_summary_only": article.feed_summary,
                "extraction_method": article.extraction_method,
                "content_hash": article.content_hash,
                "title_signature": article.title_signature,
                "syndication_group": article.syndication_group,
                "text": article.text or "",
            } for article in articles],
            "sources": [{
                "name": source.name,
                "url": source.url,
                "last_status": source.last_status,
                "last_checked_at": source.last_checked_at.isoformat() if source.last_checked_at else None,
                "last_success_at": source.last_success_at.isoformat() if source.last_success_at else None,
                "last_error": source.last_error,
                "id": source.id,
            } for source in db.query(Source).order_by(Source.name).all()],
            "crawl_events": [{
                "id": event.id,
                "source_id": event.source_id,
                "source_name": db.query(Source).filter(Source.id == event.source_id).first().name,
                "started_at": event.started_at.isoformat(),
                "completed_at": event.completed_at.isoformat() if event.completed_at else None,
                "status": event.status,
                "entries_found": event.entries_found,
                "articles_saved": event.articles_saved,
                "error": event.error,
            } for event in events],
        }
        Path("live-source-results.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["sources_with_articles"] >= 1 and payload["articles_saved"] >= 1 else 1
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
