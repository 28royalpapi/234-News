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
