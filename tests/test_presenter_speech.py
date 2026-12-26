from presenter_engine.yarngpt.pronunciation import apply_pronunciation_overrides


def test_longer_phrase_override_takes_precedence_over_short_term():
    text = "I travelled to Port Harcourt and then to Harcourt."
    rules = [
        {"term": "Harcourt", "pronunciation_text": "HARK-court"},
        {"term": "Port Harcourt", "pronunciation_text": "PORT HAH-court"},
    ]
    assert apply_pronunciation_overrides(text, rules) == (
        "I travelled to PORT HAH-court and then to HARK-court."
    )


def test_pronunciation_override_is_case_insensitive_and_does_not_match_substrings():
    text = "LAGOS is not in the word Lagostown."
    rules = [{"term": "Lagos", "pronunciation_text": "Lay-goss"}]
    assert apply_pronunciation_overrides(text, rules) == (
        "Lay-goss is not in the word Lagostown."
    )


def test_invalid_pronunciation_rules_are_ignored_and_source_text_is_not_mutated():
    source = "The CBN announced a policy update."
    result = apply_pronunciation_overrides(source, [
        {"term": "CBN", "pronunciation_text": "see bee en"},
        {"term": "", "pronunciation_text": "bad"},
        {"term": "policy", "pronunciation_text": ""},
    ])
    assert source == "The CBN announced a policy update."
    assert result == "The see bee en announced a policy update."
