from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.public_api import _live_gate, _status_active
from app.services import verification


def test_live_status_expires_without_a_fresh_recheck():
    now = datetime.now(timezone.utc)
    active = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=4),
        expires_at=now + timedelta(minutes=1),
    )
    assert _status_active(active, now)

    expired = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=6),
        expires_at=now - timedelta(minutes=1),
    )
    assert not _status_active(expired, now)


def test_live_status_requires_a_recheck_within_five_minutes():
    now = datetime.now(timezone.utc)
    stale = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=5, seconds=1),
        expires_at=now + timedelta(seconds=30),
    )
    assert not _status_active(stale, now)


def test_live_gate_accepts_event_start_supplied_by_the_editor(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "app.public_api._fresh_evidence",
        lambda _db, _story, _now: ([{"url": "https://source.example/live"}], True, set()),
    )
    story = SimpleNamespace(
        editorial_status="approved",
        verification_status="confirmed_by_primary_evidence",
        event_at=None,
    )
    allowed, evidence, reason = _live_gate(
        None,
        story,
        now,
        evidence_url="https://source.example/live",
        event_started_at=now - timedelta(minutes=2),
    )
    assert allowed
    assert evidence
    assert not reason


def test_live_gate_rejects_unapproved_story_even_when_fresh_evidence_exists(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "app.public_api._fresh_evidence",
        lambda _db, _story, _now: ([{"url": "https://source.example/live"}], True, set()),
    )
    story = SimpleNamespace(
        editorial_status="needs_review",
        verification_status="confirmed_by_primary_evidence",
        event_at=now,
    )
    allowed, evidence, reason = _live_gate(
        None,
        story,
        now,
        evidence_url="https://source.example/live",
    )
    assert not allowed
    assert not evidence
    assert "editor" in reason.lower()
