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
