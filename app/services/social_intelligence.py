from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo


WAT = ZoneInfo("Africa/Lagos")
SOCIAL_MONITOR_TARGETS = (
    {"outlet": "NTA Network", "platform": "twitter", "action": "tweets", "account": "NTANewsNow", "profile_url": "https://x.com/NTANewsNow"},
    {"outlet": "NTA News24", "platform": "twitter", "action": "tweets", "account": "NTA_NEWS24", "profile_url": "https://x.com/NTA_NEWS24"},
    {"outlet": "ARISE News", "platform": "twitter", "action": "tweets", "account": "ARISEtv", "profile_url": "https://x.com/ARISEtv"},
    {"outlet": "NTA News24", "platform": "instagram", "action": "posts", "account": "nta.news24", "profile_url": "https://www.instagram.com/nta.news24/"},
    {"outlet": "ARISE News", "platform": "instagram", "action": "posts", "account": "arisenewsofficial", "profile_url": "https://www.instagram.com/arisenewsofficial/"},
    {"outlet": "ARISE News", "platform": "youtube", "action": "search", "account": "ARISE News", "profile_url": "https://www.youtube.com/@AriseNewsChannel"},
    {"outlet": "NTA News24", "platform": "youtube", "action": "search", "account": "NTA News24", "profile_url": "https://www.youtube.com/@NTANEWS24HUB2"},
    {"outlet": "ARISE News", "platform": "facebook", "action": "search", "account": "ARISE News", "profile_url": "https://www.facebook.com/AriseTVNews/"},
    {"outlet": "NTA News24", "platform": "facebook", "action": "search", "account": "NTA News24", "profile_url": "https://www.facebook.com/Ntanews24hub/"},
)
TOPIC_RULES = {
    "politics": ("president", "minister", "governor", "senate", "assembly", "election", "party", "government", "policy"),
    "security": ("security", "police", "army", "military", "kidnap", "attack", "terror", "bandit", "rescue", "crime"),
    "economy": ("economy", "naira", "inflation", "budget", "cbn", "jobs", "business", "market", "investment"),
    "health": ("health", "hospital", "doctor", "clinic", "disease", "vaccin", "medical"),
    "education": ("school", "university", "student", "education", "teacher", "exam"),
    "sports": ("football", "super eagles", "sports", "league", "goal", "match", "athlete"),
    "technology": ("technology", "tech", "ai ", "artificial intelligence", "cyber", "digital", "startup"),
    "international": ("united nations", "un ", "international", "foreign", "world", "africa", "global"),
    "climate": ("flood", "weather", "climate", "rainfall", "heatwave", "environment"),
}
HOOK_RULES = {
    "breaking_label": ("breaking", "just in", "developing"),
    "live_label": ("live", "watch live", "on air"),
    "question": ("?",),
    "interview": ("interview", "exclusive", "speaks to", "conversation with"),
    "explainer": ("explainer", "what you need to know", "here is what"),
    "quote_led": ('"', "said:", "says:"),
}


class SocialIntelligenceUnavailable(RuntimeError):
    """Optional read-only social observation service is not ready."""


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def social_intelligence_readiness() -> dict[str, Any]:
    enabled = _env_bool("SOCIAL_INTELLIGENCE_ENABLED", False)
    cli = os.getenv("AGENT_REACH_CLI", "agent-reach").strip() or "agent-reach"
    executable = shutil.which(cli)
    return {
        "enabled": enabled,
        "cli_found": bool(executable),
        "cli_path": executable,
        "read_only": True,
        "posting_allowed": False,
        "configured": bool(enabled and executable),
        "targets": [
            {
                "outlet": item["outlet"],
                "platform": item["platform"],
                "account": item["account"],
                "profile_url": item["profile_url"],
                "mode": "read_only_observation",
                "experimental": item["platform"] in {"twitter", "facebook", "instagram"},
            }
            for item in SOCIAL_MONITOR_TARGETS
        ],
        "note": "Agent Reach is an optional read-only monitor. Its Twitter, Facebook and Instagram channels are experimental and may require a dedicated, user-authorised browser login.",
    }


def _call_agent_reach(channel: str, action: str, account: str, limit: int, timeout: int) -> list[dict[str, Any]]:
    allowed = {
        ("twitter", "tweets"),
        ("instagram", "posts"),
        ("facebook", "search"),
        ("youtube", "search"),
    }
    if (channel, action) not in allowed:
        raise SocialIntelligenceUnavailable("This Agent Reach channel/action is not allow-listed.")
    cli = os.getenv("AGENT_REACH_CLI", "agent-reach").strip() or "agent-reach"
    executable = shutil.which(cli)
    if not executable:
        raise SocialIntelligenceUnavailable("Agent Reach is not installed on the newsroom worker.")
    if action == "search":
        args = [account, "--limit", str(max(1, min(limit, 30)))]
    else:
        args = [account, "--limit", str(max(1, min(limit, 30)))]
    try:
        result = subprocess.run(
            [executable, channel, action, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(10, min(timeout, 180)),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SocialIntelligenceUnavailable(f"Agent Reach {channel} request timed out.") from exc
    except OSError as exc:
        raise SocialIntelligenceUnavailable(f"Agent Reach {channel} could not be started: {type(exc).__name__}") from exc

    try:
        payload = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise SocialIntelligenceUnavailable(f"Agent Reach {channel} returned invalid JSON (exit {result.returncode}).") from exc
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        error = payload.get("error") if isinstance(payload, dict) else {}
        code = error.get("code", "UPSTREAM_ERROR") if isinstance(error, dict) else "UPSTREAM_ERROR"
        raise SocialIntelligenceUnavailable(f"Agent Reach {channel} returned {code}.")
    items = payload.get("items")
    if not isinstance(items, list):
        raise SocialIntelligenceUnavailable(f"Agent Reach {channel} returned no item list.")
    return [x for x in items if isinstance(x, dict)]


def _text(item: dict[str, Any]) -> str:
    return " ".join(str(item.get("text") or item.get("title") or "").split()).lower()


def _topics(text: str) -> list[str]:
    return [
        topic for topic, words in TOPIC_RULES.items()
        if any(word in text for word in words)
    ] or ["general"]


def _hooks(text: str) -> list[str]:
    return [
        hook for hook, markers in HOOK_RULES.items()
        if any(marker in text for marker in markers)
    ]


def _published_at(item: dict[str, Any]) -> datetime | None:
    raw = item.get("published_at") or (item.get("raw") or {}).get("published_at")
    if not raw:
        return None
    try:
        value = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _format(item: dict[str, Any], text: str) -> str:
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    if raw.get("is_video") or raw.get("video") or raw.get("duration"):
        return "video"
    if raw.get("thumbnail") or raw.get("image") or raw.get("images"):
        return "image"
    if item.get("url") and any(host in str(item["url"]).lower() for host in ("http://", "https://")):
        return "link"
    return "text"


def _engagement(item: dict[str, Any]) -> dict[str, int]:
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    output = {}
    for source, target in (("view_count", "views"), ("like_count", "likes"), ("reply_count", "replies"), ("repost_count", "reposts")):
        try:
            value = int(raw.get(source, 0) or 0)
        except (TypeError, ValueError):
            value = 0
        if value >= 0:
            output[target] = value
    return output


def _public_reference(item: dict[str, Any], outlet: str, platform: str) -> dict[str, Any]:
    text = _text(item)
    published = _published_at(item)
    return {
        "outlet": outlet,
        "platform": platform,
        "author": item.get("author"),
        "url": item.get("url"),
        "published_at": published.isoformat() if published else None,
        "topics": _topics(text),
        "format": _format(item, text),
        "presentation_hooks": _hooks(text),
        "engagement": _engagement(item),
        # The original post text and media are intentionally not copied into the report.
    }


def collect_social_observations(
    *,
    lookback_hours: int = 48,
    limit_per_account: int = 12,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    readiness = social_intelligence_readiness()
    if not readiness["enabled"]:
        raise SocialIntelligenceUnavailable("Social intelligence is disabled. Set SOCIAL_INTELLIGENCE_ENABLED=true after reviewing the account list.")
    if not readiness["cli_found"]:
        raise SocialIntelligenceUnavailable("Agent Reach is not installed. Install it from the official GitHub release and run its setup command.")
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max(1, min(lookback_hours, 168)))
    summaries: dict[str, dict[str, Any]] = {}
    failures: list[dict[str, str]] = []
    references: list[dict[str, Any]] = []

    for target in SOCIAL_MONITOR_TARGETS:
        key = f"{target['outlet']}:{target['platform']}"
        summary = summaries.setdefault(key, {
            "outlet": target["outlet"], "platform": target["platform"],
            "account": target["account"], "samples": 0,
            "topics": Counter(), "formats": Counter(), "hooks": Counter(),
            "hours_wat": Counter(), "engagement_totals": Counter(),
            "source_links": [],
        })
        try:
            items = _call_agent_reach(
                target["platform"], target["action"], target["account"],
                limit_per_account, timeout_seconds,
            )
            for item in items:
                published = _published_at(item)
                # Do not treat undated search results as recent. They may be
                # older posts resurfaced by a platform search endpoint.
                if published is None:
                    summary.setdefault("undated_skipped", 0)
                    summary["undated_skipped"] += 1
                    continue
                if published < cutoff or published > now + timedelta(minutes=5):
                    summary.setdefault("out_of_window_skipped", 0)
                    summary["out_of_window_skipped"] += 1
                    continue
                reference = _public_reference(item, target["outlet"], target["platform"])
                summary["samples"] += 1
                summary["topics"].update(reference["topics"])
                summary["formats"].update([reference["format"]])
                summary["hooks"].update(reference["presentation_hooks"])
                if published:
                    summary["hours_wat"].update([published.astimezone(WAT).strftime("%H:00")])
                summary["engagement_totals"].update(reference["engagement"])
                if reference["url"] and len(summary["source_links"]) < 12:
                    summary["source_links"].append(reference["url"])
                if len(references) < 60:
                    references.append(reference)
        except SocialIntelligenceUnavailable as exc:
            failures.append({"outlet": target["outlet"], "platform": target["platform"], "reason": str(exc)})

    output = []
    for item in summaries.values():
        output.append({
            "outlet": item["outlet"], "platform": item["platform"], "account": item["account"],
            "samples": item["samples"],
            "undated_skipped": item.get("undated_skipped", 0),
            "out_of_window_skipped": item.get("out_of_window_skipped", 0),
            "topic_mix": dict(item["topics"]),
            "format_mix": dict(item["formats"]),
            "presentation_patterns": dict(item["hooks"]),
            "posting_hours_wat": dict(item["hours_wat"]),
            "engagement_totals": dict(item["engagement_totals"]),
            "source_links": item["source_links"],
            "reference_account": next((t["profile_url"] for t in SOCIAL_MONITOR_TARGETS if t["outlet"] == item["outlet"] and t["platform"] == item["platform"]), None),
        })
    successful = sum(x["samples"] for x in output)
    if successful == 0:
        raise SocialIntelligenceUnavailable(
            "No social observations were collected. Check Agent Reach channel setup/login state; no login will be attempted automatically."
        )
    return {
        "collected_at": now.isoformat(),
        "lookback_hours": max(1, min(lookback_hours, 168)),
        "mode": "read_only",
        "posting_performed": False,
        "copied_post_text": False,
        "outlet_summaries": output,
        "source_references": references,
        "partial_failures": failures,
        "editorial_guardrails": [
            "This report describes public platform patterns; it does not establish the truth of a news claim.",
            "Do not copy another publisher's wording, artwork, videos, logos or proprietary broadcast package.",
            "Create original 234 News reporting and only publish after the existing human release approval.",
            "Experimental channels may fail or be rate-limited; partial results must be labelled.",
        ],
    }
