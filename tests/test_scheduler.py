from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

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



def test_scheduler_prepares_the_next_programme_independently_while_first_is_on_air(monkeypatch):
    monkeypatch.setattr(scheduler, "datetime", FrozenDateTime)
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
        first_task = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == occurrences[0].id,
            ResearchTask.stage == "T_MINUS_24H",
        ).one()
        next_task = db.query(ResearchTask).filter(
            ResearchTask.occurrence_id == occurrences[1].id,
            ResearchTask.stage == "T_MINUS_24H",
        ).one()
        assert first_task.id != next_task.id
        assert as_utc(first_task.scheduled_at) == datetime(
            2026, 12, 13, 7, 0, tzinfo=timezone.utc
        )
        assert as_utc(next_task.scheduled_at) == datetime(
            2026, 12, 13, 8, 0, tzinfo=timezone.utc
        )
        assert first_task.status == next_task.status == "queued"
        assert db.query(ResearchAssignment).filter(
            ResearchAssignment.occurrence_id == occurrences[1].id
        ).count() == 1
    finally:
        db.close()
        engine.dispose()



def test_stale_running_tasks_are_recovered_with_bounded_retry_policy():
    from datetime import datetime, timedelta, timezone

    from app.models import Programme, ProgrammeSlot, ProgrammeOccurrence

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        programme = Programme(
            slug="nigeria-morning-brief", name="Morning Brief",
            default_duration_minutes=30, theme_aware=False,
        )
        db.add(programme)
        db.flush()
        slot = ProgrammeSlot(
            programme_id=programme.id, weekday=0, start_time=time(6, 30),
            duration_minutes=30, active=True,
        )
        db.add(slot)
        db.flush()
        occurrence = ProgrammeOccurrence(
            slot_id=slot.id,
            start_at=datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc),
            end_at=datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc),
        )
        db.add(occurrence)
        db.flush()
        now = datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc)
        task = ResearchTask(
            occurrence_id=occurrence.id,
            stage="T_MINUS_2H",
            scheduled_at=now - timedelta(hours=2),
            status="running",
            attempts=1,
            started_at=now - timedelta(minutes=20),
        )
        db.add(task)
        db.commit()

        assert scheduler.reclaim_stale_running_tasks(db, now) == 1
        assert task.status == "retry"
        assert task.scheduled_at == now + timedelta(minutes=2)
        assert "Recovered after the worker stopped" in task.last_error
    finally:
        db.close()
        engine.dispose()
