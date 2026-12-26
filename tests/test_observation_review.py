from types import SimpleNamespace

import pytest

from app.services.observation_review import (
    latest_observation_review_summary,
    normalized_host,
    normalized_observation_value,
    observation_url_matches_source,
)


def test_numeric_observation_values_normalize_grouping_and_currency():
    assert normalized_observation_value("1,455.00") == "1455"
    assert normalized_observation_value("₦ 1,455") == "1455"
    assert normalized_observation_value("12.50%") == "12.5"


@pytest.mark.parametrize("value", ["", "1.2 million", "N/A", "12 MW per plant", "1/2026"])
def test_non_scalar_observation_values_cannot_be_verified(value):
    assert normalized_observation_value(value) is None


def test_observation_source_must_match_registered_source_host():
    source = SimpleNamespace(url="https://www.cbn.gov.ng/")
    matching = SimpleNamespace(source_url="https://cbn.gov.ng/statistics/latest")
    spoofed = SimpleNamespace(source_url="https://cbn.gov.ng.example.net/statistics")
    assert observation_url_matches_source(matching, source)
    assert not observation_url_matches_source(spoofed, source)


def test_normalized_host_rejects_non_web_and_invalid_urls():
    assert normalized_host("https://www.example.com/data") == "example.com"
    assert normalized_host("javascript:alert(1)") is None
    assert normalized_host("not a URL") is None


def test_latest_observation_review_summary_counts_all_reviews_and_keeps_newest():
    latest = SimpleNamespace(observation_id="obs-1", decision="verified", created_at="2026-12-23")
    older = SimpleNamespace(observation_id="obs-1", decision="rejected", created_at="2026-12-22")
    other = SimpleNamespace(observation_id="obs-2", decision="rejected", created_at="2026-12-23")
    result = latest_observation_review_summary([latest, older, other])
    assert result["obs-1"]["latest_review"] is latest
    assert result["obs-1"]["review_count"] == 2
    assert result["obs-2"]["latest_review"] is other
