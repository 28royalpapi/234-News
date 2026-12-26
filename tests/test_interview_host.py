from app.interview_host_api import validate_interview_reply, _extract_article_ids
from app.models import RundownSegment
from app.orchestration_models import (
    InterviewEngineCandidate,
    InterviewEngineReview,
    InterviewHostMessage,
    InterviewHostSession,
)


def test_interview_host_rejects_malformed_model_response():
    result = validate_interview_reply("not json", {"article-a"})
    assert result["knowledge_status"] == "not_in_briefing"
    assert result["requires_human_follow_up"] is True
    assert result["cited_source_ids"] == []


def test_interview_host_rejects_citations_not_in_the_approved_rundown():
    raw = (
        '{"spoken_reply":"The result was 42 percent.",'
        '"knowledge_status":"supported",'
        '"cited_source_ids":["invented-source"],'
        '"follow_up_question":"","requires_human_follow_up":false}'
    )
    result = validate_interview_reply(raw, {"approved-source"})
    assert result["knowledge_status"] == "not_in_briefing"
    assert result["requires_human_follow_up"] is True
    assert result["cited_source_ids"] == []


def test_interview_host_requires_citations_for_supported_or_partial_facts():
    raw = (
        '{"spoken_reply":"The programme reports 42 percent.",'
        '"knowledge_status":"supported",'
        '"cited_source_ids":[],"follow_up_question":"Can you explain why?",'
        '"requires_human_follow_up":false}'
    )
    result = validate_interview_reply(raw, {"approved-source"})
    assert result["knowledge_status"] == "not_in_briefing"
    assert result["requires_human_follow_up"] is True


def test_interview_host_allows_nonfactual_conversation_without_citations():
    raw = (
        '{"spoken_reply":"Thank you for joining us. What would you like viewers to understand first?",'
        '"knowledge_status":"conversation","cited_source_ids":[],'
        '"follow_up_question":"What is the key point?","requires_human_follow_up":false}'
    )
    result = validate_interview_reply(raw, set())
    assert result["knowledge_status"] == "conversation"
    assert result["requires_human_follow_up"] is False


def test_interview_host_extracts_only_linked_article_identifiers():
    one = RundownSegment(id="s1", rundown_id="r1", position=1, title="A", duration_minutes=2,
                         evidence_refs=["article-a", {"article_id": "article-b"}, {"id": "article-c"}])
    two = RundownSegment(id="s2", rundown_id="r1", position=2, title="B", duration_minutes=2,
                         evidence_refs=[None, 123, {"other": "ignored"}])
    assert _extract_article_ids([one, two]) == {"article-a", "article-b", "article-c"}


def test_interview_host_models_are_disabled_until_reviewed():
    assert InterviewEngineCandidate.__table__.c.enabled.default.arg is False
    assert InterviewHostSession.__table__.c.status.default.arg == "active"
    assert InterviewHostMessage.__table__.c.requires_human_follow_up.default.arg is False
    assert InterviewEngineReview.__tablename__ == "interview_engine_reviews"
