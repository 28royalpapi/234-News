from types import SimpleNamespace

from app.services.verification import (
    has_primary_source_evidence,
    independent_article_groups,
    canonical_publisher_host,
    shares_reporting_group,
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


def test_candidate_links_context_and_contradictions_do_not_count_as_corroboration():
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
    assert independent_article_groups(evidence, articles) == {"syndication:publisher-1"}


def test_accepted_candidate_can_count_only_after_editor_changes_its_role_to_supporting():
    evidence = [
        SimpleNamespace(article_id="a1", evidence_role="supporting"),
        SimpleNamespace(article_id="a2", evidence_role="candidate_link"),
    ]
    articles = {
        "a1": SimpleNamespace(syndication_group="publisher-1", content_hash="h1", feed_summary=False),
        "a2": SimpleNamespace(syndication_group="publisher-2", content_hash="h2", feed_summary=False),
    }
    assert independent_article_groups(evidence, articles) == {"syndication:publisher-1"}
    evidence[1].evidence_role = "supporting"
    assert independent_article_groups(evidence, articles) == {"syndication:publisher-1", "syndication:publisher-2"}



def test_distinct_source_registry_rows_on_same_publisher_host_are_not_independent():
    first = SimpleNamespace(
        id="ngx-library", source_id="source-a", syndication_group="hash-a",
        content_hash="hash-a", feed_summary=False,
        original_url="https://www.ngxgroup.com/market/report-a",
    )
    second = SimpleNamespace(
        id="ngx-news", source_id="source-b", syndication_group="hash-b",
        content_hash="hash-b", feed_summary=False,
        original_url="https://ngxgroup.com/market/report-b",
    )
    assert canonical_publisher_host(first.original_url) == "ngxgroup.com"
    assert shares_reporting_group(first, second)
    evidence = [
        SimpleNamespace(article_id="first", evidence_role="supporting"),
        SimpleNamespace(article_id="second", evidence_role="supporting"),
    ]
    assert len(independent_article_groups(evidence, {"first": first, "second": second})) == 1


def test_same_syndication_family_across_different_hosts_is_not_independent():
    first = SimpleNamespace(
        id="first", syndication_group="shared-wire-item", content_hash="hash-a",
        feed_summary=False, original_url="https://publisher-a.example/news",
    )
    second = SimpleNamespace(
        id="second", syndication_group="shared-wire-item", content_hash="hash-b",
        feed_summary=False, original_url="https://publisher-b.example/news",
    )
    assert shares_reporting_group(first, second)


def test_different_hosts_and_distinct_syndication_fingerprints_remain_independent():
    first = SimpleNamespace(
        id="first", syndication_group="hash-a", content_hash="hash-a",
        feed_summary=False, original_url="https://publisher-a.example/story",
    )
    second = SimpleNamespace(
        id="second", syndication_group="hash-b", content_hash="hash-b",
        feed_summary=False, original_url="https://publisher-b.example/story",
    )
    evidence = [
        SimpleNamespace(article_id="first", evidence_role="supporting"),
        SimpleNamespace(article_id="second", evidence_role="supporting"),
    ]
    assert not shares_reporting_group(first, second)
    assert len(independent_article_groups(evidence, {"first": first, "second": second})) == 2


def test_feed_summary_does_not_create_a_shared_publisher_block():
    full_text = SimpleNamespace(
        id="full", syndication_group="full-hash", content_hash="full-hash",
        feed_summary=False, original_url="https://publisher.example/story",
    )
    feed = SimpleNamespace(
        id="feed", syndication_group="feed-hash", content_hash="feed-hash",
        feed_summary=True, original_url="https://publisher.example/feed-summary",
    )
    assert not shares_reporting_group(full_text, feed)



def test_same_registered_source_id_is_not_independent_even_when_urls_differ():
    first = SimpleNamespace(
        id="a", source_id="same-source", syndication_group="hash-a",
        content_hash="hash-a", feed_summary=False,
        original_url="https://data.publisher.example/report-a",
    )
    second = SimpleNamespace(
        id="b", source_id="same-source", syndication_group="hash-b",
        content_hash="hash-b", feed_summary=False,
        original_url="https://news.publisher-mirror.example/report-b",
    )
    assert shares_reporting_group(first, second)
    evidence = [
        SimpleNamespace(article_id="a", evidence_role="supporting"),
        SimpleNamespace(article_id="b", evidence_role="supporting"),
    ]
    assert len(independent_article_groups(evidence, {"a": first, "b": second})) == 1



def test_identical_full_text_across_different_hosts_is_not_independent():
    first = SimpleNamespace(
        id="first", source_id="publisher-a",
        syndication_group="url-fingerprint-a",
        content_hash="identical-full-text-fingerprint",
        feed_summary=False, original_url="https://publisher-a.example/story",
    )
    second = SimpleNamespace(
        id="second", source_id="publisher-b",
        syndication_group="url-fingerprint-b",
        content_hash="identical-full-text-fingerprint",
        feed_summary=False, original_url="https://publisher-b.example/story",
    )
    assert shares_reporting_group(first, second)
    evidence = [
        SimpleNamespace(article_id="first", evidence_role="supporting"),
        SimpleNamespace(article_id="second", evidence_role="supporting"),
    ]
    assert len(independent_article_groups(evidence, {"first": first, "second": second})) == 1


def test_original_publisher_host_links_a_syndicated_copy_to_its_origin():
    original = SimpleNamespace(
        id="original", source_id="publisher-a",
        syndication_group="url-a", content_hash="text-a",
        feed_summary=False, original_url="https://publisher-a.example/story",
    )
    republished = SimpleNamespace(
        id="republished", source_id="publisher-b",
        syndication_group="url-b", content_hash="text-b",
        feed_summary=False, original_url="https://publisher-b.example/rewrite",
        original_publisher_url="https://www.publisher-a.example/story",
    )
    assert shares_reporting_group(original, republished)


def test_supporting_and_primary_links_require_explicit_editor_independence_check():
    from app.services.verification import require_editorial_independence_confirmation
    import pytest

    with pytest.raises(ValueError, match="copied or syndicated"):
        require_editorial_independence_confirmation("accept", "supporting", False)
    with pytest.raises(ValueError, match="copied or syndicated"):
        require_editorial_independence_confirmation("accept", "primary", False)

    require_editorial_independence_confirmation("accept", "supporting", True)
    require_editorial_independence_confirmation("accept", "context", False)
    require_editorial_independence_confirmation("accept", "contradictory", False)
    require_editorial_independence_confirmation("reject", "supporting", False)


def test_same_publisher_label_with_case_and_punctuation_variants_is_not_independent():
    first = SimpleNamespace(
        id="publisher-report-a", source_id="source-a",
        publisher="Channels Television",
        syndication_group="url-a", content_hash="text-a",
        feed_summary=False, original_url="https://www.channelstv.com/story-a",
    )
    second = SimpleNamespace(
        id="publisher-report-b", source_id="source-b",
        publisher="CHANNELS-TELEVISION",
        syndication_group="url-b", content_hash="text-b",
        feed_summary=False, original_url="https://news.example-mirror.com/story-b",
    )
    assert shares_reporting_group(first, second)
    evidence = [
        SimpleNamespace(article_id="a", evidence_role="supporting"),
        SimpleNamespace(article_id="b", evidence_role="supporting"),
    ]
    assert len(independent_article_groups(evidence, {"a": first, "b": second})) == 1


def test_unresolved_contradictory_evidence_blocks_story_approval():
    from app.services.verification import approval_allowed, has_contradictory_evidence

    evidence = [
        SimpleNamespace(article_id="primary-report", evidence_role="primary"),
        SimpleNamespace(article_id="conflicting-report", evidence_role="contradictory"),
    ]
    articles = {
        "primary-report": SimpleNamespace(source_id="regulator", feed_summary=False),
        "conflicting-report": SimpleNamespace(source_id="publisher", feed_summary=False),
    }
    sources = {
        "regulator": SimpleNamespace(authority_level="primary", source_type="regulator"),
        "publisher": SimpleNamespace(authority_level="secondary", source_type="news_publisher"),
    }
    assert has_contradictory_evidence(evidence)
    assert not approval_allowed("confirmed_by_primary_evidence", evidence, articles, sources)


def test_story_without_unresolved_contradiction_can_pass_primary_evidence_gate():
    from app.services.verification import approval_allowed

    evidence = [SimpleNamespace(article_id="primary-report", evidence_role="primary")]
    articles = {
        "primary-report": SimpleNamespace(source_id="regulator", feed_summary=False),
    }
    sources = {
        "regulator": SimpleNamespace(authority_level="primary", source_type="regulator"),
    }
    assert approval_allowed("confirmed_by_primary_evidence", evidence, articles, sources)


def test_derive_story_status_keeps_disputed_until_all_conflicts_are_resolved():
    from app.services.verification import derive_story_verification_status

    evidence = [
        SimpleNamespace(article_id="a", evidence_role="primary"),
        SimpleNamespace(article_id="b", evidence_role="contradictory"),
    ]
    articles = {
        "a": SimpleNamespace(source_id="regulator", feed_summary=False),
        "b": SimpleNamespace(source_id="publisher", feed_summary=False),
    }
    sources = {
        "regulator": SimpleNamespace(authority_level="primary", source_type="regulator"),
        "publisher": SimpleNamespace(authority_level="secondary", source_type="news_publisher"),
    }
    assert derive_story_verification_status(evidence, articles, sources) == "disputed"
    evidence[1].evidence_role = "context"
    assert derive_story_verification_status(evidence, articles, sources) == "confirmed_by_primary_evidence"


def test_derive_story_status_requires_two_independent_groups_for_corroboration():
    from app.services.verification import derive_story_verification_status

    evidence = [
        SimpleNamespace(article_id="a", evidence_role="supporting"),
        SimpleNamespace(article_id="b", evidence_role="supporting"),
    ]
    articles = {
        "a": SimpleNamespace(
            source_id="source-a", publisher="Publisher A", syndication_group="a",
            content_hash="a", feed_summary=False, original_url="https://a.example/story",
        ),
        "b": SimpleNamespace(
            source_id="source-b", publisher="Publisher B", syndication_group="b",
            content_hash="b", feed_summary=False, original_url="https://b.example/story",
        ),
    }
    assert derive_story_verification_status(evidence, articles, {}) == "corroborated"
    evidence.pop()
    assert derive_story_verification_status(evidence, articles, {}) == "developing"
