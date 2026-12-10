from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import CRAWL_MAX_ARTICLES_PER_SOURCE, INGESTION_CONCURRENCY
from app.models import Article, CrawlEvent, Source
from app.services.crawler import discover_and_crawl
from app.services.dedup import (
    canonicalize_url,
    content_fingerprint,
    syndication_key,
    title_signature,
)


def _record_failure(db: Session, source_id: str, event_id: str, exc: Exception) -> dict:
    db.rollback()
    source = db.query(Source).filter(Source.id == source_id).first()
    event = db.query(CrawlEvent).filter(CrawlEvent.id == event_id).first()
    message = str(exc)[:4000]
    if source:
        source.last_status = "failed"
        source.last_error = message[:2000]
    if event:
        event.status = "failed"
        event.error = message
        event.completed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "source": source.name if source else "unknown",
        "status": "failed",
        "error": message,
    }


def _record_success(
    db: Session,
    source: Source,
    event: CrawlEvent,
    articles: list,
) -> dict:
    saved = 0
    for item in articles:
        canonical = canonicalize_url(item.url)
        existing = db.query(Article).filter(Article.canonical_url == canonical).first()
        if existing:
            existing.retrieved_at = datetime.now(timezone.utc)
            continue

        fingerprint = content_fingerprint(item.title, item.text)
        signature = title_signature(item.title)
        matching = (
            db.query(Article)
            .filter(
                (Article.content_hash == fingerprint)
                | (Article.title_signature == signature)
            )
            .first()
        )
        group = (
            matching.syndication_group or matching.content_hash or matching.title_signature
            if matching else None
        )
        if group is None:
            group = syndication_key(item.original_publisher_url, fingerprint, signature)

        db.add(Article(
            source_id=source.id,
            title=item.title,
            canonical_url=canonical,
            original_url=item.url,
            author=item.author,
            publisher=item.publisher or source.name,
            published_at=item.published_at,
            updated_at=item.updated_at,
            retrieved_at=datetime.now(timezone.utc),
            text=item.text,
            feed_summary=item.feed_summary,
            extraction_method=item.extraction_method,
            content_hash=fingerprint,
            title_signature=signature,
            syndication_group=group,
            original_publisher_url=item.original_publisher_url,
        ))
        # Autoflush is disabled for the request sessions; flush to deduplicate
        # later entries in this same source batch before checking the unique URL.
        db.flush()
        saved += 1

    now = datetime.now(timezone.utc)
    source.last_success_at = now
    source.last_status = "success" if articles else "no_items"
    source.last_error = None
    event.entries_found = len(articles)
    event.articles_saved = saved
    event.status = "success"
    event.completed_at = now
    db.commit()
    return {
        "source": source.name,
        "status": event.status,
        "found": len(articles),
        "saved": saved,
    }


async def crawl_source(db: Session, source: Source, limit: int | None = None) -> dict:
    event = CrawlEvent(
        source_id=source.id,
        started_at=datetime.now(timezone.utc),
        status="running",
    )
    source.last_checked_at = datetime.now(timezone.utc)
    db.add(event)
    db.commit()
    try:
        articles = await discover_and_crawl(
            source.url,
            source.name,
            limit or CRAWL_MAX_ARTICLES_PER_SOURCE,
        )
        return _record_success(db, source, event, articles)
    except Exception as exc:
        return _record_failure(db, source.id, event.id, exc)


async def run_ingestion(
    db: Session,
    limit_sources: int = 6,
    source_ids: list[str] | None = None,
) -> dict:
    """Collect several publishers concurrently, then persist results serially.

    Network I/O is bounded by INGESTION_CONCURRENCY. All SQLAlchemy writes happen
    back on the event loop in one ordered pass, avoiding concurrent Session use.
    """
    query = (
        db.query(Source)
        .filter(Source.active.is_(True))
        .order_by(Source.authority_level.asc(), Source.name.asc())
    )
    if source_ids:
        query = query.filter(Source.id.in_(source_ids))
    sources = query.limit(max(1, min(limit_sources, 24))).all()
    if not sources:
        return {"sources_attempted": 0, "articles_saved": 0, "results": []}

    events: dict[str, CrawlEvent] = {}
    started_at = datetime.now(timezone.utc)
    for source in sources:
        source.last_checked_at = started_at
        event = CrawlEvent(
            source_id=source.id,
            started_at=started_at,
            status="running",
        )
        db.add(event)
        events[source.id] = event
    db.commit()

    semaphore = asyncio.Semaphore(max(1, min(INGESTION_CONCURRENCY, 8)))

    async def fetch_one(source: Source):
        async with semaphore:
            try:
                articles = await discover_and_crawl(
                    source.url,
                    source.name,
                    CRAWL_MAX_ARTICLES_PER_SOURCE,
                )
                return articles, None
            except Exception as exc:
                return None, exc

    fetched = await asyncio.gather(*(fetch_one(source) for source in sources))

    results = []
    for source, event, (articles, error) in zip(sources, events.values(), fetched):
        if error is not None:
            results.append(_record_failure(db, source.id, event.id, error))
            continue
        try:
            results.append(_record_success(db, source, event, articles or []))
        except Exception as exc:
            results.append(_record_failure(db, source.id, event.id, exc))

    return {
        "sources_attempted": len(results),
        "articles_saved": sum(int(row.get("saved", 0)) for row in results),
        "results": results,
        "concurrency": max(1, min(INGESTION_CONCURRENCY, 8)),
    }
