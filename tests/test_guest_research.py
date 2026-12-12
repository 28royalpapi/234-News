import pytest

from app.services.guest_research import (
    guest_research_messages,
    validate_guest_profile_payload,
)


def test_guest_profile_requires_source_backed_biography_and_credentials():
    ids = {"src-1", "src-2"}
    payload = {
        "biography": "A policy researcher whose work focuses on Nigeria's public institutions.",
        "biography_source_ids": ["src-1"],
        "relevance_source_ids": ["src-2"],
        "relevance_explanation": "The guest has published work directly related to the programme topic.",
        "qualifications": [{"text": "Holds a documented doctoral qualification.", "source_ids": ["src-1"]}],
        "professional_experience": [{"text": "Worked at a public policy institute.", "source_ids": ["src-2"]}],
        "published_work": [],
        "previous_public_interviews": [],
        "recommended_questions": [{"text": "What is the principal institutional barrier?", "source_ids": []}],
        "reporting_gaps": [{"text": "Current employment needs confirmation.", "source_ids": []}],
    }
    result = validate_guest_profile_payload(payload, ids)
    assert result["verification_status"] == "editor_review_required"
    assert result["qualifications"][0]["source_ids"] == ["src-1"]
    assert result["relevance_source_ids"] == ["src-2"]


def test_guest_profile_rejects_unknown_source_ids():
    payload = {
        "biography": "A researcher with a documented focus on energy policy in Nigeria.",
        "biography_source_ids": ["invented-source"],
        "relevance_explanation": "The work relates to the programme.",
    }
    with pytest.raises(ValueError, match="not supplied"):
        validate_guest_profile_payload(payload, {"src-1"})


def test_guest_profile_rejects_unsourced_qualifications():
    payload = {
        "biography": "A researcher with a documented focus on energy policy in Nigeria.",
        "biography_source_ids": ["src-1"],
        "relevance_source_ids": ["src-1"],
        "relevance_explanation": "The work relates to the programme.",
        "qualifications": [{"text": "Has a doctorate."}],
    }
    with pytest.raises(ValueError, match="at least one source"):
        validate_guest_profile_payload(payload, {"src-1"})


def test_guest_profile_prompt_uses_only_supplied_source_ids():
    messages = guest_research_messages(
        {"full_name": "Example Researcher"},
        [{"id": "src-1", "source_type": "official_profile", "source_url": "https://example.edu.ng/profile",
          "excerpt": "A public academic profile."}],
    )
    assert "Never invent qualifications" in messages[0]["content"]
    assert "src-1" in messages[1]["content"]
