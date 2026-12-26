from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Article
from app.services.breaking_priority import classify_breaking_priority
from app.services.ingestion import run_ingestion


async def run_agent_rich(db: Session, source_limit: int = 6) -> dict:
    """Continuous source scout: ingest due publishers and surface urgent leads for editors.

    It deliberately does not verify, paraphrase, approve or publish stories.
    """
    ingestion = await run_ingestion(db, limit_sources=max(1, min(source_limit, 12)))
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=6)
    articles = (
        db.query(Article)
        .filter(Article.published_at.is_not(None), Article.published_at >= cutoff)
        .order_by(Article.published_at.desc(), Article.retrieved_at.desc())
        .limit(250)
        .all()
    )
    urgent = []
    for article in articles:
        triage = classify_breaking_priority(
            article.title,
            article.feed_summary or article.text[:1600],
            published_at=article.published_at,
            now=now,
        )
        if triage["priority"] != "urgent_review":
            continue
        urgent.append({
            "article_id": article.id,
            "headline": article.title,
            "publisher": article.publisher or "Unknown publisher",
            "source_url": article.original_url or article.canonical_url,
            "published_at": article.published_at.isoformat(),
            "retrieved_at": article.retrieved_at.isoformat() if article.retrieved_at else None,
            "triage": triage,
            "editorial_status": "unverified_candidate",
            "next_action": "independent_corroboration_and_duty_editor_review",
        })
    return {
        "agent": "Agent Rich",
        "run_at": now.isoformat(),
        "ingestion": ingestion,
        "recent_articles_examined": len(articles),
        "urgent_editorial_leads": urgent[:25],
        "automatically_published": 0,
        "verification_performed": False,
        "paraphrasing_performed": False,
    }
