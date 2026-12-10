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
