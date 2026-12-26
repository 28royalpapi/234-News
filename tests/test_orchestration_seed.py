from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.orchestration_models import AgentJob, NewsroomAgent
from app.orchestration_seed import AGENTS, refresh_agent_availability, seed_agent_registry


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    NewsroomAgent.__table__.create(engine)
    AgentJob.__table__.create(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_seeded_agent_registry_does_not_claim_workers_are_running(db):
    created = seed_agent_registry(db)

    rows = db.query(NewsroomAgent).all()
    assert created == len(AGENTS)
    assert len(rows) == len(AGENTS)
    assert all(row.available is False for row in rows)


def test_seed_recomputes_availability_from_only_unexpired_running_leases(db):
    seed_agent_registry(db)
    now = datetime.now(timezone.utc)

    db.add_all([
        AgentJob(
            agent_slug="web-publisher",
            job_type="publish_release_website",
            idempotency_key="live-web-publish",
            status="running",
            lease_expires_at=now + timedelta(minutes=10),
        ),
        AgentJob(
            agent_slug="youtube-publisher",
            job_type="publish_release_youtube",
            idempotency_key="expired-youtube-publish",
            status="running",
            lease_expires_at=now - timedelta(minutes=1),
        ),
    ])
    # Deliberately restore stale flags to simulate the values left by the old seed.
    for agent in db.query(NewsroomAgent).all():
        agent.available = True
    db.commit()

    seed_agent_registry(db)

    availability = {
        row.slug: row.available
        for row in db.query(NewsroomAgent).all()
    }
    assert availability["web-publisher"] is True
    assert availability["youtube-publisher"] is False
    assert sum(availability.values()) == 1



def test_availability_refresh_reconciles_only_the_requested_agents(db):
    seed_agent_registry(db)
    now = datetime.now(timezone.utc)
    db.add_all([
        AgentJob(
            agent_slug="web-publisher",
            job_type="publish_release_website",
            idempotency_key="active-web-job",
            status="running",
            lease_expires_at=now + timedelta(minutes=5),
        ),
        AgentJob(
            agent_slug="youtube-publisher",
            job_type="publish_release_youtube",
            idempotency_key="expired-youtube-job",
            status="running",
            lease_expires_at=now - timedelta(minutes=2),
        ),
    ])
    db.commit()

    # An unrelated agent keeps its state; the two touched agents are reconciled.
    desk = db.query(NewsroomAgent).filter_by(slug="desk-research").one()
    desk.available = True
    db.commit()

    refresh_agent_availability(
        db,
        {"web-publisher", "youtube-publisher"},
        now=now,
    )

    state = {row.slug: row.available for row in db.query(NewsroomAgent).all()}
    assert state["web-publisher"] is True
    assert state["youtube-publisher"] is False
    assert state["desk-research"] is True


def test_registry_includes_director_social_intelligence_and_community_feedback(db):
    seed_agent_registry(db)
    agents = {row.slug: row for row in db.query(NewsroomAgent).all()}

    assert {"newsroom-director", "social-intelligence", "community-feedback"} <= set(agents)
    assert agents["newsroom-director"].department == "Newsroom leadership"
    assert "editorial_decision" in agents["newsroom-director"].mandatory_human_gates
    assert "prepare_provenance_brief" in agents["social-intelligence"].autonomy_scope
    assert "publish" not in " ".join(agents["social-intelligence"].autonomy_scope)
    assert "correction_decision" in agents["community-feedback"].mandatory_human_gates
