from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import (
    Article, Evidence, ProgrammeOccurrence, ResearchAssignment, ResearchFinding,
    Story, VisualAsset,
)
from app.services.media_research import search_commons


async def research_occurrence_visuals(
    db: Session,
    occurrence_id: str,
    max_stories: int = 4,
    images_per_story: int = 5,
) -> dict:
    """Search contextual Commons media for researched dossiers; never auto-clear rights."""
    assignments = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id
    ).all()
    assignment_ids = [row.id for row in assignments]
    if not assignment_ids:
        return {
            "occurrence_id": occurrence_id,
            "status": "no_assignments",
            "stories_checked": 0,
            "candidates_saved": 0,
            "errors": [],
        }

    rows = (
        db.query(ResearchFinding, Article)
        .join(Article, Article.id == ResearchFinding.article_id)
        .filter(ResearchFinding.assignment_id.in_(assignment_ids))
        .order_by(ResearchFinding.relevance_score.desc(), Article.retrieved_at.desc())
        .limit(120)
        .all()
    )

    selected: list[tuple[Story, Article]] = []
    seen_syndication: set[str] = set()
    seen_story_ids: set[str] = set()
    for finding, article in rows:
        if article.feed_summary or not (article.text or "").strip():
            continue
        group = article.syndication_group or article.content_hash
        if group in seen_syndication:
            continue
        seen_syndication.add(group)

        evidence = db.query(Evidence).filter(
            Evidence.article_id == article.id
        ).first()
        if evidence is None:
            continue
        story = db.query(Story).filter(Story.id == evidence.story_id).first()
        if story is None or story.id in seen_story_ids:
            continue
        seen_story_ids.add(story.id)
        selected.append((story, article))
        if len(selected) >= max(1, min(max_stories, 8)):
            break

    errors = []
    saved = 0
    checked = 0
    for story, article in selected:
        query = " ".join((story.headline or article.title).split())[:180]
        checked += 1
        try:
            candidates = await search_commons(
                query, limit=max(1, min(images_per_story, 8))
            )
        except Exception as exc:
            errors.append({
                "story_id": story.id,
                "headline": story.headline,
                "error": f"{type(exc).__name__}: {exc}"[:1000],
            })
            continue

        for item in candidates:
            source_url = item.get("source_url")
            source_page_url = item.get("source_page_url")
            if not source_url or not source_page_url:
                continue
            asset = db.query(VisualAsset).filter(
                VisualAsset.source_url == source_url
            ).first()
            if asset is not None:
                if asset.story_id is None:
                    asset.story_id = story.id
                continue
            db.add(VisualAsset(
                story_id=story.id,
                media_type=item.get("media_type") or "image",
                source_url=source_url,
                source_page_url=source_page_url,
                license_url=item.get("licence_url") or None,
                creator=item.get("creator") or None,
                uploaded_at=item.get("file_upload_timestamp"),
                description=item.get("description") or item.get("title") or "",
                relevance=(
                    f"Contextual candidate for {story.headline}. "
                    f"Commons query: {query}. "
                    "Verify event/date relevance independently; upload time is not event time."
                ),
                licence_status=item.get("licence_status") or "unknown",
                attribution_requirements=item.get("attribution_requirements") or "",
                reuse_approved=False,
                illustrative_only=True,
            ))
            saved += 1
    db.commit()
    return {
        "occurrence_id": occurrence_id,
        "status": "completed_with_errors" if errors else "completed",
        "stories_checked": checked,
        "candidates_saved": saved,
        "errors": errors,
        "rights_cleared": 0,
    }
