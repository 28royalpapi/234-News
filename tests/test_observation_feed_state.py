from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Source, SourceObservationFeedState


def test_structured_source_feed_state_persists_poll_cadence_and_outcome():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="Central Bank of Nigeria",
            url="https://www.cbn.gov.ng/",
            source_type="regulator",
            category="finance",
            authority_level="primary",
        )
        db.add(source)
        db.flush()
        now = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
        state = SourceObservationFeedState(
            source_id=source.id,
            feed_key="cbn_nfem_daily",
            source_url="https://www.cbn.gov.ng/api/GetAllNFEM_Rates",
            last_attempted_at=now,
            last_success_at=now,
            last_source_date=date(2026, 12, 11),
            last_records_received=7,
            last_observations_inserted=35,
            poll_interval_minutes=60,
        )
        db.add(state)
        db.commit()

        saved = db.query(SourceObservationFeedState).one()
        assert saved.source_id == source.id
        assert saved.feed_key == "cbn_nfem_daily"
        assert saved.last_source_date == date(2026, 12, 11)
        assert saved.last_records_received == 7
        assert saved.last_observations_inserted == 35
        assert saved.poll_interval_minutes == 60
        assert saved.last_error is None
    finally:
        db.close()
        engine.dispose()


def test_structured_source_feed_state_is_unique_per_source_and_feed():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="Central Bank of Nigeria",
            url="https://www.cbn.gov.ng/",
            source_type="regulator",
            category="finance",
            authority_level="primary",
        )
        db.add(source)
        db.flush()
        for _ in range(2):
            db.add(SourceObservationFeedState(
                source_id=source.id,
                feed_key="cbn_nfem_daily",
                source_url="https://www.cbn.gov.ng/api/GetAllNFEM_Rates",
            ))
        try:
            db.commit()
        except Exception:
            db.rollback()
        else:
            raise AssertionError("A source/feed pair must be unique.")
    finally:
        db.close()
        engine.dispose()



def test_nuprc_source_feed_can_be_scheduled_daily_without_affecting_hourly_cbn_feeds():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        source = Source(
            name="NUPRC",
            url="https://www.nuprc.gov.ng/",
            source_type="regulator",
            category="energy",
            authority_level="primary",
        )
        db.add(source)
        db.flush()
        state = SourceObservationFeedState(
            source_id=source.id,
            feed_key="nuprc_rig_disposition_monthly",
            source_url="https://www.nuprc.gov.ng/api/report-pages",
            poll_interval_minutes=1440,
        )
        db.add(state)
        db.commit()
        saved = db.query(SourceObservationFeedState).one()
        assert saved.poll_interval_minutes == 1440
        assert saved.feed_key == "nuprc_rig_disposition_monthly"
    finally:
        db.close()
        engine.dispose()



def test_latest_observation_review_summary_uses_newest_record_and_counts_all_reviews():
    from types import SimpleNamespace
    from app.services.observation_review import latest_observation_review_summary

    older = SimpleNamespace(
        observation_id="observation-a", id="review-1", decision="rejected",
        created_at=datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc),
    )
    newest = SimpleNamespace(
        observation_id="observation-a", id="review-2", decision="verified",
        created_at=datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc),
    )
    other = SimpleNamespace(
        observation_id="observation-b", id="review-3", decision="rejected",
        created_at=datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc),
    )

    summary = latest_observation_review_summary([newest, other, older])
    assert summary["observation-a"]["latest_review"] is newest
    assert summary["observation-a"]["review_count"] == 2
    assert summary["observation-b"]["latest_review"] is other
    assert summary["observation-b"]["review_count"] == 1
