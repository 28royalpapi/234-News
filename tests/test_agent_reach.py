import json
import subprocess

import pytest

from app.services import agent_reach


def test_search_uses_only_approved_public_channels(monkeypatch):
    commands = []
    monkeypatch.setattr(agent_reach.shutil, "which", lambda _name: "/usr/bin/agent-reach")

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({"ok": True, "result": {"items": [{"title": "Public report"}]}}),
            stderr="",
        )

    monkeypatch.setattr(agent_reach.subprocess, "run", fake_run)
    result = agent_reach.search_public_channel("reddit", "Nigeria fuel price update")

    assert commands[0][0] == [
        "/usr/bin/agent-reach", "reddit", "search", "Nigeria fuel price update"
    ]
    assert commands[0][1]["shell"] is False
    assert result["editorial_status"] == "lead_only_not_verified"
    assert result["untrusted_external_content"] is True


@pytest.mark.parametrize("channel", ["x", "twitter", "facebook", "instagram", "tiktok"])
def test_experimental_or_excluded_channels_are_not_enabled(channel):
    with pytest.raises(agent_reach.AgentReachError, match="not enabled"):
        agent_reach.search_public_channel(channel, "Nigeria news update")


def test_search_rejects_short_and_oversized_queries():
    with pytest.raises(agent_reach.AgentReachError, match="between 3 and 240"):
        agent_reach.search_public_channel("reddit", "no")
    with pytest.raises(agent_reach.AgentReachError, match="between 3 and 240"):
        agent_reach.search_public_channel("youtube", "x" * 241)


def test_missing_agent_reach_cli_returns_safe_status(monkeypatch):
    monkeypatch.setattr(agent_reach.shutil, "which", lambda _name: None)
    status = agent_reach.agent_reach_status()
    assert status["available"] is False
    assert status["installed"] is False
    assert status["publishing_enabled"] is False
    assert status["private_messages_enabled"] is False


def test_cli_timeout_is_reported_without_shell_execution(monkeypatch):
    monkeypatch.setattr(agent_reach.shutil, "which", lambda _name: "/usr/bin/agent-reach")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("agent-reach", timeout=60)

    monkeypatch.setattr(agent_reach.subprocess, "run", timeout)
    with pytest.raises(agent_reach.AgentReachError, match="timed out"):
        agent_reach.search_public_channel("web", "Nigeria budget update")


def test_json_errors_are_reported_as_actionable_adapter_errors(monkeypatch):
    monkeypatch.setattr(agent_reach.shutil, "which", lambda _name: "/usr/bin/agent-reach")

    def error(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({
                "ok": False, "error": {"message": "Login expired", "hint": "Please sign in"}
            }), stderr=""
        )

    monkeypatch.setattr(agent_reach.subprocess, "run", error)
    with pytest.raises(agent_reach.AgentReachError, match="Please sign in"):
        agent_reach.search_public_channel("reddit", "Nigeria election policy")


def test_scan_continues_after_one_channel_failure(monkeypatch):
    def search(channel, query):
        if channel == "reddit":
            raise agent_reach.AgentReachError("Reddit session unavailable")
        return {
            "channel": channel, "query": query,
            "result": {"posts": []}, "editorial_status": "lead_only_not_verified",
        }

    monkeypatch.setattr(agent_reach, "search_public_channel", search)
    result = agent_reach.scan_public_channels("Nigeria energy policy", ["reddit", "youtube"])
    assert result["total_successful_channels"] == 1
    assert result["failures"][0]["channel"] == "reddit"
    assert result["results"][0]["channel"] == "youtube"


def test_read_public_url_requires_https():
    with pytest.raises(agent_reach.AgentReachError, match="HTTPS"):
        agent_reach.read_public_url("http://example.com/story")


def test_agent_reach_success_status_is_available(monkeypatch):
    monkeypatch.setattr(agent_reach.shutil, "which", lambda _name: "/usr/bin/agent-reach")
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"ok": True, "result": {"channels": []}}), stderr=""
        )

    monkeypatch.setattr(agent_reach.subprocess, "run", fake_run)
    status = agent_reach.agent_reach_status()

    assert calls == [
        ["/usr/bin/agent-reach", "version"],
        ["/usr/bin/agent-reach", "channels"],
    ]
    assert status["installed"] is True
    assert status["available"] is True
    assert status["publishing_enabled"] is False
    assert status["private_messages_enabled"] is False
