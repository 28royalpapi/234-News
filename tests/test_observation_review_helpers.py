from types import SimpleNamespace

from app.services.observation_review import (
    normalized_host,
    normalized_observation_value,
    observation_url_matches_source,
)


def test_numeric_observation_values_are_normalized_without_changing_the_measure():
    assert normalized_observation_value("₦ 1,250.00") == "1250"
    assert normalized_observation_value("USD 0.0500") == "0.05"
    assert normalized_observation_value("12.5 percent") == "12.5"
    assert normalized_observation_value("-0.0") == "0"
    assert normalized_observation_value("not a number") is None
    assert normalized_observation_value("12 MW") is None
    assert normalized_observation_value("") is None
    assert normalized_observation_value(None) is None


def test_source_url_host_matching_is_strict_and_web_only():
    assert normalized_host("HTTPS://WWW.Example.com:443/report") == "example.com"
    assert normalized_host("ftp://example.com/report") is None
    assert normalized_host("/relative/path") is None

    observation = SimpleNamespace(source_url="https://www.example.com/article")
    registered_source = SimpleNamespace(url="https://example.com/")
    unrelated_source = SimpleNamespace(url="https://other.example/")

    assert observation_url_matches_source(observation, registered_source) is True
    assert observation_url_matches_source(observation, unrelated_source) is False
