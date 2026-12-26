from app.services.news_priority import score_news_urgency


def test_kidnapping_is_top_priority():
    result = score_news_urgency("Gunmen kidnap schoolchildren in northern Nigeria")
    assert result["score"] == 100
    assert result["tier"] == "critical"


def test_terrorism_and_armed_attacks_are_critical():
    assert score_news_urgency("Boko Haram attack reported in Borno")["tier"] == "critical"
    assert score_news_urgency("Bomb explosion damages public building")["score"] == 96


def test_public_emergency_is_promoted_above_routine_news():
    emergency = score_news_urgency("State declares emergency after major flood")
    routine = score_news_urgency("Technology company announces product update")
    assert emergency["score"] > routine["score"]
    assert emergency["tier"] == "high"


def test_security_category_is_priority_but_not_automatically_critical():
    result = score_news_urgency("Police issue an update", category="security")
    assert result["score"] == 70
    assert result["tier"] == "high"


def test_routine_security_word_in_compound_is_not_false_trigger():
    assert score_news_urgency("Cybersecurity startup raises funding")["score"] == 0


def test_scoring_does_not_claim_verification():
    result = score_news_urgency("Kidnapping report")
    assert "verified" not in result["tier"]
    assert result["reason"]
