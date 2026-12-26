from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import urlparse

import httpx


class SocialPublishingError(RuntimeError):
    """Raised when a configured social publisher rejects or cannot deliver a post."""


def _value(name: str) -> str:
    return os.getenv(name, "").strip()


def social_channel_readiness() -> dict[str, dict[str, Any]]:
    """Report configuration only; a configured token is not proof of a successful post."""
    return {
        "x": {
            "configured": bool(_value("X_USER_ACCESS_TOKEN")),
            "required": ["X_USER_ACCESS_TOKEN"],
            "account": _value("X_ACCOUNT_LABEL") or None,
            "note": "OAuth 2.0 user-context token with tweet.write scope. X API is pay-per-use.",
        },
        "facebook": {
            "configured": bool(_value("FACEBOOK_PAGE_ID") and _value("FACEBOOK_PAGE_ACCESS_TOKEN")),
            "required": ["FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN"],
            "account": _value("FACEBOOK_PAGE_LABEL") or None,
            "note": "Page access token with pages_manage_posts, pages_read_engagement and pages_show_list.",
        },
        "instagram": {
            "configured": bool(_value("INSTAGRAM_USER_ID") and _value("INSTAGRAM_ACCESS_TOKEN")),
            "required": ["INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN"],
            "account": _value("INSTAGRAM_ACCOUNT_LABEL") or None,
            "note": "Professional Business/Creator account with instagram_business_content_publishing permission.",
        },
    }


def configured_social_destinations() -> list[str]:
    readiness = social_channel_readiness()
    return [name for name, state in readiness.items() if state["configured"]]


def _require_https_media_url(value: str) -> str:
    parsed = urlparse(value or "")
    if parsed.scheme != "https" or not parsed.hostname:
        raise SocialPublishingError("Social video publication requires a publicly reachable HTTPS media URL")
    if parsed.hostname in {"localhost", "127.0.0.1", "0.0.0.0"}:
        raise SocialPublishingError("A localhost media URL cannot be fetched by social platform servers")
    return value


def _response_json(response: httpx.Response, provider: str) -> dict[str, Any]:
    if response.status_code >= 400:
        # Do not include request headers or access tokens in diagnostics.
        try:
            message = response.json().get("error", {}).get("message") or response.text[:1000]
        except (ValueError, AttributeError):
            message = response.text[:1000]
        for secret_name in (
            "X_USER_ACCESS_TOKEN", "FACEBOOK_PAGE_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN",
        ):
            secret = _value(secret_name)
            if secret:
                message = message.replace(secret, "[redacted]")
        raise SocialPublishingError(
            f"{provider} publishing failed with HTTP {response.status_code}: {message}"
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise SocialPublishingError(f"{provider} returned a non-JSON response") from exc
    if not isinstance(payload, dict):
        raise SocialPublishingError(f"{provider} returned an unexpected response")
    return payload


def publish_x_post(
    *,
    title: str,
    description: str,
    public_url: str,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    token = _value("X_USER_ACCESS_TOKEN")
    if not token:
        raise SocialPublishingError("X is not connected. Configure X_USER_ACCESS_TOKEN from the authorised 234 News developer app.")
    url = _require_https_media_url(public_url)
    detail = " ".join((description or "").split())
    # Leave room for the link and line break. X applies its own URL weighting.
    text = title.strip()
    if detail:
        text += "\n\n" + detail[: max(0, 220 - len(text))]
    text += "\n" + url
    if len(text) > 280:
        text = text[: max(0, 279 - len(url))].rstrip() + " " + url
    payload = {"text": text}
    own_client = client is None
    api = client or httpx.Client(timeout=30.0)
    try:
        response = api.post(
            "https://api.x.com/2/tweets",
            json=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        result = _response_json(response, "X")
    finally:
        if own_client:
            api.close()
    post_id = (result.get("data") or {}).get("id")
    if not post_id:
        raise SocialPublishingError("X accepted no post ID in its response")
    return {"destination": "x", "external_id": str(post_id), "url": f"https://x.com/i/web/status/{post_id}"}


def publish_facebook_page_post(
    *,
    title: str,
    description: str,
    public_url: str,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    page_id = _value("FACEBOOK_PAGE_ID")
    token = _value("FACEBOOK_PAGE_ACCESS_TOKEN")
    if not page_id or not token:
        raise SocialPublishingError("Facebook Page publishing is not connected.")
    video_url = _require_https_media_url(public_url)
    version = _value("META_GRAPH_API_VERSION") or "v27.0"
    base = f"https://graph.facebook.com/{version}/{page_id}/videos"
    own_client = client is None
    api = client or httpx.Client(timeout=60.0)
    try:
        response = api.post(
            base,
            data={
                "file_url": video_url,
                "title": title.strip()[:255],
                "description": description.strip()[:10000],
                "access_token": token,
            },
        )
        result = _response_json(response, "Facebook")
    finally:
        if own_client:
            api.close()
    video_id = result.get("id") or result.get("video_id")
    if not video_id:
        raise SocialPublishingError("Facebook accepted no Page video ID in its response")
    return {
        "destination": "facebook",
        "external_id": str(video_id),
        "url": f"https://www.facebook.com/watch/?v={video_id}",
    }


def publish_instagram_reel(
    *,
    title: str,
    description: str,
    public_url: str,
    client: httpx.Client | None = None,
    poll_interval_seconds: float = 2.0,
    max_polls: int = 45,
) -> dict[str, Any]:
    account_id = _value("INSTAGRAM_USER_ID")
    token = _value("INSTAGRAM_ACCESS_TOKEN")
    if not account_id or not token:
        raise SocialPublishingError("Instagram publishing is not connected.")
    video_url = _require_https_media_url(public_url)
    version = _value("META_GRAPH_API_VERSION") or "v27.0"
    base = f"https://graph.instagram.com/{version}"
    caption = title.strip()
    if description.strip():
        caption += "\n\n" + " ".join(description.split())[:1600]
    caption = caption[:2200]
    own_client = client is None
    api = client or httpx.Client(timeout=45.0)
    try:
        created = _response_json(api.post(
            f"{base}/{account_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            },
        ), "Instagram")
        creation_id = created.get("id")
        if not creation_id:
            raise SocialPublishingError("Instagram did not return a media container ID")

        state = ""
        for poll in range(max(1, min(max_polls, 60))):
            checked = _response_json(api.get(
                f"{base}/{creation_id}",
                params={"fields": "status_code,status", "access_token": token},
            ), "Instagram")
            state = str(checked.get("status_code") or "").upper()
            if state == "FINISHED":
                break
            if state in {"ERROR", "EXPIRED"}:
                raise SocialPublishingError(
                    "Instagram video processing did not complete: " + str(checked.get("status") or state)[:600]
                )
            if poll + 1 < max_polls:
                time.sleep(max(0.0, poll_interval_seconds))
        else:
            raise SocialPublishingError("Instagram video processing timed out before publication")

        published = _response_json(api.post(
            f"{base}/{account_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
        ), "Instagram")
        media_id = published.get("id")
        if not media_id:
            raise SocialPublishingError("Instagram returned no published media ID")
        permalink = None
        try:
            detail = _response_json(api.get(
                f"{base}/{media_id}",
                params={"fields": "permalink", "access_token": token},
            ), "Instagram")
            permalink = detail.get("permalink")
        except SocialPublishingError:
            # Publishing succeeded; a permalink lookup is optional.
            pass
    finally:
        if own_client:
            api.close()
    return {
        "destination": "instagram",
        "external_id": str(media_id),
        "url": permalink or f"https://www.instagram.com/",
        "container_id": str(creation_id),
    }


def publish_release_to_social(
    destination: str,
    *,
    title: str,
    description: str,
    public_url: str,
) -> dict[str, Any]:
    if destination == "x":
        return publish_x_post(title=title, description=description, public_url=public_url)
    if destination == "facebook":
        return publish_facebook_page_post(title=title, description=description, public_url=public_url)
    if destination == "instagram":
        return publish_instagram_reel(title=title, description=description, public_url=public_url)
    raise SocialPublishingError(f"Unsupported social destination: {destination}")
