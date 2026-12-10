from types import SimpleNamespace

from app.services.evidence import article_evidence_matches


def test_evidence_requires_matching_canonical_article_url_and_quote():
    article = SimpleNamespace(
        canonical_url="https://publisher.example/story",
        original_url="https://publisher.example/story?utm_source=feed",
        text="The Central Bank announced a new monetary policy framework.",
    )
    assert article_evidence_matches(
        article,
        "https://publisher.example/story?utm_medium=newsletter",
        "The Central Bank announced a new monetary policy framework.",
    )


def test_evidence_rejects_unrelated_url_even_when_quote_matches():
    article = SimpleNamespace(
        canonical_url="https://publisher.example/story",
        original_url="https://publisher.example/story",
        text="The Central Bank announced a new monetary policy framework.",
    )
    assert not article_evidence_matches(
        article,
        "https://different.example/story",
        "The Central Bank announced a new monetary policy framework.",
    )


def test_evidence_rejects_excerpt_not_found_in_stored_article():
    article = SimpleNamespace(
        canonical_url="https://publisher.example/story",
        original_url="https://publisher.example/story",
        text="The Central Bank announced a new monetary policy framework.",
    )
    assert not article_evidence_matches(
        article,
        "https://publisher.example/story",
        "The president announced a new election date.",
    )


def test_evidence_accepts_whitespace_and_punctuation_normalization():
    article = SimpleNamespace(
        canonical_url="https://publisher.example/story",
        original_url="https://publisher.example/story",
        text="NERC approved a new tariff, effective January 1.",
    )
    assert article_evidence_matches(
        article,
        "https://publisher.example/story",
        "NERC approved a new tariff effective January 1",
    )
