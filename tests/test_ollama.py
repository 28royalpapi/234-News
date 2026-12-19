import json

import httpx

from app.services.ollama import validate_brief_payload
from app.services.llm_provider import OllamaStructuredProvider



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



def test_rundown_script_rejects_unknown_source_ids_and_oversized_narration():
    from app.services.ollama import validate_rundown_script

    payload = {
        "narration": "One short sourced line.",
        "source_article_ids": ["article-not-in-evidence"],
        "open_questions": [],
    }
    try:
        validate_rundown_script(payload, {"article-1"}, 20)
    except ValueError as exc:
        assert "outside the segment evidence set" in str(exc)
    else:
        raise AssertionError("Unseen source IDs must not be accepted")

    long_payload = {
        "narration": "word " * 60,
        "source_article_ids": ["article-1"],
        "open_questions": [],
    }
    try:
        validate_rundown_script(long_payload, {"article-1"}, 20)
    except ValueError as exc:
        assert "exceeds" in str(exc)
    else:
        raise AssertionError("Overlength narration must be rejected")


def test_rundown_script_accepts_only_supplied_full_text_sources():
    from app.services.ollama import validate_rundown_script

    result = validate_rundown_script(
        {
            "narration": "The regulator published its latest order, according to the retrieved article.",
            "source_article_ids": ["article-1"],
            "open_questions": ["What is the effective date?"],
        },
        {"article-1"},
        135,
    )
    assert result["source_article_ids"] == ["article-1"]
    assert result["word_count"] == 11



def test_each_specialist_desk_has_distinct_domain_reporting_guidance():
    from app.services.ollama import DESK_RESEARCH_GUIDANCE

    expected = {
        "nigerian-politics", "african-international", "energy-oil-gas",
        "electricity-infrastructure", "business-corporate", "financial-markets",
        "technology-ai", "science-innovation", "education-health",
        "agriculture-environment", "sports", "entertainment-culture",
    }
    assert set(DESK_RESEARCH_GUIDANCE) == expected
    assert any("upstream" in item for item in DESK_RESEARCH_GUIDANCE["energy-oil-gas"])
    assert any("actual generation" in item for item in DESK_RESEARCH_GUIDANCE["electricity-infrastructure"])
    assert any("delayed" in item for item in DESK_RESEARCH_GUIDANCE["financial-markets"])



def test_ai_research_evidence_deduplicates_by_both_syndication_and_full_text():
    from types import SimpleNamespace
    from app.services.dedup import deduplicate_reporting_items

    rows = [
        ("finding-a", SimpleNamespace(
            id="article-a", syndication_group="url-fingerprint-a",
            content_hash="same-full-text",
        ), "source-a"),
        # Different URL-derived group, but the full article text is identical.
        ("finding-b", SimpleNamespace(
            id="article-b", syndication_group="url-fingerprint-b",
            content_hash="same-full-text",
        ), "source-b"),
        # This row shares the skipped duplicate's syndication alias. The alias
        # must still be remembered so a transitive copy cannot be reintroduced.
        ("finding-c", SimpleNamespace(
            id="article-c", syndication_group="url-fingerprint-b",
            content_hash="edited-copy",
        ), "source-c"),
        ("finding-d", SimpleNamespace(
            id="article-d", syndication_group="url-fingerprint-d",
            content_hash="unique-full-text",
        ), "source-d"),
    ]

    selected = deduplicate_reporting_items(rows, lambda row: row[1])
    assert [row[1].id for row in selected] == ["article-a", "article-d"]


async def test_ollama_provider_uses_json_mode_and_parses_the_model_response():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({
                        "summary": "The official source published a new report.",
                        "summary_source_ids": ["article-1"],
                        "key_points": [],
                        "open_questions": [],
                        "conflicts": [],
                    })
                }
            },
        )

    provider = OllamaStructuredProvider(
        base_url="http://ollama-test:11434",
        model="qwen3.5:4b",
    )
    messages = [{"role": "system", "content": "Return cited JSON."}]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await provider.complete_json(client, messages, temperature=0.1)

    assert captured["url"] == "http://ollama-test:11434/api/chat"
    assert captured["payload"]["model"] == "qwen3.5:4b"
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["format"] == "json"
    assert captured["payload"]["messages"] == messages
    assert result["summary_source_ids"] == ["article-1"]


async def test_ollama_provider_rejects_non_object_model_output():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"content": json.dumps(["not", "an", "object"])}},
        )

    provider = OllamaStructuredProvider(
        base_url="http://ollama-test:11434",
        model="qwen3.5:4b",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        try:
            await provider.complete_json(client, [], temperature=0.1)
        except ValueError as exc:
            assert "JSON object" in str(exc)
        else:
            raise AssertionError("The provider must reject non-object responses")
