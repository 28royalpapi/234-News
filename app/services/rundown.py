from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from datetime import timezone

from app.config import NEWSROOM_TZ, SPEAKING_RATE_WPM
from app.services.editorial import resolve_theme

from app.models import (
    Article, Evidence, Programme, ProgrammeOccurrence, ProgrammeSlot,
    ResearchAssignment, ResearchFinding, Rundown, RundownSegment, Story, VisualAsset,
)

ENERGY_30_MIN = [
    ("Opening and headlines", 2),
    ("Main oil and gas development", 6),
    ("Refinery and downstream report", 5),
    ("Electricity and gas supply analysis", 5),
    ("Supporting footage and data explanation", 4),
    ("Interview or discussion", 6),
    ("Closing and next developments", 2),
]


def allocate_segments(target_minutes: int, theme: str = "") -> list[tuple[str, int]]:
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive")
    if target_minutes == 30 and "Energy Africa" in theme:
        return ENERGY_30_MIN.copy()

    templates = [
        ("Opening and verified headlines", 8),
        ("Lead report", 24),
        ("Sector or policy development", 20),
        ("Data and visual explanation", 18),
        ("Interview or analysis segment", 20),
        ("Closing and next developments", 10),
    ]
    durations = [target_minutes * weight // 100 for _, weight in templates]
    remainder = target_minutes - sum(durations)
    for index in range(remainder):
        durations[index % len(durations)] += 1
    return [(templates[index][0], durations[index]) for index in range(len(templates)) if durations[index] > 0]


def generate_draft_rundown(db: Session, occurrence: ProgrammeOccurrence) -> Rundown:
    existing = db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).first()
    slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == occurrence.slot_id).first()
    if not slot:
        raise ValueError("Programme slot for this occurrence was not found")
    programme = db.query(Programme).filter(Programme.id == slot.programme_id).first()
    theme = ""
    if programme and programme.theme_aware:
        start_at = occurrence.start_at
        if start_at.tzinfo is None:
            start_at = start_at.replace(tzinfo=timezone.utc)
        theme = resolve_theme(start_at.astimezone(NEWSROOM_TZ).weekday())
    segments = allocate_segments(slot.duration_minutes, theme)

    if existing:
        rundown = existing
        rundown.target_duration_minutes = slot.duration_minutes
    else:
        rundown = Rundown(
            occurrence_id=occurrence.id,
            target_duration_minutes=slot.duration_minutes,
            shortage_minutes=slot.duration_minutes,
            status="draft_needs_editorial_content",
        )
        db.add(rundown)
        db.flush()

    # Re-running a research checkpoint must never erase an editor's script.
    # Segments are reconciled by stable position and human-written narration is
    # preserved; new research can fill only still-empty draft segments.
    existing_segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).all()
    existing_by_position = {row.position: row for row in existing_segments}

    # Select source-linked desk candidates and collapse syndicated copies. Candidates
    # make the rundown actionable but do not constitute verified facts or finished scripts.
    assignment_ids = select(ResearchAssignment.id).where(
        ResearchAssignment.occurrence_id == occurrence.id
    )
    candidate_rows = (
        db.query(ResearchFinding, Article)
        .join(Article, Article.id == ResearchFinding.article_id)
        .filter(ResearchFinding.assignment_id.in_(assignment_ids))
        .order_by(ResearchFinding.relevance_score.desc(), Article.retrieved_at.desc())
        .limit(120)
        .all()
    )
    candidates = []
    seen_groups = set()
    for finding, article in candidate_rows:
        group = article.syndication_group or article.content_hash
        if group in seen_groups:
            continue
        seen_groups.add(group)
        candidates.append((finding, article))

    # A time-balanced outline is not proof that verified material fills airtime.
    # Keep the entire duration marked as a content gap until editors approve scripts.
    rundown.shortage_minutes = slot.duration_minutes
    rundown.status = "draft_needs_editorial_content"
    for position, (title, minutes) in enumerate(segments, start=1):
        visual_cues = []
        if position <= len(candidates):
            finding, article = candidates[position - 1]
            facts = [{
                "kind": "candidate_source_lead",
                "editorial_status": "unverified_candidate",
                "article_id": article.id,
                "title": article.title,
                "publisher": article.publisher or "Unknown publisher",
                "url": article.original_url,
                "published_at": article.published_at.isoformat() if article.published_at else None,
                "retrieved_at": article.retrieved_at.isoformat(),
                "relevance_score": finding.relevance_score,
                "feed_summary_only": bool(article.feed_summary),
                "syndication_group": article.syndication_group,
                "matched_terms": finding.matched_terms or [],
            }]
            refs = [article.id]
            editorial_status = "needs_verification"

            linked_story_ids = [
                row[0] for row in db.query(Evidence.story_id).filter(
                    Evidence.article_id == article.id,
                    Evidence.evidence_role.in_(["supporting", "primary"]),
                ).all()
            ]
            assets = db.query(VisualAsset).filter(
                VisualAsset.story_id.in_(linked_story_ids)
            ).all() if linked_story_ids else []
            visual_cues = [{
                "kind": "story_linked_visual_candidate",
                "asset_id": asset.id,
                "media_type": asset.media_type,
                "description": asset.description,
                "relevance": asset.relevance,
                "source_url": asset.source_url,
                "source_page_url": asset.source_page_url,
                "creator": asset.creator,
                "licence_status": asset.licence_status,
                "license_url": asset.license_url,
                "attribution_requirements": asset.attribution_requirements,
                "reuse_approved": asset.reuse_approved,
                "illustrative_only": asset.illustrative_only,
                "production_action": (
                    "eligible_for_producer_review_as_labelled_illustration"
                    if asset.reuse_approved and asset.illustrative_only
                    else "eligible_for_producer_review_as_event_specific_visual"
                    if asset.reuse_approved and not asset.illustrative_only
                    else "hold_pending_rights_and_editorial_review"
                ),
                "event_authenticity": (
                    "illustrative_only_not_event_evidence"
                    if asset.illustrative_only
                    else "separately_reviewed_event_specific_media"
                ),
            } for asset in assets]
            if not visual_cues:
                visual_cues = [{
                    "kind": "visual_research_gap",
                    "production_action": "search_required",
                    "note": "No story-linked visual candidate is stored for this source lead.",
                }]
        else:
            facts = []
            refs = []
            editorial_status = "needs_research"
            visual_cues = [{
                "kind": "visual_research_gap",
                "production_action": "search_required",
                "note": "No source-backed story is assigned to this segment yet.",
            }]

        title_lower = title.lower()
        if "opening" in title_lower:
            narration_share = 0.70
            transition = "Open on presenter; deliver headlines; transition to the lead report."
        elif "closing" in title_lower:
            narration_share = 0.65
            transition = "Recap confirmed developments, identify follow-up questions and close on presenter."
        elif "footage" in title_lower or "visual" in title_lower or "data explanation" in title_lower:
            narration_share = 0.30
            transition = "Use only rights-cleared visuals or sourced graphics; maintain source credits; return to presenter."
        elif "interview" in title_lower or "discussion" in title_lower:
            narration_share = 0.25
            transition = "Introduce the guest and discussion question; reserve the remaining segment for interview exchange."
        else:
            narration_share = 0.60
            transition = "Presenter introduction, source-led report, context and data explanation, then transition to the next segment."

        target_words = max(0, round(minutes * SPEAKING_RATE_WPM * narration_share))
        segment = existing_by_position.get(position)
        if segment is not None:
            # Keep edited narration and any already-approved segment completely
            # intact. It is safer to show a review gap than overwrite editorial work.
            if (segment.narration or "").strip() or segment.editorial_status in {
                "approved", "broadcast_ready", "completed"
            }:
                continue
            segment.title = segment.title or title
            segment.duration_minutes = minutes
            if not (segment.target_narration_words or 0):
                segment.target_narration_words = target_words
            if not (segment.speaking_rate_wpm or 0):
                segment.speaking_rate_wpm = SPEAKING_RATE_WPM
            if not (segment.transition_instructions or "").strip():
                segment.transition_instructions = transition
            if facts:
                segment.facts = facts
                segment.evidence_refs = refs
            if visual_cues:
                # Rights review and event-authenticity decisions can change after
                # initial rundown creation; refresh the cue metadata for empty scripts.
                segment.visual_cues = visual_cues
            if not segment.editorial_status:
                segment.editorial_status = editorial_status
        else:
            db.add(RundownSegment(
                rundown_id=rundown.id,
                position=position,
                title=title,
                duration_minutes=minutes,
                narration="",
                target_narration_words=target_words,
                speaking_rate_wpm=SPEAKING_RATE_WPM,
                transition_instructions=transition,
                facts=facts,
                evidence_refs=refs,
                visual_cues=visual_cues,
                editorial_status=editorial_status,
            ))
    db.flush()
    all_segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).all()
    segment_total = sum(row.duration_minutes for row in all_segments)
    if segment_total != slot.duration_minutes:
        rundown.shortage_minutes = slot.duration_minutes
        rundown.status = "duration_reconciliation_required"
    else:
        # The presence of a timed outline does not satisfy editorial airtime.
        rundown.shortage_minutes = slot.duration_minutes
        if rundown.status not in {"approved", "broadcast_ready", "completed"}:
            rundown.status = "draft_needs_editorial_content"
    db.commit()
    db.refresh(rundown)
    return rundown
