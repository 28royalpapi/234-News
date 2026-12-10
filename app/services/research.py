from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import (
    Article,
    ProgrammeOccurrence,
    ResearchAssignment,
    ResearchDesk,
    ResearchFinding,
)
from app.services.dedup import normalized_text


def _article_matches_desk(article: Article, desk: ResearchDesk) -> tuple[int, list[str]]:
    title = normalized_text(article.title)
    body = normalized_text(article.text)
    haystack = f"{title} {body}".strip()
    matched: list[str] = []
    title_hits = 0
    body_hits = 0
    for raw in desk.keywords or []:
        keyword = normalized_text(str(raw))
        if len(keyword) < 3 or keyword not in haystack:
            continue
        matched.append(str(raw))
        if keyword in title:
            title_hits += 1
        else:
            body_hits += 1
    score = min(100, title_hits * 35 + body_hits * 12)
    return score, matched


def refresh_occurrence_research(
    db: Session,
    occurrence: ProgrammeOccurrence,
    lookback_days: int = 7,
    article_limit: int = 500,
    assignment_id: str | None = None,
) -> dict:
    """Turn retrieved articles into desk-specific, source-linked research candidates.

    These are discovery candidates, not verified facts or publishable copy. Editors
    must still inspect the source and attach claim-level evidence to a story dossier.
    """
    if lookback_days < 1 or article_limit < 1:
        raise ValueError("lookback_days and article_limit must be positive")

    assignment_query = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence.id
    )
    if assignment_id:
        assignment_query = assignment_query.filter(
            ResearchAssignment.id == assignment_id
        )
    assignments = assignment_query.all()
    if assignment_id and not assignments:
        raise ValueError("Research assignment does not belong to this programme occurrence")
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    articles = (
        db.query(Article)
        .filter(Article.retrieved_at >= cutoff)
        .order_by(Article.retrieved_at.desc())
        .limit(article_limit)
        .all()
    )

    candidates_added = 0
    assignments_with_candidates = 0
    for assignment in assignments:
        # A human-completed assignment must not be reopened by a later scheduled refresh.
        if assignment.status == "completed":
            continue
        desk = db.query(ResearchDesk).filter(
            ResearchDesk.slug == assignment.desk_slug
        ).first()
        if not desk:
            assignment.status = "blocked"
            continue

        assignment.status = "in_progress"
        for article in articles:
            score, matched_terms = _article_matches_desk(article, desk)
            if not matched_terms:
                continue
            finding = db.query(ResearchFinding).filter(
                ResearchFinding.assignment_id == assignment.id,
                ResearchFinding.article_id == article.id,
            ).first()
            if finding:
                finding.relevance_score = max(finding.relevance_score, score)
                finding.matched_terms = sorted(set(finding.matched_terms or []) | set(matched_terms))
                continue
            db.add(ResearchFinding(
                assignment_id=assignment.id,
                article_id=article.id,
                desk_slug=desk.slug,
                relevance_score=score,
                matched_terms=matched_terms,
                disposition="candidate",
            ))
            candidates_added += 1
            db.flush()

        candidate_count = db.query(ResearchFinding).filter(
            ResearchFinding.assignment_id == assignment.id
        ).count()
        if candidate_count:
            assignment.status = "ready_for_review"
            assignments_with_candidates += 1

    db.commit()
    return {
        "assignments_checked": len(assignments),
        "assignments_with_candidates": assignments_with_candidates,
        "articles_considered": len(articles),
        "candidates_added": candidates_added,
        "lookback_days": lookback_days,
        "editorial_review_required": True,
    }
