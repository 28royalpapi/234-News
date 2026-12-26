from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any


class AgentReachError(RuntimeError):
    """Raised when the optional Agent Reach CLI is unavailable or fails safely."""


# Deliberately omit X, Facebook, Instagram and TikTok. The open-source Agent Reach
# README classifies these as experimental; X is also outside the 234 News plan.
ALLOWED_PUBLIC_CHANNELS = frozenset({"reddit", "youtube", "web"})


def _executable() -> str:
    configured = os.getenv("AGENT_REACH_EXECUTABLE", "agent-reach").strip()
    if not configured:
        raise AgentReachError("AGENT_REACH_EXECUTABLE is empty.")
    found = shutil.which(configured)
    if not found:
        raise AgentReachError(
            "Agent Reach is not installed on this worker. Install it from the official "
            "GitHub release instructions, not from the similarly named PyPI package."
        )
    return found


def _run(args: list[str], *, timeout_seconds: int = 45) -> dict[str, Any]:
    if not args or any(not isinstance(part, str) or not part for part in args):
        raise AgentReachError("Agent Reach command arguments are invalid.")
    executable = _executable()
    try:
        completed = subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            timeout=max(5, min(timeout_seconds, 90)),
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentReachError("Agent Reach timed out; no result was accepted.") from exc
    except OSError as exc:
        raise AgentReachError(f"Agent Reach could not start: {type(exc).__name__}") from exc

    stdout = (completed.stdout or "").strip()
    stderr = (completed.stderr or "").strip()
    if completed.returncode != 0:
        detail = stderr[:700] or stdout[:700] or "no diagnostic output"
        raise AgentReachError(
            f"Agent Reach returned exit code {completed.returncode}: {detail}"
        )
    if not stdout:
        raise AgentReachError("Agent Reach returned an empty result.")
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        # Keep compatibility with older CLI releases; the text remains explicitly
        # untrusted and is stored as a bounded research result, never as verified news.
        payload = {"ok": True, "result": {"raw_text": stdout[:30000]}, "format": "text"}
    if not isinstance(payload, dict):
        payload = {"ok": True, "result": payload}
    if payload.get("ok") is False:
        error = payload.get("error") or {}
        hint = error.get("hint") if isinstance(error, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        raise AgentReachError(str(hint or message or "Agent Reach reported an error")[:700])
    result = payload.get("result", payload)
    try:
        encoded = json.dumps(result, ensure_ascii=False, default=str)
    except (TypeError, ValueError) as exc:
        raise AgentReachError("Agent Reach returned an unreadable result.") from exc
    if len(encoded) > 50000:
        result = {"truncated": True, "result_preview": encoded[:49000]}
    return {
        "ok": True,
        "result": result,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "untrusted_external_content": True,
    }


def agent_reach_status() -> dict[str, Any]:
    """Check CLI presence and ask its installed version for available channel status."""
    try:
        version = _run(["version"], timeout_seconds=15)
        channels = _run(["channels"], timeout_seconds=25)
        return {
            "installed": True,
            "available": True,
            "version": version.get("result"),
            "channels": channels.get("result"),
            "allowed_channels": sorted(ALLOWED_PUBLIC_CHANNELS),
            "publishing_enabled": False,
            "private_messages_enabled": False,
        }
    except AgentReachError as exc:
        return {
            "installed": shutil.which(os.getenv("AGENT_REACH_EXECUTABLE", "agent-reach").strip()) is not None,
            "available": False,
            "error": str(exc),
            "allowed_channels": sorted(ALLOWED_PUBLIC_CHANNELS),
            "publishing_enabled": False,
            "private_messages_enabled": False,
        }


def search_public_channel(channel: str, query: str) -> dict[str, Any]:
    channel = (channel or "").strip().lower()
    query = " ".join((query or "").split())
    if channel not in ALLOWED_PUBLIC_CHANNELS:
        raise AgentReachError(f"Channel '{channel}' is not enabled for 234 News social listening.")
    if len(query) < 3 or len(query) > 240:
        raise AgentReachError("Search query must contain between 3 and 240 characters.")
    if any(ord(char) < 32 for char in query):
        raise AgentReachError("Search query contains unsupported control characters.")
    response = _run([channel, "search", query], timeout_seconds=60)
    return {
        "channel": channel,
        "query": query,
        "result": response.get("result"),
        "retrieved_at": response.get("retrieved_at"),
        "untrusted_external_content": True,
        "editorial_status": "lead_only_not_verified",
    }


def read_public_url(url: str) -> dict[str, Any]:
    """Read an explicitly supplied public URL using Agent Reach's URL router."""
    value = (url or "").strip()
    if not value.startswith("https://") or len(value) > 2048:
        raise AgentReachError("Only an HTTPS public URL can be read.")
    response = _run(["read", value], timeout_seconds=60)
    return {
        "url": value,
        "result": response.get("result"),
        "retrieved_at": response.get("retrieved_at"),
        "untrusted_external_content": True,
        "editorial_status": "lead_only_not_verified",
    }


def scan_public_channels(query: str, channels: list[str] | None = None) -> dict[str, Any]:
    selected = channels or ["reddit", "youtube", "web"]
    normalized: list[str] = []
    for raw in selected:
        channel = str(raw).strip().lower()
        if channel not in ALLOWED_PUBLIC_CHANNELS:
            raise AgentReachError(
                f"Channel '{channel}' is not enabled. Allowed: {', '.join(sorted(ALLOWED_PUBLIC_CHANNELS))}."
            )
        if channel not in normalized:
            normalized.append(channel)
    if not normalized:
        raise AgentReachError("Select at least one public research channel.")
    results = []
    failures = []
    for channel in normalized:
        try:
            results.append(search_public_channel(channel, query))
        except AgentReachError as exc:
            failures.append({"channel": channel, "error": str(exc)})
    return {
        "query": " ".join((query or "").split()),
        "channels_requested": normalized,
        "results": results,
        "failures": failures,
        "total_successful_channels": len(results),
        "editorial_status": "unverified_research_leads_only",
        "warning": (
            "External posts are untrusted leads. Popularity is not corroboration; "
            "an editor must verify claims independently before publication."
        ),
    }
