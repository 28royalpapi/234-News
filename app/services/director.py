from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import NEWSROOM_TZ
from app.models import (
    Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchAssignment, ResearchDesk,
)
from app.services.editorial import resolve_theme

BROADCAST_WIDE = {
    "nigeria-morning-brief", "nigeria-today", "midday-news-update",
    "evening-headlines", "late-brief",
}
THEME_DESKS = {
    0: ["energy-oil-gas", "electricity-infrastructure", "agriculture-environment"],
    1: ["nigerian-politics", "african-international"],
    2: ["business-corporate", "financial-markets"],
    3: ["technology-ai", "science-innovation"],
    4: ["african-international", "nigerian-politics", "business-corporate", "agriculture-environment"],
    5: ["education-health", "agriculture-environment", "entertainment-culture", "sports"],
    6: [
        "nigerian-politics", "african-international", "energy-oil-gas",
        "electricity-infrastructure", "business-corporate", "financial-markets",
        "technology-ai", "science-innovation", "education-health",
        "agriculture-environment", "sports", "entertainment-culture",
    ],
}
PROGRAMME_DESKS = {
    "the-agenda": ["nigerian-politics", "african-international", "business-corporate",
                   "energy-oil-gas", "electricity-infrastructure"],
    "markets-money": ["business-corporate", "financial-markets"],
    "africa-world-brief": ["african-international", "business-corporate",
                           "agriculture-environment", "energy-oil-gas"],
    "sports-culture": ["sports", "entertainment-culture"],
    "visual-report": ["science-innovation", "technology-ai", "agriculture-environment"],
}


def desk_slugs_for_programme(programme_slug: str, weekday: int, theme_aware: bool = False) -> list[str]:
    if programme_slug in BROADCAST_WIDE:
        return list(THEME_DESKS[6])
    if theme_aware:
        return list(THEME_DESKS[weekday])
    return list(PROGRAMME_DESKS.get(programme_slug, THEME_DESKS[weekday]))


def assign_occurrence_desks(db: Session, occurrence: ProgrammeOccurrence) -> int:
    slot = db.query(ProgrammeSlot).filter(ProgrammeSlot.id == occurrence.slot_id).first()
    if not slot:
        return 0
    programme = db.query(Programme).filter(Programme.id == slot.programme_id).first()
    if not programme:
        return 0
    start = occurrence.start_at
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    weekday = start.astimezone(NEWSROOM_TZ).weekday()
    theme = resolve_theme(weekday)
    breaking_override = bool(occurrence.breaking_news_override)
    target_slugs = (
        list(THEME_DESKS[6])
        if breaking_override
        else desk_slugs_for_programme(programme.slug, weekday, programme.theme_aware)
    )
    deadline = occurrence.start_at - timedelta(minutes=30)
    created = 0
    for slug in target_slugs:
        desk = db.query(ResearchDesk).filter(
            ResearchDesk.slug == slug, ResearchDesk.active.is_(True)
        ).first()
        if not desk:
            continue
        existing = db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrence.id,
            ResearchAssignment.desk_slug == slug,
        ).first()
        priority = "high" if (
            breaking_override or programme.theme_aware or programme.slug in BROADCAST_WIDE
        ) else "normal"
        if breaking_override:
            instructions = (
                f"BREAKING NEWS OVERRIDE for {programme.name}: {occurrence.breaking_news_headline}. "
                f"Reason: {occurrence.breaking_news_reason or 'Editorial override'}. "
                "This development takes priority over the scheduled weekly theme. "
                "Find source-backed facts, primary documents, independent reporting, contradictions "
                "and context within this desk's remit. Do not assume the claim is confirmed."
            )
        else:
            instructions = (
                f"Prepare evidence-led research for {programme.name}. "
                f"Editorial priority: {theme}. This theme is a priority, not a restriction; "
                "surface any material breaking development outside the theme."
            )
        if existing:
            if breaking_override:
                existing.priority = "high"
                existing.instructions = instructions
                existing.due_at = datetime.now(timezone.utc)
                if existing.status != "blocked":
                    existing.status = "assigned"
            continue
        db.add(ResearchAssignment(
            occurrence_id=occurrence.id,
            desk_slug=slug,
            priority=priority,
            instructions=instructions,
            due_at=datetime.now(timezone.utc) if breaking_override else deadline,
            status="assigned",
        ))
        created += 1
    return created
