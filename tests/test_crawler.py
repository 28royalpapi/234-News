from app.services.crawler import _parse_date
from app.services.dedup import canonicalize_url


def test_parse_rfc822_date():
    parsed = _parse_date("Tue, 08 Dec 2026 09:00:00 GMT")
    assert parsed is not None
    assert parsed.year == 2026
    assert parsed.tzinfo is not None


def test_parse_iso_date():
    parsed = _parse_date("2026-12-08T09:00:00Z")
    assert parsed is not None
    assert parsed.isoformat() == "2026-12-08T09:00:00+00:00"


def test_url_preservation_is_http_only():
    assert canonicalize_url("https://publisher.example/a?utm_medium=x") == "https://publisher.example/a"


def test_configured_feed_url_is_prioritised_and_deduplicated():
    from app.services.crawler import _merge_feed_urls

    page = '<link rel="alternate" type="application/rss+xml" href="/feed.xml">'
    feeds = _merge_feed_urls(
        page,
        "https://publisher.example/news",
        "https://publisher.example/custom-feed.xml",
    )
    assert feeds[0] == "https://publisher.example/custom-feed.xml"
    assert feeds.count("https://publisher.example/feed.xml") == 1
    assert len(feeds) == len(set(feeds))


def test_configured_feed_url_must_be_http_or_https():
    import pytest
    from app.services.crawler import _merge_feed_urls

    with pytest.raises(ValueError):
        _merge_feed_urls("", "https://publisher.example/", "javascript:alert(1)")



def test_browser_extraction_is_attempted_when_static_http_retrieval_fails(monkeypatch):
    import asyncio
    import urllib.robotparser

    import httpx
    import app.services.crawler as crawler

    async def failed_get(client, url):
        raise httpx.ConnectError("static retrieval blocked")

    async def browser_fallback(url):
        return (
            "Browser-retrieved report title",
            "A sufficiently detailed browser-rendered article body. " * 20,
            "crawl4ai",
        )

    monkeypatch.setattr(crawler, "_get", failed_get)
    monkeypatch.setattr(crawler, "_browser_extract", browser_fallback)
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(["User-agent: *", "Allow: /"])

    article = asyncio.run(crawler._crawl_article(
        None, robots, "https://publisher.example/story", None, "Publisher"
    ))
    assert article is not None
    assert article.title == "Browser-retrieved report title"
    assert article.extraction_method == "crawl4ai"
    assert len(article.text.split()) >= 60



def test_transient_source_failure_is_retried(monkeypatch):
    import asyncio
    import httpx
    import app.services.crawler as crawler

    class FakeClient:
        def __init__(self):
            self.calls = 0

        async def get(self, url, follow_redirects=True):
            self.calls += 1
            request = httpx.Request("GET", url)
            if self.calls == 1:
                return httpx.Response(503, headers={"Retry-After": "0"}, request=request)
            return httpx.Response(200, text="ok", request=request)

    async def no_wait(_seconds):
        return None

    client = FakeClient()
    monkeypatch.setattr(crawler.asyncio, "sleep", no_wait)
    response = asyncio.run(crawler._get(client, "https://publisher.example/feed.xml"))
    assert response.status_code == 200
    assert client.calls == 2
