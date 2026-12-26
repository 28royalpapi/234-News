from datetime import datetime, timezone
from types import SimpleNamespace

from app import agent_runtime
from app.orchestration_models import BroadcastPublication


class _FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *_conditions):
        return self

    def all(self):
        return self.rows


class _FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def query(self, model):
        assert model is BroadcastPublication
        return _FakeQuery(self.rows)


def _publication(destination, status="published"):
    return SimpleNamespace(destination=destination, status=status)


def test_release_is_published_only_when_every_configured_destination_succeeds(monkeypatch):
    monkeypatch.setattr(agent_runtime, "youtube_oauth_configured", lambda: True)
    monkeypatch.setattr(
        agent_runtime, "configured_social_destinations", lambda: ["x", "facebook"]
    )
    release = SimpleNamespace(id="release-1", status="publishing", published_at=None)
    db = _FakeSession([
        _publication("website"),
        _publication("youtube"),
        _publication("x"),
        _publication("facebook"),
        # Instagram is not configured, so it is not a required destination.
    ])

    agent_runtime._sync_release_status(db, release)

    assert release.status == "published"
    assert release.published_at is not None


def test_release_remains_partial_when_one_configured_social_channel_has_not_published(monkeypatch):
    monkeypatch.setattr(agent_runtime, "youtube_oauth_configured", lambda: True)
    monkeypatch.setattr(
        agent_runtime, "configured_social_destinations", lambda: ["x", "facebook"]
    )
    release = SimpleNamespace(id="release-2", status="publishing", published_at=None)
    db = _FakeSession([
        _publication("website"),
        _publication("youtube"),
        _publication("x"),
        _publication("facebook", status="retrying"),
    ])

    agent_runtime._sync_release_status(db, release)

    assert release.status == "partial"
    assert release.published_at is not None


def test_unconfigured_youtube_is_not_a_blocker_when_other_required_destinations_succeed(monkeypatch):
    monkeypatch.setattr(agent_runtime, "youtube_oauth_configured", lambda: False)
    monkeypatch.setattr(agent_runtime, "configured_social_destinations", lambda: ["x"])
    release = SimpleNamespace(id="release-3", status="publishing", published_at=None)
    db = _FakeSession([
        _publication("website"),
        _publication("x"),
    ])

    agent_runtime._sync_release_status(db, release)

    assert release.status == "published"
