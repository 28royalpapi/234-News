import asyncio
from datetime import datetime, time, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Programme, ProgrammeOccurrence, ProgrammeSlot, ResearchTask
import app.services.scheduler as scheduler


def test_full_source_outage_enters_retry_path(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="retry-test", name="Retry Test", default_duration_minutes=30
        )
        db.add(programme)
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026, 12, 14, 7, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()
        task = ResearchTask(
            occurrence_id=occurrence.id,
            stage="T_MINUS_24H",
            scheduled_at=datetime(2026, 12, 13, 7, tzinfo=timezone.utc),
            status="running",
            attempts=1,
        )
        db.add(task)
        db.commit()

        async def all_failed(*args, **kwargs):
            return {
                "sources_attempted": 2,
                "articles_saved": 0,
                "results": [
                    {"source": "A", "status": "failed"},
                    {"source": "B", "status": "failed"},
                ],
            }

        monkeypatch.setattr(scheduler, "run_ingestion", all_failed)
        with pytest.raises(RuntimeError, match="All attempted source collections failed"):
            asyncio.run(scheduler._run_task(db, task))
    finally:
        db.close()
        engine.dispose()


def test_partial_source_failure_does_not_discard_successful_retrievals():
    scheduler._require_ingestion_progress({
        "sources_attempted": 2,
        "results": [
            {"source": "A", "status": "success"},
            {"source": "B", "status": "failed"},
        ],
    })


def test_empty_source_selection_is_not_marked_as_successful_research():
    with pytest.raises(RuntimeError, match="no active sources"):
        scheduler._require_ingestion_progress({
            "sources_attempted": 0,
            "results": [],
        })
