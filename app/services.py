from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.catalogue import PROGRAMMES, DESKS, SOURCES, WEEKLY_THEMES
from app.models import Programme, Desk, Source, ResearchTask, Rundown

LAGOS = ZoneInfo("Africa/Lagos")
RESEARCH_OFFSETS = [("t_minus_24h", timedelta(hours=24)), ("t_minus_6h", timedelta(hours=6)), ("t_minus_2h", timedelta(hours=2)), ("t_minus_30m", timedelta(minutes=30))]

def seed_catalogue(db):
    for name, start, duration, fmt in PROGRAMMES:
        if not db.scalar(select(Programme).where(Programme.name == name)):
            db.add(Programme(name=name, start_time=start, duration_minutes=duration, format_key=fmt))
    for slug, name, coverage in DESKS:
        if not db.scalar(select(Desk).where(Desk.slug == slug)):
            db.add(Desk(slug=slug, name=name, coverage=coverage))
    for category, name, url, source_type in SOURCES:
        if not db.scalar(select(Source).where(Source.url == url)):
            db.add(Source(name=name, url=url, source_class=category, source_type=source_type))
    db.commit()

def schedule_research(db, programme_name: str, broadcast_at: datetime):
    if broadcast_at.tzinfo is None:
        raise ValueError("broadcast_at must include a timezone offset")
    broadcast_at = broadcast_at.astimezone(LAGOS)
    tasks = []
    for stage, offset in RESEARCH_OFFSETS:
        due = broadcast_at - offset
        existing = db.scalar(select(ResearchTask).where(
            ResearchTask.programme_name == programme_name,
            ResearchTask.broadcast_at == broadcast_at,
            ResearchTask.stage == stage))
        if existing:
            tasks.append(existing)
            continue
        task = ResearchTask(programme_name=programme_name, broadcast_at=broadcast_at, due_at=due, stage=stage,
                            status="scheduled" if due > datetime.now(timezone.utc) else "due")
        db.add(task); tasks.append(task)
    db.commit()
    return tasks

def build_rundown(programme_name: str, target_minutes: int, segments: list[dict]):
    if target_minutes <= 0: raise ValueError("target_minutes must be positive")
    if not segments: raise ValueError("At least one segment is required")
    total = sum(int(s["duration_minutes"]) for s in segments)
    if total != target_minutes:
        raise ValueError(f"Segment total is {total} minutes; target is {target_minutes}")
    for segment in segments:
        if int(segment["duration_minutes"]) <= 0: raise ValueError("Segment durations must be positive")
        if not segment.get("title"): raise ValueError("Every segment needs a title")
    return {"programme_name": programme_name, "target_minutes": target_minutes, "total_minutes": total,
            "segments": segments, "status": "draft"}

def themes_for_week():
    return [{"weekday": day, "day": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][day],
             "theme": value[0], "description": value[1]} for day, value in WEEKLY_THEMES.items()]
