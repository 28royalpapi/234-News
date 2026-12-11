from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import CRAWL_MAX_ARTICLES_PER_SOURCE
from app.models import Article, CrawlEvent, Source
from app.services.dossiers import ensure_article_dossier
from app.services.crawler import discover_and_crawl
from app.services.dedup import canonicalize_url, content_fingerprint, syndication_key, title_signature


async def crawl_source(db: Session, source: Source, limit: int | None = None) -> dict:
    event = CrawlEvent(source_id=source.id, started_at=datetime.now(timezone.utc), status="running")
    db.add(event)
    source.last_checked_at = datetime.now(timezone.utc)
    db.commit()
    try:
        articles = await discover_and_crawl(
            source.url, source.name, limit or CRAWL_MAX_ARTICLES_PER_SOURCE,
            feed_url=source.feed_url,
        )
        saved = 0
        for item in articles:
            canonical = canonicalize_url(item.url)
            existing = db.query(Article).filter(Article.canonical_url == canonical).first()
            if existing:
                existing.retrieved_at = datetime.now(timezone.utc)
                ensure_article_dossier(db, existing, source.category)
                continue

            fingerprint = content_fingerprint(item.title, item.text)
            signature = title_signature(item.title)
            matching = (
                db.query(Article)
                .filter((Article.content_hash == fingerprint) | (Article.title_signature == signature))
                .first()
            )
            group = (
                matching.syndication_group or matching.content_hash or matching.title_signature
                if matching else None
            )
            if group is None:
                group = syndication_key(item.original_publisher_url, fingerprint, signature)

            article = Article(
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
            )
            db.add(article)
            db.flush()
            ensure_article_dossier(db, article, source.category)
            saved += 1

        source.last_success_at = datetime.now(timezone.utc)
        source.last_status = "success" if articles else "no_items"
        source.last_error = None
        event.entries_found = len(articles)
        event.articles_saved = saved
        event.status = "success"
        event.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {"source": source.name, "status": event.status, "found": len(articles), "saved": saved}
    except Exception as exc:
        db.rollback()
        source = db.query(Source).filter(Source.id == event.source_id).first()
        event = db.query(CrawlEvent).filter(CrawlEvent.id == event.id).first()
        blocked = isinstance(exc, PermissionError)
        status = "blocked" if blocked else "failed"
        if source:
            source.last_status = status
            source.last_error = str(exc)[:2000]
        if event:
            event.status = status
            event.error = str(exc)[:4000]
            event.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "source": source.name if source else "unknown",
            "status": status,
            "error": str(exc),
        }


async def run_ingestion(
    db: Session,
    limit_sources: int = 6,
    source_ids: list[str] | None = None,
    force: bool = False,
) -> dict:
    query = db.query(Source).filter(Source.active.is_(True)).order_by(
        Source.last_checked_at.asc().nullsfirst(), Source.authority_level.asc(), Source.name.asc()
    )
    if source_ids:
        query = query.filter(Source.id.in_(source_ids))
    candidates = query.all()
    now = datetime.now(timezone.utc)
    sources = []
    skipped_not_due = 0
    for source in candidates:
        checked_at = source.last_checked_at
        if checked_at is not None and checked_at.tzinfo is None:
            checked_at = checked_at.replace(tzinfo=timezone.utc)
        interval = max(5, min(int(source.crawl_interval_minutes or 60), 10080))
        due_at = checked_at + timedelta(minutes=interval) if checked_at else None
        if not (force or source_ids or due_at is None or due_at <= now):
            skipped_not_due += 1
            continue
        sources.append(source)
        if len(sources) >= max(1, min(limit_sources, 24)):
            break

    results = []
    for source in sources:
        results.append(await crawl_source(db, source))
    return {
        "sources_attempted": len(results),
        "sources_skipped_not_due": skipped_not_due,
        "articles_saved": sum(int(row.get("saved", 0)) for row in results),
        "results": results,
    }
