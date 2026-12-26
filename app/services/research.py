from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.services.breaking_priority import classify_breaking_priority

from app.models import (
    Article, Evidence, Programme, ProgrammeOccurrence, ProgrammeSlot,
    ResearchAssignment, ResearchDesk, ResearchFinding, Story,
)


def _contains_phrase(text: str, phrase: str) -> bool:
    value = (phrase or "").strip()
    if not value:
        return False
    pattern = r"(?<!\w)" + re.escape(value) + r"(?!\w)"
    return re.search(pattern, text or "", flags=re.IGNORECASE) is not None


def score_article_for_desk(title: str, body: str, keywords: list[str]) -> tuple[int, list[str]]:
    """Rank a retrieved article for a desk; this is not an editorial verification score."""
    title_hits = 0
    body_hits = 0
    matched: list[str] = []
    for raw_keyword in keywords or []:
        term = str(raw_keyword).strip()
        if not term:
            continue
        in_title = _contains_phrase(title or "", term)
        in_body = _contains_phrase(body or "", term)
        if in_title or in_body:
            matched.append(term)
            title_hits += int(in_title)
            body_hits += int(in_body)
    return min(100, title_hits * 25 + body_hits * 8), matched


def process_occurrence_assignments(
    db: Session, occurrence_id: str, article_limit: int = 500
) -> dict:
    """Create idempotent desk-to-article findings for a scheduled programme."""
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if occurrence is None:
        return {"occurrence_id": occurrence_id, "assignments_processed": 0, "findings": 0}

    slot = db.query(ProgrammeSlot).filter(
        ProgrammeSlot.id == occurrence.slot_id
    ).first()
    programme = db.query(Programme).filter(
        Programme.id == slot.programme_id
    ).first() if slot else None

    assignments = db.query(ResearchAssignment).filter(
        ResearchAssignment.occurrence_id == occurrence_id
    ).all()
    articles = db.query(Article).order_by(Article.retrieved_at.desc()).limit(
        max(1, min(article_limit, 2000))
    ).all()
    total_findings = 0

    for assignment in assignments:
        desk = db.query(ResearchDesk).filter(
            ResearchDesk.slug == assignment.desk_slug,
            ResearchDesk.active.is_(True),
        ).first()
        if desk is None:
            assignment.status = "blocked"
            continue

        assignment_findings = 0
        for article in articles:
            score, matched_terms = score_article_for_desk(
                article.title, article.text, desk.keywords or []
            )
            if score < 8:
                continue
            breaking = classify_breaking_priority(
                article.title,
                article.feed_summary or article.text[:1200],
                published_at=article.published_at,
            )
            disposition = (
                "urgent_breaking_review" if breaking["priority"] == "urgent_review"
                else "feed_summary_review" if article.feed_summary
                else "priority_review" if score >= 25
                else "candidate"
            )
            finding = db.query(ResearchFinding).filter(
                ResearchFinding.assignment_id == assignment.id,
                ResearchFinding.article_id == article.id,
            ).first()
            if finding is None:
                db.add(ResearchFinding(
                    assignment_id=assignment.id,
                    article_id=article.id,
                    desk_slug=desk.slug,
                    relevance_score=score,
                    matched_terms=matched_terms,
                    disposition=disposition,
                ))
            else:
                finding.relevance_score = score
                finding.matched_terms = matched_terms
                finding.disposition = disposition
            dossier_evidence = db.query(Evidence).filter(
                Evidence.article_id == article.id
            ).first()
            story = db.query(Story).filter(
                Story.id == dossier_evidence.story_id
            ).first() if dossier_evidence else None
            if story is not None:
                if not story.programme_id and programme is not None:
                    story.programme_id = programme.id
                if story.category in {"general", "news"}:
                    story.category = desk.slug
                if story.recommended_duration_minutes is None and programme is not None:
                    story.recommended_duration_minutes = programme.default_duration_minutes
            assignment_findings += 1

        assignment.status = "ready_for_review" if assignment_findings else "no_candidates"
        total_findings += assignment_findings

    db.commit()
    return {
        "occurrence_id": occurrence_id,
        "assignments_processed": len(assignments),
        "findings": total_findings,
        "article_pool_size": len(articles),
    }
