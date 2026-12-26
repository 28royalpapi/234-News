import pytest

from app.services.whatsapp_channel import (
    WhatsAppChannelDraftError,
    build_channel_post,
)


def test_whatsapp_channel_draft_formats_news_and_multiple_links(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CHANNEL_URL", "https://whatsapp.com/channel/234news")
    result = build_channel_post(
        title="INEC publishes a new voter registration update",
        summary="The commission has published a fresh update. 234 News is tracking the verified details and official guidance.",
        category="Politics",
        article_url="https://234-news.vercel.app/article/story-1",
        video_url="https://youtu.be/abc123",
        related_links=[
            {"label": "Official INEC update", "url": "https://inecnigeria.org/update"},
            {"label": "Earlier 234 News explainer", "url": "https://234-news.vercel.app/article/story-2"},
        ],
    )

    assert result["delivery_mode"] == "manual_channel_admin"
    assert result["automatic_channel_posting_supported"] is False
    assert result["channel_url"] == "https://whatsapp.com/channel/234news"
    assert "*INEC publishes a new voter registration update*" in result["body"]
    assert "Read the full report:" in result["body"]
    assert "Watch the video:" in result["body"]
    assert "Official INEC update" in result["body"]
    assert result["body"].count("https://") == 4


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/story",
        "https://localhost/story",
        "https://127.0.0.1/story",
        "https://user:password@example.com/story",
        "file:///etc/passwd",
    ],
)
def test_whatsapp_channel_draft_rejects_non_public_or_unsafe_urls(url):
    with pytest.raises(WhatsAppChannelDraftError):
        build_channel_post(
            title="A verified report",
            summary="This is a sufficiently descriptive news update for a channel post.",
            article_url=url,
        )


def test_whatsapp_channel_draft_rejects_more_than_six_related_links():
    links = [
        {"label": f"Report {i}", "url": f"https://news.example/{i}"}
        for i in range(7)
    ]
    with pytest.raises(WhatsAppChannelDraftError, match="at most six"):
        build_channel_post(
            title="A verified report",
            summary="This is a sufficiently descriptive news update for a channel post.",
            related_links=links,
        )


def test_whatsapp_channel_url_must_be_official_whatsapp_domain(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CHANNEL_URL", "https://attacker.example/234")
    with pytest.raises(WhatsAppChannelDraftError, match="official whatsapp.com"):
        build_channel_post(
            title="A verified report",
            summary="This is a sufficiently descriptive news update for a channel post.",
        )


def test_whatsapp_channel_composer_does_not_send_or_publish(monkeypatch):
    monkeypatch.delenv("WHATSAPP_CHANNEL_URL", raising=False)
    result = build_channel_post(
        title="A verified report",
        summary="This is a sufficiently descriptive news update for a channel post.",
    )
    assert result["channel_url"] is None
    assert result["delivery_mode"] == "manual_channel_admin"
    assert result["automatic_channel_posting_supported"] is False
