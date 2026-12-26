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


def _enabled(name: str) -> bool:
    return _value(name).lower() in {"1", "true", "yes", "on"}


def social_channel_readiness() -> dict[str, dict[str, Any]]:
    """Report configuration only; credentials never prove successful account access."""
    return {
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
            "note": "Professional Business/Creator account with publishing permission and public HTTPS media.",
        },
        "tiktok": {
            "configured": bool(_value("TIKTOK_ACCESS_TOKEN") and _value("TIKTOK_PRIVACY_LEVEL") and _enabled("TIKTOK_CONTENT_POSTING_AUDITED")),
            "required": ["TIKTOK_ACCESS_TOKEN", "TIKTOK_PRIVACY_LEVEL", "TIKTOK_CONTENT_POSTING_AUDITED=true"],
            "account": _value("TIKTOK_ACCOUNT_LABEL") or None,
            "audit_passed": _enabled("TIKTOK_CONTENT_POSTING_AUDITED"),
            "note": "Direct Post requires video.publish, fresh creator-info privacy validation, and a passed Content Posting API audit.",
        },
    }


def configured_social_destinations() -> list[str]:
    return [name for name, state in social_channel_readiness().items() if state["configured"]]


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
            "FACEBOOK_PAGE_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN", "TIKTOK_ACCESS_TOKEN",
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


def _tiktok_data(response: httpx.Response, stage: str) -> dict[str, Any]:
    payload = _response_json(response, "TikTok")
    error = payload.get("error") or {}
    code = str(error.get("code") or "ok").lower()
    if code not in {"ok", "0", ""}:
        raise SocialPublishingError(
            f"TikTok {stage} failed: {str(error.get('message') or code)[:800]}"
        )
    data = payload.get("data") or {}
    if not isinstance(data, dict):
        raise SocialPublishingError(f"TikTok {stage} returned an unexpected data object")
    return data


def _utf16_length(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def publish_tiktok_video(
    *,
    title: str,
    description: str,
    public_url: str,
    client: httpx.Client | None = None,
    poll_interval_seconds: float = 3.0,
    max_polls: int = 30,
) -> dict[str, Any]:
    """Publish via TikTok Direct Post after checking creator privacy and app audit."""
    token = _value("TIKTOK_ACCESS_TOKEN")
    privacy_level = _value("TIKTOK_PRIVACY_LEVEL")
    if not token:
        raise SocialPublishingError("TikTok is not connected: authorised access token is missing.")
    if not privacy_level:
        raise SocialPublishingError("TikTok privacy is not configured by the account owner.")
    if not _enabled("TIKTOK_CONTENT_POSTING_AUDITED"):
        raise SocialPublishingError(
            "TikTok Direct Post is disabled until the Content Posting API audit passes."
        )
    video_url = _require_https_media_url(public_url)
    api = client or httpx.Client(timeout=60.0)
    own_client = client is None
    base = "https://open.tiktokapis.com/v2"
    try:
        creator = _tiktok_data(api.post(
            f"{base}/post/publish/creator_info/query/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json={},
        ), "creator-info check")
        if privacy_level not in (creator.get("privacy_level_options") or []):
            raise SocialPublishingError(
                "The selected TikTok privacy level is not available for this creator account."
            )
        username = str(creator.get("creator_username") or "")
        caption = title.strip()
        if description.strip():
            caption += "\n\n" + " ".join(description.split())
        caption = caption[:2200]
        while _utf16_length(caption) > 2200:
            caption = caption[:-1]
        initialized = _tiktok_data(api.post(
            f"{base}/post/publish/video/init/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json={
                "post_info": {
                    "title": caption,
                    "privacy_level": privacy_level,
                    "disable_comment": not _enabled("TIKTOK_ALLOW_COMMENTS"),
                    "disable_duet": not _enabled("TIKTOK_ALLOW_DUET"),
                    "disable_stitch": not _enabled("TIKTOK_ALLOW_STITCH"),
                },
                "source_info": {"source": "PULL_FROM_URL", "video_url": video_url},
            },
        ), "Direct Post initialisation")
        publish_id = initialized.get("publish_id")
        if not publish_id:
            raise SocialPublishingError("TikTok did not return a publish ID.")
        final = {}
        polls = max(1, min(max_polls, 60))
        for poll in range(polls):
            final = _tiktok_data(api.post(
                f"{base}/post/publish/status/fetch/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                json={"publish_id": publish_id},
            ), "publication status check")
            status = str(final.get("status") or "").upper()
            if status in {"PUBLISH_COMPLETE", "FAILED", "CANCELLED"}:
                break
            if poll + 1 < polls:
                time.sleep(max(0.0, poll_interval_seconds))
        else:
            raise SocialPublishingError(
                "TikTok is still processing this publish ID; inspect status before retrying."
            )
        if str(final.get("status") or "").upper() != "PUBLISH_COMPLETE":
            raise SocialPublishingError(
                "TikTok did not publish the video: "
                + str(final.get("fail_reason") or final.get("status") or "unknown failure")[:800]
            )
        published_ids = final.get("publicaly_available_post_id") or []
        external_id = str(published_ids[0]) if published_ids else str(publish_id)
        permalink = (
            f"https://www.tiktok.com/@{username}/video/{external_id}"
            if username and published_ids else "https://www.tiktok.com/"
        )
    finally:
        if own_client:
            api.close()
    return {
        "destination": "tiktok",
        "external_id": external_id,
        "url": permalink,
        "publish_id": str(publish_id),
        "privacy_level": privacy_level,
        "creator_username": username or None,
    }


def publish_release_to_social(
    destination: str,
    *,
    title: str,
    description: str,
    public_url: str,
) -> dict[str, Any]:
    if destination == "facebook":
        return publish_facebook_page_post(title=title, description=description, public_url=public_url)
    if destination == "instagram":
        return publish_instagram_reel(title=title, description=description, public_url=public_url)
    if destination == "tiktok":
        return publish_tiktok_video(title=title, description=description, public_url=public_url)
    raise SocialPublishingError(f"Unsupported social destination: {destination}")
