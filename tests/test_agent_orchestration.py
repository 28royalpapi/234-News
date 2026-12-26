from app.orchestration_models import (
    NewsroomAgent,
    AgentJob,
    AgentJobEvent,
    AgentWorkflowRun,
    AgentWorkflowStep,
    BroadcastMaster,
    BroadcastRelease,
    BroadcastPublication,
    LiveBroadcastSession,
    BroadcastEvent,
    OpsIncident,
    InterviewHostSession,
    InterviewHostMessage,
    InterviewEngineCandidate,
)


def test_department_agent_jobs_have_leases_idempotency_and_audit_events():
    assert NewsroomAgent.__tablename__ == "newsroom_agents"
    assert AgentJob.__table__.c.idempotency_key.unique is True
    assert AgentJob.__table__.c.lease_expires_at.nullable is True
    assert AgentJob.__table__.c.max_attempts.default.arg >= 1
    assert AgentJobEvent.__tablename__ == "agent_job_events"


def test_workflow_steps_are_separate_and_human_gates_are_explicit():
    assert AgentWorkflowRun.__tablename__ == "agent_workflow_runs"
    assert AgentWorkflowStep.__table__.c.requires_human_approval.default.arg is False
    assert AgentWorkflowStep.__table__.c.blocker.nullable is False


def test_broadcast_publication_has_distinct_website_and_youtube_destinations():
    assert BroadcastMaster.__tablename__ == "broadcast_masters"
    assert BroadcastRelease.__table__.c.approved_by.nullable is True
    assert BroadcastPublication.__table__.c.destination.nullable is False
    assert LiveBroadcastSession.__table__.c.youtube_stream_target_ciphertext.nullable is True
    assert BroadcastEvent.__tablename__ == "broadcast_events"


def test_ops_watchdog_and_interview_host_are_auditable_and_private():
    assert OpsIncident.__tablename__ == "ops_incidents"
    assert InterviewHostSession.__table__.c.consent_record_id.nullable is False
    assert InterviewHostMessage.__table__.c.cited_source_ids.default.arg == list
    assert InterviewEngineCandidate.__table__.c.enabled.default.arg is False
