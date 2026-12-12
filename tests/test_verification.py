from types import SimpleNamespace

from app.services.verification import (
    has_primary_source_evidence,
    independent_article_groups,
)


def test_corroboration_counts_two_full_independent_groups_only():
    evidence = [
        SimpleNamespace(article_id="a1"),
        SimpleNamespace(article_id="a2"),
        SimpleNamespace(article_id="a3"),
        SimpleNamespace(article_id="feed"),
    ]
    articles = {
        "a1": SimpleNamespace(syndication_group="wire-1", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="wire-1", content_hash="h2", feed_summary=False),
        "a3": SimpleNamespace(syndication_group="publisher-2", content_hash="h3", feed_summary=False),
        "feed": SimpleNamespace(syndication_group="feed-3", content_hash="h4", feed_summary=True),
    }
    assert independent_article_groups(evidence, articles) == {"wire-1", "publisher-2"}


def test_primary_confirmation_rejects_feed_summary_only():
    evidence = [SimpleNamespace(article_id="feed", evidence_role="primary")]
    articles = {"feed": SimpleNamespace(source_id="official", feed_summary=True)}
    sources = {"official": SimpleNamespace(authority_level="primary")}
    assert not has_primary_source_evidence(evidence, articles, sources)


def test_primary_confirmation_requires_primary_role_and_registered_primary_source():
    article = SimpleNamespace(source_id="agency", feed_summary=False)
    sources = {
        "agency": SimpleNamespace(authority_level="regulator", source_type="regulator"),
        "publisher": SimpleNamespace(authority_level="secondary", source_type="news_publisher"),
    }
    assert has_primary_source_evidence(
        [SimpleNamespace(article_id="article-1", evidence_role="primary")],
        {"article-1": article},
        sources,
    )
    assert not has_primary_source_evidence(
        [SimpleNamespace(article_id="article-1", evidence_role="supporting")],
        {"article-1": article},
        sources,
    )



def test_registered_primary_institution_source_type_qualifies_for_primary_confirmation():
    evidence = [SimpleNamespace(article_id="institution-report", evidence_role="primary")]
    article = SimpleNamespace(source_id="agency", feed_summary=False)
    source = SimpleNamespace(authority_level="secondary", source_type="primary_institution")
    assert has_primary_source_evidence(
        evidence,
        {"institution-report": article},
        {"agency": source},
    )


def test_candidate_links_and_contradictions_do_not_count_as_corroboration():
    evidence = [
        SimpleNamespace(article_id="a1", evidence_role="supporting"),
        SimpleNamespace(article_id="a2", evidence_role="candidate_link"),
        SimpleNamespace(article_id="a3", evidence_role="contradictory"),
        SimpleNamespace(article_id="a4", evidence_role="context"),
    ]
    articles = {
        "a1": SimpleNamespace(syndication_group="publisher-1", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="publisher-2", content_hash="h2", feed_summary=False),
        "a3": SimpleNamespace(syndication_group="publisher-3", content_hash="h3", feed_summary=False),
        "a4": SimpleNamespace(syndication_group="publisher-4", content_hash="h4", feed_summary=False),
    }
    assert independent_article_groups(evidence, articles) == {"publisher-1"}


def test_accepted_candidate_link_can_count_only_after_role_changes_to_supporting():
    evidence = [SimpleNamespace(article_id="a1", evidence_role="supporting")]
    articles = {"a1": SimpleNamespace(syndication_group="publisher-2", content_hash="h2", feed_summary=False)}
    assert independent_article_groups(evidence, articles) == {"publisher-2"}


def test_multiple_articles_from_same_publisher_do_not_count_as_independent():
    evidence = [
        SimpleNamespace(article_id="same-publisher-a", evidence_role="supporting"),
        SimpleNamespace(article_id="same-publisher-b", evidence_role="supporting"),
        SimpleNamespace(article_id="independent", evidence_role="supporting"),
    ]
    articles = {
        "same-publisher-a": SimpleNamespace(
            source_id="publisher-a", publisher="Publisher A",
            syndication_group="story-version-1", content_hash="h1", feed_summary=False,
        ),
        "same-publisher-b": SimpleNamespace(
            source_id="publisher-a", publisher="Publisher A",
            syndication_group="story-version-2", content_hash="h2", feed_summary=False,
        ),
        "independent": SimpleNamespace(
            source_id="publisher-b", publisher="Publisher B",
            syndication_group="story-version-3", content_hash="h3", feed_summary=False,
        ),
    }
    groups = independent_article_groups(evidence, articles)
    assert len(groups) == 2


def test_different_publishers_repeating_the_same_wire_story_count_as_one_group():
    evidence = [
        SimpleNamespace(article_id="publisher-a", evidence_role="supporting"),
        SimpleNamespace(article_id="publisher-b", evidence_role="supporting"),
    ]
    articles = {
        "publisher-a": SimpleNamespace(
            source_id="publisher-a", syndication_group="same-wire-copy",
            content_hash="h1", feed_summary=False,
        ),
        "publisher-b": SimpleNamespace(
            source_id="publisher-b", syndication_group="same-wire-copy",
            content_hash="h2", feed_summary=False,
        ),
    }
    assert len(independent_article_groups(evidence, articles)) == 1
