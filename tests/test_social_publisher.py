import json
from urllib.parse import parse_qs

import httpx
import pytest

from app.services import social_publisher as social


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_social_readiness_reports_only_meta_channels(monkeypatch):
    for key in ("FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN", "INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    assert social.configured_social_destinations() == []
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "page-123")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "page-token")
    assert social.configured_social_destinations() == ["facebook"]


def test_facebook_publishing_uses_page_access_token_and_link_post(monkeypatch):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "page-234")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "page-token")
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["form"] = parse_qs(request.content.decode())
        return httpx.Response(200, json={"id": "page-234_456"})

    result = social.publish_facebook_page_post(
        title="234 News Evening Report",
        description="Watch the approved evening programme.",
        public_url="https://234news.ng/media/broadcasts/evening.mp4",
        client=_client(handler),
    )

    assert "/v27.0/page-234/videos" in captured["url"]
    assert captured["form"]["access_token"] == ["page-token"]
    assert captured["form"]["file_url"] == ["https://234news.ng/media/broadcasts/evening.mp4"]
    assert result["external_id"] == "page-234_456"
    assert result["url"] == "https://www.facebook.com/watch/?v=page-234_456"


def test_instagram_publishes_reel_only_after_media_container_finishes(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_USER_ID", "ig-234")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "ig-token")
    requests = []

    def handler(request):
        requests.append((request.method, request.url.path))
        path = request.url.path
        if request.method == "POST" and path.endswith("/ig-234/media"):
            return httpx.Response(200, json={"id": "container-1"})
        if request.method == "GET" and path.endswith("/container-1"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if request.method == "POST" and path.endswith("/ig-234/media_publish"):
            return httpx.Response(200, json={"id": "reel-123"})
        if request.method == "GET" and path.endswith("/reel-123"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/abc/"})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    result = social.publish_instagram_reel(
        title="234 News Evening Report",
        description="The approved edition.",
        public_url="https://234news.ng/media/broadcasts/evening.mp4",
        client=_client(handler),
        poll_interval_seconds=0,
    )

    assert requests == [
        ("POST", "/v27.0/ig-234/media"),
        ("GET", "/v27.0/container-1"),
        ("POST", "/v27.0/ig-234/media_publish"),
        ("GET", "/v27.0/reel-123"),
    ]
    assert result["external_id"] == "reel-123"
    assert result["url"] == "https://www.instagram.com/reel/abc/"


