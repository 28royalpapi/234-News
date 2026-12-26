from urllib.parse import parse_qs

import httpx
import pytest

from app.services import social_publisher as social


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_readiness_excludes_x_and_requires_audited_tiktok(monkeypatch):
    for key in (
        "FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN",
        "INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN",
        "TIKTOK_ACCESS_TOKEN", "TIKTOK_PRIVACY_LEVEL",
        "TIKTOK_CONTENT_POSTING_AUDITED",
    ):
        monkeypatch.delenv(key, raising=False)

    assert "x" not in social.social_channel_readiness()
    assert social.configured_social_destinations() == []
    assert social.social_channel_readiness()["tiktok"]["configured"] is False

    monkeypatch.setenv("FACEBOOK_PAGE_ID", "page-123")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "page-token")
    monkeypatch.setenv("INSTAGRAM_USER_ID", "ig-234")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "ig-token")
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "tt-token")
    monkeypatch.setenv("TIKTOK_PRIVACY_LEVEL", "SELF_ONLY")
    monkeypatch.setenv("TIKTOK_CONTENT_POSTING_AUDITED", "true")
    assert social.configured_social_destinations() == ["facebook", "instagram", "tiktok"]


def test_facebook_publishing_uses_page_access_token_and_records_video_id(monkeypatch):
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


def test_tiktok_direct_post_queries_creator_and_waits_for_completion(monkeypatch):
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "tt-token")
    monkeypatch.setenv("TIKTOK_PRIVACY_LEVEL", "SELF_ONLY")
    monkeypatch.setenv("TIKTOK_CONTENT_POSTING_AUDITED", "true")
    requests = []

    def handler(request):
        requests.append((request.method, request.url.path))
        path = request.url.path
        if path.endswith("/creator_info/query/"):
            return httpx.Response(200, json={
                "data": {
                    "creator_username": "234news",
                    "privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"],
                },
                "error": {"code": "ok"},
            })
        if path.endswith("/video/init/"):
            return httpx.Response(200, json={
                "data": {"publish_id": "publish-123"},
                "error": {"code": "ok"},
            })
        if path.endswith("/status/fetch/"):
            return httpx.Response(200, json={
                "data": {
                    "status": "PUBLISH_COMPLETE",
                    "publicaly_available_post_id": ["video-456"],
                },
                "error": {"code": "ok"},
            })
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "missing"}})

    result = social.publish_tiktok_video(
        title="234 News Update",
        description="An editor-approved factual summary.",
        public_url="https://234news.ng/media/tiktok/vertical-clip.mp4",
        client=_client(handler),
        poll_interval_seconds=0,
    )

    assert requests == [
        ("POST", "/v2/post/publish/creator_info/query/"),
        ("POST", "/v2/post/publish/video/init/"),
        ("POST", "/v2/post/publish/status/fetch/"),
    ]
    assert result["external_id"] == "video-456"
    assert result["url"] == "https://www.tiktok.com/@234news/video/video-456"
    assert result["publish_id"] == "publish-123"


def test_tiktok_never_publishes_without_audit_or_creator_privacy_permission(monkeypatch):
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "tt-token")
    monkeypatch.setenv("TIKTOK_PRIVACY_LEVEL", "PUBLIC_TO_EVERYONE")
    monkeypatch.setenv("TIKTOK_CONTENT_POSTING_AUDITED", "false")
    with pytest.raises(social.SocialPublishingError, match="audit"):
        social.publish_tiktok_video(
            title="News", description="", public_url="https://234news.ng/vertical.mp4"
        )

    monkeypatch.setenv("TIKTOK_CONTENT_POSTING_AUDITED", "true")

    def handler(request):
        return httpx.Response(200, json={
            "data": {"privacy_level_options": ["SELF_ONLY"]},
            "error": {"code": "ok"},
        })

    with pytest.raises(social.SocialPublishingError, match="not available"):
        social.publish_tiktok_video(
            title="News",
            description="",
            public_url="https://234news.ng/vertical.mp4",
            client=_client(handler),
        )


def test_social_publishers_reject_non_https_and_unconfigured_channels(monkeypatch):
    monkeypatch.delenv("FACEBOOK_PAGE_ID", raising=False)
    monkeypatch.delenv("FACEBOOK_PAGE_ACCESS_TOKEN", raising=False)
    with pytest.raises(social.SocialPublishingError, match="not connected"):
        social.publish_facebook_page_post(
            title="Headline", description="", public_url="https://234news.ng/video.mp4"
        )

    monkeypatch.setenv("FACEBOOK_PAGE_ID", "page")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "page-token")
    with pytest.raises(social.SocialPublishingError, match="HTTPS"):
        social.publish_facebook_page_post(
            title="Headline", description="", public_url="http://localhost/video.mp4"
        )
