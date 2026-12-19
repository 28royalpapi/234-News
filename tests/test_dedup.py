import pytest

from app.services.dedup import (
    canonicalize_url, content_fingerprint, title_signature, title_similarity
)


def test_canonical_url_removes_tracking_and_fragments():
    assert canonicalize_url("https://www.example.com/story/?utm_source=x&x=1#top") == "https://example.com/story?x=1"


def test_rejects_non_http_urls():
    with pytest.raises(ValueError):
        canonicalize_url("javascript:alert(1)")


def test_identical_content_has_same_fingerprint():
    assert content_fingerprint("Budget Approved", "The budget was approved.") == content_fingerprint(
        "Budget Approved", "The budget was approved."
    )


def test_title_signature_ignores_common_words():
    assert title_signature("The CBN Announces New Policy") == title_signature("CBN Announces New Policy")


def test_title_similarity_detects_repeated_headline():
    assert title_similarity("CBN announces new monetary policy", "The CBN announces new monetary policy") > 0.8



def test_reporting_dedup_uses_both_fingerprints_and_preserves_transitive_aliases():
    from types import SimpleNamespace
    from app.services.dedup import deduplicate_reporting_items

    items = [
        ("top-ranked", SimpleNamespace(
            id="a", syndication_group="url-a", content_hash="shared-text",
        )),
        ("same-text-different-url", SimpleNamespace(
            id="b", syndication_group="url-b", content_hash="shared-text",
        )),
        ("transitive-copy", SimpleNamespace(
            id="c", syndication_group="url-b", content_hash="edited-copy",
        )),
        ("independent-report", SimpleNamespace(
            id="d", syndication_group="url-d", content_hash="unique-text",
        )),
    ]

    selected = deduplicate_reporting_items(items, lambda item: item[1])
    assert [item[0] for item in selected] == ["top-ranked", "independent-report"]
