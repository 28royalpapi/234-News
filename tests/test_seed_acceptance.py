from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.main import seed_database
from app.models import EditorialTheme, Programme, ProgrammeSlot, ResearchDesk, Source


def test_seed_creates_thirteen_daily_windows_seven_themes_twelve_desks_and_registry():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        seed_database(db)
        assert db.query(Programme).count() == 13
        assert db.query(ProgrammeSlot).count() == 13 * 7
        for weekday in range(7):
            assert db.query(ProgrammeSlot).filter(
                ProgrammeSlot.weekday == weekday,
                ProgrammeSlot.active.is_(True),
            ).count() == 13
        assert db.query(EditorialTheme).count() == 7
        assert db.query(ResearchDesk).count() == 12
        assert db.query(Source).count() == 25
        assert db.query(Source).filter(Source.active.is_(True)).count() == 24
        assert db.query(Source).filter(Source.name == "Wikimedia Commons").one().active is False
    finally:
        db.close()
        engine.dispose()
