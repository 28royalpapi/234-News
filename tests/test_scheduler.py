from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import (
    Programme, ProgrammeSlot, ResearchDesk, ResearchTask,
    ResearchAssignment, ProgrammeOccurrence,
)
import app.services.scheduler as scheduler


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 13, 7, 59, tzinfo=tz or ZoneInfo("Africa/Lagos"))


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def test_scheduler_creates_monday_advance_jobs_and_theme_desk_assignments(monkeypatch):
    monkeypatch.setattr(scheduler, "datetime", FrozenDateTime)
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="daily-sector-watch", name="Daily Sector Watch",
            default_duration_minutes=30, theme_aware=True,
        )
        db.add(programme)
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30, active=True,
        )
        db.add(slot)
        for slug in ("energy-oil-gas", "electricity-infrastructure", "agriculture-environment"):
            db.add(ResearchDesk(slug=slug, name=slug, remit="test desk", keywords=[], scope=[]))
        db.commit()

        created = scheduler.sync_upcoming_occurrences(db, horizon_days=2)
        assert created == 1

        occurrence = db.query(ProgrammeOccurrence).one()
        tasks = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == occurrence.id
        ).all()
        by_stage = {task.stage: task for task in tasks}
        assert set(by_stage) == {
            "T_MINUS_24H", "T_MINUS_6H", "T_MINUS_2H",
            "T_MINUS_30M", "ON_AIR", "ON_AIR_UPDATE_010",
            "ON_AIR_UPDATE_020", "AFTER_BROADCAST",
        }
        assert as_utc(by_stage["T_MINUS_24H"].scheduled_at) == datetime(
            2026, 12, 13, 7, 0, tzinfo=timezone.utc
        )
        assert as_utc(by_stage["AFTER_BROADCAST"].scheduled_at) == datetime(
            2026, 12, 14, 7, 30, tzinfo=timezone.utc
        )
        assignments = db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrence.id
        ).all()
        assert {row.desk_slug for row in assignments} == {
            "energy-oil-gas", "electricity-infrastructure", "agriculture-environment"
        }

        assert scheduler.sync_upcoming_occurrences(db, horizon_days=2) == 0
        assert db.query(ProgrammeOccurrence).count() == 1
        assert db.query(ResearchTask).count() == 8
        assert as_utc(by_stage["ON_AIR_UPDATE_010"].scheduled_at) == datetime(
            2026, 12, 14, 7, 10, tzinfo=timezone.utc
        )
        assert as_utc(by_stage["ON_AIR_UPDATE_020"].scheduled_at) == datetime(
            2026, 12, 14, 7, 20, tzinfo=timezone.utc
        )
        assert db.query(ResearchAssignment).count() == 3
    finally:
        db.close()
        engine.dispose()



def test_scheduler_retry_policy_uses_bounded_exponential_backoff():
    from types import SimpleNamespace
    from datetime import datetime, timedelta, timezone

    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    first = SimpleNamespace(attempts=1, status="running", scheduled_at=None, completed_at=None)
    second = SimpleNamespace(attempts=2, status="running", scheduled_at=None, completed_at=None)
    third = SimpleNamespace(attempts=3, status="running", scheduled_at=None, completed_at=None)

    assert scheduler.apply_retry_policy(first, now) == "retry"
    assert first.status == "retry"
    assert first.scheduled_at == now + timedelta(minutes=2)

    assert scheduler.apply_retry_policy(second, now) == "retry"
    assert second.scheduled_at == now + timedelta(minutes=4)

    assert scheduler.apply_retry_policy(third, now) == "failed"
    assert third.status == "failed"
    assert third.completed_at == now



@pytest.mark.asyncio
async def test_scheduler_prepares_the_next_programme_while_current_one_is_on_air(monkeypatch):
    class OnAirDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 14, 8, 0, tzinfo=tz or ZoneInfo("Africa/Lagos"))

    monkeypatch.setattr(scheduler, "datetime", OnAirDateTime)
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="nigeria-morning-brief", name="Nigeria Morning Brief",
            default_duration_minutes=30, theme_aware=False,
        )
        desk = ResearchDesk(
            slug="nigerian-politics", name="Nigeria Politics Desk", remit="Nigeria news",
            keywords=["Nigeria"], scope=["Nigeria"], active=True,
        )
        db.add_all([programme, desk])
        db.flush()
        first = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(8, 0),
            duration_minutes=30, active=True,
        )
        second = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(9, 0),
            duration_minutes=30, active=True,
        )
        db.add_all([first, second])
        db.commit()

        assert scheduler.sync_upcoming_occurrences(db, horizon_days=2) == 2
        occurrences = db.query(ProgrammeOccurrence).order_by(
            ProgrammeOccurrence.start_at
        ).all()
        assert len(occurrences) == 2
        current_occurrence, next_occurrence = occurrences

        current_on_air = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == current_occurrence.id,
            ResearchTask.stage == "ON_AIR",
        ).one()
        next_t24 = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == next_occurrence.id,
            ResearchTask.stage == "T_MINUS_24H",
        ).one()
        now_utc = datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc)
        assert as_utc(current_on_air.scheduled_at) == now_utc
        assert as_utc(next_t24.scheduled_at) == datetime(
            2026, 12, 13, 8, 0, tzinfo=timezone.utc
        )
        assert current_on_air.status == next_t24.status == "queued"

        async def no_ingestion(db, limit_sources=6, source_ids=None, force=False):
            return {"sources_attempted": 0, "articles_saved": 0, "results": []}

        def no_triage(db, occurrence_id):
            return {"assignments_processed": 1, "findings": 0}

        async def no_briefs(db, occurrence_id):
            return {"enabled": False, "status": "not_configured", "briefs_processed": 0}

        monkeypatch.setattr(scheduler, "run_ingestion", no_ingestion)
        monkeypatch.setattr(scheduler, "process_occurrence_assignments", no_triage)
        monkeypatch.setattr(scheduler, "generate_occurrence_briefs", no_briefs)

        await scheduler._run_task(db, current_on_air)

        assert current_occurrence.status == "monitoring"
        assert current_on_air.status == "completed"
        assert next_t24.status == "queued"
        assert as_utc(next_t24.scheduled_at) <= now_utc
        assert db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == next_occurrence.id
        ).count() == 1
    finally:
        db.close()
        engine.dispose()



@pytest.mark.asyncio
async def test_due_programme_tasks_execute_concurrently_with_bounded_capacity():
    import asyncio

    from app.services.scheduler import run_due_tasks_concurrently

    active = 0
    max_active = 0
    completed = []

    async def processor(task_id):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.02)
        completed.append(task_id)
        active -= 1

    await run_due_tasks_concurrently(
        ["current-on-air", "next-programme-research", "third-programme-refresh", "fourth-task"],
        processor=processor,
        concurrency=3,
    )

    assert max_active == 3
    assert set(completed) == {
        "current-on-air", "next-programme-research",
        "third-programme-refresh", "fourth-task",
    }
    assert active == 0


@pytest.mark.asyncio
async def test_concurrent_task_runner_respects_capacity_one():
    import asyncio

    from app.services.scheduler import run_due_tasks_concurrently

    active = 0
    max_active = 0

    async def processor(_task_id):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.005)
        active -= 1

    await run_due_tasks_concurrently(
        ["one", "two", "three"], processor=processor, concurrency=1
    )
    assert max_active == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage", "expected_limit"),
    [
        ("T_MINUS_2H", 6),
        ("T_MINUS_30M", 6),
        ("ON_AIR", 6),
        ("ON_AIR_UPDATE_010", 6),
    ],
)
async def test_prebroadcast_and_onair_stages_force_bounded_source_refresh(
    monkeypatch, stage, expected_limit
):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    calls = []

    async def fake_ingestion(db, limit_sources=6, source_ids=None, force=False):
        calls.append({"limit_sources": limit_sources, "force": force})
        return {"sources_attempted": 0, "articles_saved": 0}

    async def fake_async(*args, **kwargs):
        return {"status": "mocked"}

    def fake_sync(*args, **kwargs):
        return {"status": "mocked"}

    try:
        programme = Programme(
            slug="nigeria-morning-brief", name="Nigeria Morning Brief",
            default_duration_minutes=30,
        )
        db.add(programme)
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0,
            start_time=time(8, 0), duration_minutes=30, active=True,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()
        task = ResearchTask(
            occurrence_id=occurrence.id,
            stage=stage,
            scheduled_at=datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc),
            status="running",
            attempts=1,
        )
        db.add(task)
        db.commit()

        monkeypatch.setattr(scheduler, "run_ingestion", fake_ingestion)
        monkeypatch.setattr(scheduler, "process_occurrence_assignments", fake_sync)
        monkeypatch.setattr(scheduler, "generate_occurrence_briefs", fake_async)
        monkeypatch.setattr(scheduler, "research_occurrence_visuals", fake_async)
        monkeypatch.setattr(scheduler, "generate_draft_rundown", fake_sync)
        monkeypatch.setattr(scheduler, "generate_rundown_narration", fake_async)

        await scheduler._run_task(db, task)

        assert calls == [{"limit_sources": expected_limit, "force": True}]
        assert task.status == "completed"
    finally:
        db.close()
        engine.dispose()
