from app.services.ollama import validate_brief_payload


def test_brief_rejects_a_source_id_not_in_the_retrieved_evidence_set():
    payload = {
        "summary": "The regulator issued a new directive.",
        "summary_source_ids": ["known-article", "invented-article"],
        "key_points": [],
        "open_questions": [],
        "conflicts": [],
    }
    try:
        validate_brief_payload(payload, {"known-article"})
    except ValueError as exc:
        assert "outside the supplied evidence set" in str(exc)
    else:
        raise AssertionError("Unseen article IDs must not be accepted")


def test_brief_keeps_only_cited_points_and_records_source_provenance():
    payload = {
        "summary": "The regulator published a new directive.",
        "summary_source_ids": ["article-1"],
        "key_points": [
            {"text": "The directive starts next month.", "source_ids": ["article-1"], "confidence": "medium"},
            {"text": "The policy will reduce costs.", "source_ids": [], "confidence": "high"},
        ],
        "open_questions": ["Has implementation funding been approved?"],
        "conflicts": [
            {"issue": "Publishers report different effective dates.", "source_ids": ["article-1"]}
        ],
    }
    result = validate_brief_payload(payload, {"article-1", "article-2"})
    assert "article-1" in result["source_article_ids"]
    assert len(result["key_points"]) == 1
    assert result["source_article_ids"] == ["article-1"]
    assert result["open_questions"] == ["Has implementation funding been approved?"]


def test_brief_requires_citations_for_summary():
    payload = {
        "summary": "This claim has no supporting citation.",
        "summary_source_ids": [],
        "key_points": [],
    }
    try:
        validate_brief_payload(payload, {"article-1"})
    except ValueError as exc:
        assert "must cite" in str(exc)
    else:
        raise AssertionError("Uncited summaries must be rejected")



async def test_local_brief_generation_is_disabled_without_model_configuration(monkeypatch):
    import app.services.ollama as ollama

    monkeypatch.setattr(ollama, "OLLAMA_MODEL", "")
    result = await ollama.generate_occurrence_briefs(None, "occurrence-not-used")
    assert result["enabled"] is False
    assert result["status"] == "not_configured"
    assert result["briefs_processed"] == 0
