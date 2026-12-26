from types import SimpleNamespace

from app.services.verification import (
    has_primary_source_evidence,
    independent_article_groups,
)


def test_corroboration_counts_two_full_independent_groups_only():
    evidence = [
        SimpleNamespace(article_id="a1", evidence_role="supporting"),
        SimpleNamespace(article_id="a2", evidence_role="supporting"),
        SimpleNamespace(article_id="a3", evidence_role="supporting"),
        SimpleNamespace(article_id="feed", evidence_role="supporting"),
    ]
    articles = {
        "a1": SimpleNamespace(syndication_group="wire-1", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="wire-1", content_hash="h2", feed_summary=False),
        "a3": SimpleNamespace(syndication_group="publisher-2", content_hash="h3", feed_summary=False),
        "feed": SimpleNamespace(syndication_group="feed-3", content_hash="h4", feed_summary=True),
    }
    assert independent_article_groups(evidence, articles) == {"syndication:wire-1", "syndication:publisher-2"}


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


def test_candidate_context_and_contradiction_links_do_not_corroborate_a_story():
    evidence = [
        SimpleNamespace(article_id="candidate", evidence_role="candidate_link"),
        SimpleNamespace(article_id="context", evidence_role="context"),
        SimpleNamespace(article_id="contradiction", evidence_role="contradiction"),
    ]
    articles = {
        "candidate": SimpleNamespace(syndication_group="source-a", content_hash="h1", feed_summary=False),
        "context": SimpleNamespace(syndication_group="source-b", content_hash="h2", feed_summary=False),
        "contradiction": SimpleNamespace(syndication_group="source-c", content_hash="h3", feed_summary=False),
    }
    assert independent_article_groups(evidence, articles) == set()



def test_two_articles_from_the_same_publisher_are_not_independent_groups():
    evidence = [
        SimpleNamespace(article_id="first", evidence_role="supporting",
                        source_url="https://www.example.com/story-one"),
        SimpleNamespace(article_id="second", evidence_role="supporting",
                        source_url="https://example.com/story-two"),
    ]
    articles = {
        "first": SimpleNamespace(syndication_group=None, content_hash="hash-one",
                                 feed_summary=False, publisher="Example News"),
        "second": SimpleNamespace(syndication_group=None, content_hash="hash-two",
                                  feed_summary=False, publisher="Example News"),
    }
    assert independent_article_groups(evidence, articles) == {"publisher:example.com"}


def test_syndicated_copies_are_one_group_even_when_published_on_different_domains():
    evidence = [
        SimpleNamespace(article_id="wire-a", evidence_role="supporting",
                        source_url="https://publisher-a.example/story"),
        SimpleNamespace(article_id="wire-b", evidence_role="supporting",
                        source_url="https://publisher-b.example/story"),
    ]
    articles = {
        "wire-a": SimpleNamespace(syndication_group="wire-original-123",
                                  content_hash="hash-a", feed_summary=False),
        "wire-b": SimpleNamespace(syndication_group="wire-original-123",
                                  content_hash="hash-b", feed_summary=False),
    }
    assert independent_article_groups(evidence, articles) == {
        "syndication:wire-original-123"
    }



def test_same_publisher_with_different_syndication_ids_is_still_one_group():
    evidence = [
        SimpleNamespace(article_id="first", evidence_role="supporting"),
        SimpleNamespace(article_id="second", evidence_role="supporting"),
        SimpleNamespace(article_id="third", evidence_role="supporting"),
    ]
    articles = {
        "first": SimpleNamespace(
            original_url="https://publisher-a.example/first",
            syndication_group="wire-one",
            feed_summary=False,
        ),
        "second": SimpleNamespace(
            original_url="https://publisher-a.example/second",
            syndication_group="wire-two",
            feed_summary=False,
        ),
        "third": SimpleNamespace(
            original_url="https://publisher-b.example/third",
            syndication_group="wire-two",
            feed_summary=False,
        ),
    }
    assert len(independent_article_groups(evidence, articles)) == 1


def test_connected_publisher_and_syndication_relationships_are_transitive():
    evidence = [
        SimpleNamespace(article_id="a1", evidence_role="supporting"),
        SimpleNamespace(article_id="a2", evidence_role="supporting"),
        SimpleNamespace(article_id="b1", evidence_role="supporting"),
    ]
    articles = {
        "a1": SimpleNamespace(
            original_url="https://publisher-a.example/one",
            syndication_group="wire-one",
            feed_summary=False,
        ),
        "a2": SimpleNamespace(
            original_url="https://publisher-a.example/two",
            syndication_group="wire-two",
            feed_summary=False,
        ),
        "b1": SimpleNamespace(
            original_url="https://publisher-b.example/three",
            syndication_group="wire-two",
            feed_summary=False,
        ),
    }
    assert len(independent_article_groups(evidence, articles)) == 1
