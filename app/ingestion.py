"""Free, standards-based RSS discovery and first-party HTTP article retrieval."""
import hashlib
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
import feedparser
import httpx
import trafilatura
from sqlalchemy import select
from app.config import settings
from app.models import Article, Source

log = logging.getLogger(__name__)

def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))

def extract_feed_candidates(feed_url: str, limit: int = 20):
    parsed = feedparser.parse(feed_url)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Feed parsing failed: {parsed.bozo_exception}")
    return [{"url": e.get("link"), "title": e.get("title", "Untitled"), "published": e.get("published"),
             "author": e.get("author")} for e in parsed.entries[:limit] if e.get("link")]

def retrieve_article(url: str):
    headers = {"User-Agent": settings.ingestion_user_agent}
    with httpx.Client(timeout=settings.ingestion_timeout_seconds, follow_redirects=True, headers=headers) as client:
        response = client.get(url)
        response.raise_for_status()
    downloaded = response.text
    extracted = trafilatura.extract(downloaded, include_comments=False, include_tables=True,
                                    output_format="txt", favor_precision=True)
    metadata = trafilatura.extract_metadata(downloaded)
    if not extracted:
        raise ValueError("Article text extraction returned no usable content")
    published = getattr(metadata, "date", None) if metadata else None
    updated = getattr(metadata, "date", None) if metadata else None
    return {"url": str(response.url), "title": getattr(metadata, "title", None) or "Untitled",
            "author": getattr(metadata, "author", None), "publisher": getattr(metadata, "sitename", None),
            "published_at": published, "updated_at": updated, "content": extracted,
            "content_hash": hashlib.sha256(extracted.encode("utf-8")).hexdigest()}

def ingest_source(db, source: Source):
    # Feed discovery is deliberately explicit: never guess that a homepage is an RSS feed.
    if not source.feed_url:
        return {"source": source.name, "status": "needs_feed_url", "articles": 0}
    candidates = extract_feed_candidates(source.feed_url, settings.ingestion_max_articles_per_source)
    stored, errors = 0, []
    for candidate in candidates:
        try:
            url = canonicalize_url(candidate["url"])
            if db.scalar(select(Article).where(Article.canonical_url == url)): continue
            article = retrieve_article(url)
            db.add(Article(source_id=source.id, canonical_url=url, title=article["title"],
                author=article["author"], publisher=article["publisher"] or source.name,
                content=article["content"], content_hash=article["content_hash"],
                retrieved_at=datetime.now(timezone.utc), status="retrieved"))
            db.flush(); stored += 1
        except Exception as exc:
            errors.append({"url": candidate["url"], "error": str(exc)[:500]})
            log.warning("Article retrieval failed for %s: %s", candidate["url"], exc)
    source.last_success_at = datetime.now(timezone.utc) if stored or not errors else source.last_success_at
    source.last_error = "; ".join(e["error"] for e in errors[:3]) or None
    db.commit()
    return {"source": source.name, "status": "completed_with_errors" if errors else "completed",
            "discovered": len(candidates), "articles": stored, "errors": errors}
