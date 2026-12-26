from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx


YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"


class YouTubeAPIError(RuntimeError):
    pass


def youtube_oauth_configured() -> bool:
    return all(os.getenv(key, "").strip() for key in (
        "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN",
    ))


def _oauth_token(client: httpx.Client) -> str:
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not client_id or not client_secret or not refresh_token:
        raise YouTubeAPIError("YouTube OAuth is not configured; connect the authorised 234 News channel first")
    response = client.post(GOOGLE_TOKEN_URL, data={
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    })
    if response.status_code >= 400:
        raise YouTubeAPIError("Google OAuth token refresh failed: " + response.text[:1200])
    payload = response.json()
    access_token = payload.get("access_token")
    if not access_token:
        raise YouTubeAPIError("Google OAuth did not return an access token")
    return str(access_token)


def _api_request(
    client: httpx.Client,
    method: str,
    endpoint: str,
    *,
    params: dict | None = None,
    body: dict | None = None,
) -> dict:
    token = _oauth_token(client)
    response = client.request(
        method,
        f"{YOUTUBE_API}/{endpoint.lstrip('/')}",
        params=params,
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )
    if response.status_code >= 400:
        # Never include OAuth tokens or stream keys in the raised error.
        raise YouTubeAPIError(
            f"YouTube API {method} {endpoint} failed with HTTP {response.status_code}: "
            + response.text[:1600]
        )
    try:
        return response.json()
    except ValueError as exc:
        raise YouTubeAPIError("YouTube API returned a non-JSON response") from exc


def verify_authorised_channel() -> dict:
    with httpx.Client(timeout=30.0) as client:
        data = _api_request(client, "GET", "channels", params={"part": "id,snippet,status", "mine": "true"})
    items = data.get("items") or []
    if not items:
        raise YouTubeAPIError("The authorised Google account does not expose a YouTube channel")
    channel = items[0]
    expected = os.getenv("YOUTUBE_CHANNEL_ID", "").strip()
    if expected and channel.get("id") != expected:
        raise YouTubeAPIError("OAuth is connected to a different YouTube channel than YOUTUBE_CHANNEL_ID")
    return {
        "connected": True,
        "channel_id": channel.get("id"),
        "channel_title": (channel.get("snippet") or {}).get("title"),
        "channel_status": (channel.get("status") or {}).get("privacyStatus"),
    }


def upload_recording(
    video_path: Path,
    *,
    title: str,
    description: str,
    tags: list[str] | None = None,
    privacy_status: str = "public",
    notify_subscribers: bool = False,
) -> dict:
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("Unsupported YouTube privacy status")
    if not video_path.is_file():
        raise FileNotFoundError("Broadcast master video file does not exist")
    size = video_path.stat().st_size
    if size < 1024:
        raise ValueError("Broadcast master is too small to be a valid MP4")
    with httpx.Client(timeout=httpx.Timeout(1800.0, connect=30.0), follow_redirects=True) as client:
        access_token = _oauth_token(client)
        metadata = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": [str(tag)[:100] for tag in (tags or [])[:30]],
                "categoryId": "25",
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus": privacy_status,
                "selfDeclaredMadeForKids": False,
            },
        }
        init = client.post(
            f"https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": str(notify_subscribers).lower()},
            json=metadata,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(size),
                "X-Upload-Content-Type": "video/mp4",
            },
        )
        if init.status_code >= 400:
            raise YouTubeAPIError(
                f"YouTube resumable upload could not be initialised (HTTP {init.status_code}): "
                + init.text[:1600]
            )
        upload_url = init.headers.get("Location")
        if not upload_url:
            raise YouTubeAPIError("YouTube did not return a resumable upload URL")
        with video_path.open("rb") as stream:
            uploaded = client.put(
                upload_url,
                content=stream,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "video/mp4",
                    "Content-Length": str(size),
                },
            )
        if uploaded.status_code >= 400:
            raise YouTubeAPIError(
                f"YouTube video upload failed (HTTP {uploaded.status_code}): "
                + uploaded.text[:1600]
            )
        result = uploaded.json()
    video_id = result.get("id")
    if not video_id:
        raise YouTubeAPIError("YouTube upload completed without a video ID")
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacy_status": (result.get("status") or {}).get("privacyStatus", privacy_status),
        "title": (result.get("snippet") or {}).get("title", title),
    }


def prepare_live_event(
    *,
    title: str,
    description: str,
    scheduled_start: datetime | None = None,
    privacy_status: str = "public",
) -> dict:
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("Unsupported YouTube privacy status")
    start_at = scheduled_start or datetime.now(timezone.utc)
    if start_at.tzinfo is None:
        raise ValueError("Scheduled YouTube live start must include a timezone")
    with httpx.Client(timeout=45.0) as client:
        broadcast = _api_request(
            client, "POST", "liveBroadcasts",
            params={"part": "snippet,status,contentDetails"},
            body={
                "snippet": {
                    "title": title[:100],
                    "description": description[:5000],
                    "scheduledStartTime": start_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                },
                "status": {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": False},
                "contentDetails": {"enableAutoStart": False, "enableAutoStop": False},
            },
        )
        stream = _api_request(
            client, "POST", "liveStreams",
            params={"part": "snippet,cdn,contentDetails"},
            body={
                "snippet": {"title": (title + " — 234 News encoder").strip()[:100]},
                "cdn": {
                    "frameRate": "30fps",
                    "resolution": "720p",
                    "ingestionType": "rtmp",
                },
                "contentDetails": {"isReusable": False},
            },
        )
        broadcast_id = broadcast.get("id")
        stream_id = stream.get("id")
        ingestion = ((stream.get("cdn") or {}).get("ingestionInfo") or {})
        ingestion_address = ingestion.get("ingestionAddress")
        stream_name = ingestion.get("streamName")
        if not broadcast_id or not stream_id or not ingestion_address or not stream_name:
            raise YouTubeAPIError("YouTube did not return the live broadcast and stream ingest details")
        _api_request(
            client, "POST", "liveBroadcasts/bind",
            params={"id": broadcast_id, "streamId": stream_id, "part": "id,contentDetails"},
        )
    # Prefer Google's encrypted RTMPS ingestion endpoint when using the standard primary RTMP URL.
    if ingestion_address.startswith("rtmp://a.rtmp.youtube.com/live2"):
        secure_base = "rtmps://a.rtmps.youtube.com:443/live2"
    else:
        secure_base = ingestion_address.replace("rtmp://", "rtmps://", 1)
    return {
        "broadcast_id": broadcast_id,
        "stream_id": stream_id,
        "video_id": broadcast_id,
        "watch_url": f"https://www.youtube.com/watch?v={broadcast_id}",
        "privacy_status": privacy_status,
        "ingest_target": secure_base.rstrip("/") + "/" + stream_name,
    }


def get_live_stream_status(stream_id: str) -> dict:
    with httpx.Client(timeout=30.0) as client:
        data = _api_request(client, "GET", "liveStreams", params={"part": "status", "id": stream_id})
    items = data.get("items") or []
    if not items:
        raise YouTubeAPIError("YouTube live stream resource was not found")
    status = items[0].get("status") or {}
    return {"stream_status": status.get("streamStatus"), "health": status.get("health")}


def transition_live_event(broadcast_id: str, broadcast_status: str) -> dict:
    if broadcast_status not in {"testing", "live", "complete"}:
        raise ValueError("Unsupported YouTube live broadcast transition")
    with httpx.Client(timeout=30.0) as client:
        data = _api_request(
            client, "POST", "liveBroadcasts/transition",
            params={"broadcastStatus": broadcast_status, "id": broadcast_id, "part": "status"},
        )
    return {
        "broadcast_id": data.get("id"),
        "life_cycle_status": (data.get("status") or {}).get("lifeCycleStatus"),
    }
