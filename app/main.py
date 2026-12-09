from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.database import Base, engine, get_db
from app.models import Programme, Desk, Source, Article, Story, ResearchTask, Rundown, MediaAsset
from app.services import seed_catalogue, schedule_research, build_rundown, themes_for_week
from app.ingestion import ingest_source

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    from app.database import SessionLocal
    db = SessionLocal()
    try: seed_catalogue(db)
    finally: db.close()
    yield

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    from pathlib import Path
    return (Path(__file__).parent / "static" / "index.html").read_text()

@app.get("/health")
def health():
    return {"status": "ok", "service": "234-newsroom-api", "timezone": settings.timezone,
            "now": datetime.now(ZoneInfo(settings.timezone)).isoformat()}

@app.get("/api/timetable")
def timetable(db: Session = Depends(get_db)):
    return {"timezone": settings.timezone, "programmes": [vars_public(p) for p in db.scalars(select(Programme).order_by(Programme.start_time)).all()],
            "weekly_themes": themes_for_week()}

@app.patch("/api/programmes/{programme_id}")
def update_programme(programme_id: int, payload: dict, db: Session = Depends(get_db)):
    item = db.get(Programme, programme_id)
    if not item: raise HTTPException(404, "Programme not found")
    if "name" in payload: item.name = str(payload["name"])[:160]
    if "start_time" in payload:
        value = str(payload["start_time"])
        if len(value) != 5 or value[2] != ":": raise HTTPException(422, "start_time must be HH:MM")
        item.start_time = value
    if "duration_minutes" in payload:
        value = int(payload["duration_minutes"])
        if not 1 <= value <= 240: raise HTTPException(422, "duration_minutes must be 1..240")
        item.duration_minutes = value
    if "active" in payload: item.active = bool(payload["active"])
    db.commit(); db.refresh(item)
    return vars_public(item)

@app.get("/api/desks")
def desks(db: Session = Depends(get_db)):
    return [ {"id": d.id, "slug": d.slug, "name": d.name, "coverage": d.coverage, "active": d.active}
             for d in db.scalars(select(Desk).order_by(Desk.name)).all() ]

@app.get("/api/sources")
def sources(db: Session = Depends(get_db)):
    return [{"id": s.id, "name": s.name, "url": s.url, "source_class": s.source_class,
             "source_type": s.source_type, "feed_url": s.feed_url, "enabled": s.enabled,
             "last_success_at": s.last_success_at, "last_error": s.last_error}
            for s in db.scalars(select(Source).order_by(Source.name)).all()]

@app.patch("/api/sources/{source_id}")
def update_source(source_id: int, payload: dict, db: Session = Depends(get_db)):
    source = db.get(Source, source_id)
    if not source: raise HTTPException(404, "Source not found")
    if "feed_url" in payload: source.feed_url = payload["feed_url"]
    if "enabled" in payload: source.enabled = bool(payload["enabled"])
    db.commit()
    return {"id": source.id, "name": source.name, "feed_url": source.feed_url, "enabled": source.enabled}

@app.post("/api/sources/{source_id}/ingest")
def run_ingestion(source_id: int, db: Session = Depends(get_db)):
    source = db.get(Source, source_id)
    if not source: raise HTTPException(404, "Source not found")
    if not source.enabled: raise HTTPException(409, "Source is disabled")
    return ingest_source(db, source)

@app.get("/api/articles")
def articles(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    return [{"id": a.id, "title": a.title, "url": a.canonical_url, "publisher": a.publisher,
             "author": a.author, "retrieved_at": a.retrieved_at, "status": a.status}
            for a in db.scalars(select(Article).order_by(Article.retrieved_at.desc()).limit(limit)).all()]

@app.post("/api/research/schedule")
def create_research_schedule(payload: dict, db: Session = Depends(get_db)):
    name = payload.get("programme_name")
    broadcast = payload.get("broadcast_at")
    if not name or not broadcast: raise HTTPException(422, "programme_name and timezone-aware broadcast_at are required")
    try: at = datetime.fromisoformat(broadcast.replace("Z", "+00:00"))
    except ValueError: raise HTTPException(422, "broadcast_at must be ISO-8601")
    try: tasks = schedule_research(db, name, at)
    except ValueError as exc: raise HTTPException(422, str(exc))
    return [{"id": t.id, "stage": t.stage, "due_at": t.due_at, "status": t.status} for t in tasks]

@app.get("/api/research/tasks")
def research_tasks(db: Session = Depends(get_db)):
    return [{"id": t.id, "programme_name": t.programme_name, "broadcast_at": t.broadcast_at,
             "due_at": t.due_at, "stage": t.stage, "status": t.status}
            for t in db.scalars(select(ResearchTask).order_by(ResearchTask.due_at)).all()]

@app.post("/api/rundowns/validate")
def validate_rundown(payload: dict):
    try: return build_rundown(payload["programme_name"], int(payload["target_minutes"]), payload["segments"])
    except (KeyError, ValueError, TypeError) as exc: raise HTTPException(422, str(exc))

@app.get("/api/stories")
def stories(db: Session = Depends(get_db)):
    return [{"id": s.id, "headline": s.headline, "topic": s.topic, "verification_status": s.verification_status,
             "editorial_status": s.editorial_status, "assigned_programme": s.assigned_programme}
            for s in db.scalars(select(Story).order_by(Story.created_at.desc()).limit(100)).all()]

@app.get("/api/media")
def media(db: Session = Depends(get_db)):
    return [{"id": m.id, "url": m.url, "description": m.description, "rights_status": m.rights_status,
             "cleared_for_broadcast": m.cleared_for_broadcast, "illustrative_only": m.illustrative_only}
            for m in db.scalars(select(MediaAsset).order_by(MediaAsset.id.desc()).limit(100)).all()]

def vars_public(p):
    return {"id": p.id, "name": p.name, "start_time": p.start_time, "duration_minutes": p.duration_minutes,
            "format_key": p.format_key, "active": p.active}
