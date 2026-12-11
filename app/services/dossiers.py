from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Article, Evidence, Story


def ensure_article_dossier(
    db: Session,
    article: Article,
    default_category: str = "general",
) -> Story:
    """Create one conservative, source-linked unverified dossier per retrieved article."""
    existing_evidence = db.query(Evidence).filter(
        Evidence.article_id == article.id
    ).first()
    if existing_evidence:
        story = db.query(Story).filter(Story.id == existing_evidence.story_id).first()
        if story is not None:
            return story

    body = (article.text or "").strip()
    if not body:
        raise ValueError("Cannot create an evidence-linked dossier without stored article text")

    story = Story(
        headline=article.title,
        summary=(
            "Unverified source-derived candidate. Confirm event date, figures, quotations "
            "and material claims against the original source and independent evidence."
        ),
        category=(default_category or "general")[:100],
        location=None,
        event_at=None,
        verification_status="unverified",
        editorial_status="needs_review",
        programme_id=None,
        recommended_duration_minutes=None,
        requires_editorial_review=True,
    )
    db.add(story)
    db.flush()

    excerpt = body[:4000]
    db.add(Evidence(
        story_id=story.id,
        article_id=article.id,
        claim_text=f"Source-reported headline: {article.title}",
        evidence_excerpt=excerpt,
        source_url=article.original_url,
        evidence_role="supporting",
        independent_source_key=(
            article.syndication_group or article.content_hash or article.title_signature
        ),
    ))
    db.flush()
    return story
