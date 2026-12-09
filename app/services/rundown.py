from __future__ import annotations

from sqlalchemy.orm import Session
from datetime import timezone

from app.config import NEWSROOM_TZ
from app.services.editorial import resolve_theme

from app.models import (
    Article, Evidence, Programme, ProgrammeOccurrence, ProgrammeSlot,
    Rundown, RundownSegment, Story,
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
        db.query(RundownSegment).filter(RundownSegment.rundown_id == existing.id).delete()
        rundown = existing
    else:
        rundown = Rundown(
            occurrence_id=occurrence.id,
            target_duration_minutes=slot.duration_minutes,
            shortage_minutes=slot.duration_minutes,
            status="draft_needs_editorial_content",
        )
        db.add(rundown)
        db.flush()

    # A time-balanced outline is not proof that verified material fills airtime.
    # Until approved, evidence-linked scripts have measured durations, report the full
    # duration as a content gap rather than inventing copy or claiming readiness.
    rundown.shortage_minutes = slot.duration_minutes
    rundown.status = "draft_needs_editorial_content"
    for position, (title, minutes) in enumerate(segments, start=1):
        refs = []
        db.add(RundownSegment(
            rundown_id=rundown.id,
            position=position,
            title=title,
            duration_minutes=minutes,
            narration="",
            facts=[],
            evidence_refs=refs,
            visual_cues=[],
            editorial_status="needs_research" if not refs else "needs_script",
        ))
    db.commit()
    db.refresh(rundown)
    return rundown
