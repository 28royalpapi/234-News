from types import SimpleNamespace

from app.services.verification import approval_allowed


def test_approval_requires_two_independent_full_article_groups_for_corroboration():
    evidence = [SimpleNamespace(article_id="a1"), SimpleNamespace(article_id="a2")]
    articles = {
        "a1": SimpleNamespace(syndication_group="wire-x", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="wire-y", content_hash="h2", feed_summary=False),
    }
    assert approval_allowed("corroborated", evidence, articles, {})


def test_approval_rejects_duplicate_syndication_and_feed_summary_sources():
    evidence = [
        SimpleNamespace(article_id="a1"),
        SimpleNamespace(article_id="a2"),
        SimpleNamespace(article_id="feed"),
    ]
    articles = {
        "a1": SimpleNamespace(syndication_group="same-wire", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="same-wire", content_hash="h2", feed_summary=False),
        "feed": SimpleNamespace(syndication_group="another-source", content_hash="h3", feed_summary=True),
    }
    assert not approval_allowed("corroborated", evidence, articles, {})


def test_approval_rejects_unverified_or_disputed_stories():
    evidence = [SimpleNamespace(article_id="a1"), SimpleNamespace(article_id="a2")]
    articles = {
        "a1": SimpleNamespace(syndication_group="source-1", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="source-2", content_hash="h2", feed_summary=False),
    }
    assert not approval_allowed("unverified", evidence, articles, {})
    assert not approval_allowed("disputed", evidence, articles, {})


def test_primary_approval_requires_a_registered_primary_full_article():
    evidence = [SimpleNamespace(article_id="official", evidence_role="primary")]
    articles = {
        "official": SimpleNamespace(source_id="agency", feed_summary=False),
    }
    sources = {"agency": SimpleNamespace(authority_level="primary")}
    assert approval_allowed("confirmed_by_primary_evidence", evidence, articles, sources)
    assert not approval_allowed("confirmed_by_primary_evidence", evidence, articles, {
        "agency": SimpleNamespace(authority_level="secondary")
    })
