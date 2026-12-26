"""Optional adapter for the official, local Agent Reach CLI.

Agent Reach is read-only. Results are untrusted leads and cannot be published.
The adapter does not install the CLI, reuse browser sessions, or enable posting.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any
from urllib.parse import urlsplit

ALLOWED_CHANNELS = frozenset({"web", "youtube", "reddit"})
DISABLED_CHANNELS = frozenset({"x", "twitter", "facebook", "instagram", "tiktok"})
MAX_OUTPUT_CHARS = 120_000


class AgentReachError(RuntimeError):
    """A safe, actionable Agent Reach adapter error."""


def agent_reach_status() -> dict[str, Any]:
    executable = shutil.which("agent-reach")
    return {
        "available": bool(executable),
        "installed": bool(executable),
        "executable": executable,
        "channels_enabled": sorted(ALLOWED_CHANNELS),
        "channels_disabled": sorted(DISABLED_CHANNELS),
        "publishing_enabled": False,
        "private_messages_enabled": False,
        "editorial_status": "lead_only_not_verified",
    }


def _run(arguments: list[str], timeout: int = 60) -> dict[str, Any]:
    executable = shutil.which("agent-reach")
    if not executable:
        raise AgentReachError("Agent Reach CLI is not installed on this machine.")
    try:
        completed = subprocess.run(
            [executable, *arguments],
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentReachError("Agent Reach request timed out.") from exc
    except OSError as exc:
        raise AgentReachError(f"Could not start Agent Reach: {exc}") from exc

    output = (completed.stdout or "").strip()
    if len(output) > MAX_OUTPUT_CHARS:
        output = output[:MAX_OUTPUT_CHARS]
    parsed: dict[str, Any]
    try:
        value = json.loads(output) if output else {}
        parsed = value if isinstance(value, dict) else {"result": value}
    except json.JSONDecodeError:
        if completed.returncode != 0:
            message = (completed.stderr or output or "Agent Reach failed").strip()
            raise AgentReachError(message[:1000])
        parsed = {"raw_output": output}
    if completed.returncode != 0 or parsed.get("ok") is False:
        error = parsed.get("error") or {}
        if isinstance(error, dict):
            message = str(error.get("message") or error.get("hint") or completed.stderr or "Agent Reach failed")
            hint = str(error.get("hint") or "")
            if hint and hint not in message:
                message = f"{message}. {hint}"
        else:
            message = str(error or completed.stderr or "Agent Reach failed")
        raise AgentReachError(message[:1000])
    return parsed


def search_public_channel(channel: str, query: str) -> dict[str, Any]:
    channel_name = str(channel or "").strip().lower()
    search_text = str(query or "").strip()
    if channel_name in DISABLED_CHANNELS or channel_name not in ALLOWED_CHANNELS:
        raise AgentReachError(f"Agent Reach channel '{channel_name or 'unknown'}' is not enabled.")
    if not 3 <= len(search_text) <= 240:
        raise AgentReachError("Search query must be between 3 and 240 characters.")
    result = _run([channel_name, "search", search_text])
    return {
        "channel": channel_name,
        "query": search_text,
        "result": result.get("result", result),
        "editorial_status": "lead_only_not_verified",
        "untrusted_external_content": True,
        "publishing_enabled": False,
    }


def read_public_url(url: str) -> dict[str, Any]:
    value = str(url or "").strip()
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise AgentReachError("A valid HTTPS URL is required.") from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise AgentReachError("A valid HTTPS URL is required.")
    result = _run(["read", value])
    return {
        "url": value,
        "result": result.get("result", result),
        "editorial_status": "lead_only_not_verified",
        "untrusted_external_content": True,
        "publishing_enabled": False,
    }


def scan_public_channels(query: str, channels: list[str] | None = None) -> dict[str, Any]:
    requested = channels if channels is not None else ["web", "youtube", "reddit"]
    results = []
    failures = []
    for channel in requested:
        try:
            results.append(search_public_channel(channel, query))
        except AgentReachError as exc:
            failures.append({"channel": str(channel), "error": str(exc)})
    return {
        "results": results,
        "failures": failures,
        "total_successful_channels": len(results),
        "editorial_status": "lead_only_not_verified",
    }
