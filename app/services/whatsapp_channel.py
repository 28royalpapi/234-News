from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit


class WhatsAppChannelDraftError(ValueError):
    """A draft could not be safely formatted for a WhatsApp Channel."""


def _clean_text(value: str, maximum: int, field: str) -> str:
    cleaned = " ".join((value or "").replace("\r", " ").split())
    if len(cleaned) > maximum:
        raise WhatsAppChannelDraftError(f"{field} must be {maximum} characters or fewer.")
    return cleaned


def _safe_https_url(value: str | None, field: str) -> str | None:
    if value is None or not str(value).strip():
        return None
    url = str(value).strip()
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
        or host.endswith(".local")
    ):
        raise WhatsAppChannelDraftError(f"{field} must be a publicly reachable HTTPS URL.")
    return url


def build_channel_post(
    *,
    title: str,
    summary: str,
    category: str | None = None,
    article_url: str | None = None,
    video_url: str | None = None,
    related_links: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build a WhatsApp Channel update; deliberately does not send it."""
    headline = _clean_text(title, 220, "Headline")
    blurb = _clean_text(summary, 900, "Summary")
    section = _clean_text(category or "NEWS", 48, "Category").upper()
    if not headline:
        raise WhatsAppChannelDraftError("A headline is required.")
    if not blurb:
        raise WhatsAppChannelDraftError("A short summary is required.")

    primary_article = _safe_https_url(article_url, "Article link")
    primary_video = _safe_https_url(video_url, "Video link")
    links: list[dict[str, str]] = []
    for index, item in enumerate(related_links or []):
        if index >= 6:
            raise WhatsAppChannelDraftError("A WhatsApp update can include at most six related links.")
        label = _clean_text(str(item.get("label", "")), 70, "Related-link label")
        url = _safe_https_url(str(item.get("url", "")), "Related link")
        if not label or not url:
            raise WhatsAppChannelDraftError("Every related link needs a label and HTTPS URL.")
        links.append({"label": label, "url": url})

    lines = [
        f"📰 234 NEWS | {section}",
        "",
        f"*{headline}*",
        blurb,
    ]
    if primary_article:
        lines.extend(["", f"Read the full report: {primary_article}"])
    if primary_video:
        lines.extend(["", f"Watch the video: {primary_video}"])
    if links:
        lines.extend(["", "Related coverage:"])
        lines.extend([f"• {item['label']}: {item['url']}" for item in links])
    lines.extend(["", "Follow 234 News for verified Nigerian and world updates."])

    body = "\n".join(lines)
    if len(body) > 3500:
        raise WhatsAppChannelDraftError("This update is too long. Shorten the summary or remove some links.")
    channel_url = _safe_https_url(os.getenv("WHATSAPP_CHANNEL_URL", "").strip() or None, "WhatsApp Channel URL")
    if channel_url and (urlsplit(channel_url).hostname or "").lower() not in {"whatsapp.com", "www.whatsapp.com"}:
        raise WhatsAppChannelDraftError("WhatsApp Channel URL must be an official whatsapp.com channel invite link.")
    return {
        "channel": "whatsapp",
        "channel_type": "whatsapp_channel",
        "delivery_mode": "manual_channel_admin",
        "automatic_channel_posting_supported": False,
        "channel_url": channel_url,
        "title": headline,
        "body": body,
        "links": ([{"label": "Full report", "url": primary_article}] if primary_article else [])
        + ([{"label": "Watch video", "url": primary_video}] if primary_video else [])
        + links,
        "posting_instruction": (
            "Copy this prepared update into the 234 News WhatsApp Channel using an authorised "
            "Channel admin account. Confirm the live post before marking it published."
        ),
    }
