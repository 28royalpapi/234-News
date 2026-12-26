import json
import subprocess

import pytest

from app.services import social_intelligence as social


def test_social_intelligence_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SOCIAL_INTELLIGENCE_ENABLED", raising=False)
    monkeypatch.setattr(social.shutil, "which", lambda _name: None)

    result = social.social_intelligence_readiness()

    assert result["enabled"] is False
    assert result["configured"] is False
    assert result["read_only"] is True
    assert result["posting_allowed"] is False
    assert len(result["targets"]) == 9


def test_agent_reach_cli_calls_are_allow_listed_and_do_not_use_a_shell(monkeypatch):
    monkeypatch.setattr(social.shutil, "which", lambda _name: "/usr/local/bin/agent-reach")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "schema_version": 1, "ok": True, "items": [{"url": "https://example.com/post"}]
            }),
            stderr="",
        )

    monkeypatch.setattr(social.subprocess, "run", fake_run)

    items = social._call_agent_reach("twitter", "tweets", "ARISEtv", 10, 20)

    assert captured["command"] == [
        "/usr/local/bin/agent-reach", "twitter", "tweets", "ARISEtv", "--limit", "10"
    ]
    assert captured["kwargs"].get("shell", False) is False
    assert items[0]["url"] == "https://example.com/post"

    with pytest.raises(social.SocialIntelligenceUnavailable, match="not allow-listed"):
        social._call_agent_reach("twitter", "post", "ARISEtv", 10, 20)


def test_social_digest_summarises_public_patterns_without_copying_posts(monkeypatch):
    monkeypatch.setenv("SOCIAL_INTELLIGENCE_ENABLED", "true")
    monkeypatch.setattr(social.shutil, "which", lambda _name: "/usr/local/bin/agent-reach")

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "schema_version": 1, "ok": True,
                "items": [{
                    "author": "ARISEtv",
                    "url": "https://example.com/approved-public-post",
                    "published_at": "2026-12-25T16:00:00Z",
                    "text": "Breaking: Exclusive interview with the governor on security policy?",
                    "raw": {"is_video": True, "view_count": 800, "like_count": 30, "reply_count": 4},
                }],
            }),
            stderr="",
        )

    monkeypatch.setattr(social.subprocess, "run", fake_run)

    result = social.collect_social_observations(lookback_hours=48, limit_per_account=6)

    assert result["mode"] == "read_only"
    assert result["posting_performed"] is False
    assert result["copied_post_text"] is False
    assert result["source_references"]
    assert all("text" not in ref and "raw" not in ref for ref in result["source_references"])
    arise_x = next(x for x in result["outlet_summaries"] if x["outlet"] == "ARISE News" and x["platform"] == "twitter")
    assert arise_x["samples"] == 1
    assert arise_x["topic_mix"]["security"] == 1
    assert arise_x["format_mix"]["video"] == 1
    assert arise_x["presentation_patterns"]["breaking_label"] == 1
    assert arise_x["reference_account"] == "https://x.com/ARISEtv"


def test_social_digest_does_not_attempt_login_or_auto_post(monkeypatch):
    monkeypatch.setenv("SOCIAL_INTELLIGENCE_ENABLED", "false")
    monkeypatch.setattr(social.shutil, "which", lambda _name: "/usr/local/bin/agent-reach")
    called = False

    def fake_run(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("A disabled read-only monitor must not invoke the CLI")

    monkeypatch.setattr(social.subprocess, "run", fake_run)
    with pytest.raises(social.SocialIntelligenceUnavailable, match="disabled"):
        social.collect_social_observations()
    assert called is False



def test_social_digest_skips_undated_stale_and_future_posts(monkeypatch):
    from datetime import datetime, timedelta, timezone

    monkeypatch.setenv("SOCIAL_INTELLIGENCE_ENABLED", "true")
    monkeypatch.setattr(social.shutil, "which", lambda _name: "/usr/local/bin/agent-reach")
    now = datetime.now(timezone.utc)
    fresh = {
        "author": "ARISEtv",
        "url": "https://example.com/fresh",
        "published_at": now.isoformat(),
        "text": "Fresh verified reporting on security policy",
    }
    undated = {
        "author": "ARISEtv",
        "url": "https://example.com/undated",
        "text": "Undated post about security policy",
    }
    stale = {
        "author": "ARISEtv",
        "url": "https://example.com/stale",
        "published_at": (now - timedelta(days=10)).isoformat(),
        "text": "Old post about security policy",
    }
    future = {
        "author": "ARISEtv",
        "url": "https://example.com/future",
        "published_at": (now + timedelta(hours=2)).isoformat(),
        "text": "Future post about security policy",
    }

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({"schema_version": 1, "ok": True, "items": [fresh, undated, stale, future]}),
            stderr="",
        )

    monkeypatch.setattr(social.subprocess, "run", fake_run)
    result = social.collect_social_observations(lookback_hours=48, limit_per_account=6)
    arise_x = next(x for x in result["outlet_summaries"] if x["outlet"] == "ARISE News" and x["platform"] == "twitter")
    assert arise_x["samples"] == 1
    assert arise_x["undated_skipped"] == 1
    assert arise_x["out_of_window_skipped"] == 2
