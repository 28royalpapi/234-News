from app.services.guest_discovery import _public_candidate_url
from app.services.guest_relations import (
    build_invitation_body,
    canonical_contact_hash,
    classify_guest_reply,
    is_public_https_source,
    validate_public_professional_email,
)

def test_reply_classifier_distinguishes_intents_without_confirming_booking():
    assert classify_guest_reply("", "I would be happy to join on Monday") [0] == "acceptance"
    assert classify_guest_reply("", "Can we move this to Wednesday?")[0] == "reschedule"
    assert classify_guest_reply("", "Please send more details")[0] == "request_information"
    assert classify_guest_reply("", "I am interested")[0] == "needs_human_review"
    assert classify_guest_reply("", "Please unsubscribe me")[0] == "unsubscribe"

def test_professional_contact_requires_public_source_classification_and_non_personal_domain():
    assert validate_public_professional_email("researcher@university.edu.ng", "public_professional")
    assert not validate_public_professional_email("researcher@gmail.com", "public_professional")
    assert not validate_public_professional_email("researcher@university.edu.ng", "official_institutional_route")

def test_public_source_requires_https_and_rejects_userinfo():
    assert is_public_https_source("https://university.edu.ng/staff/profile")
    assert not is_public_https_source("http://university.edu.ng/staff/profile")
    assert not is_public_https_source("https://user:pass@university.edu.ng/staff/profile")

def test_contact_hash_is_stable_and_normalized():
    assert canonical_contact_hash(" Example@University.edu.ng ") == canonical_contact_hash("example@university.edu.ng")

def test_invitation_is_transparent_and_does_not_claim_booking():
    text = build_invitation_body(
        guest_name="Dr Example", programme_name="The Big Conversation", topic="Security governance",
        selected_reason="Published work on public policy.", proposed_start="2026-12-14T19:00:00+01:00",
        timezone_name="Africa/Lagos", duration_minutes=20, meeting_format="remote",
        recording_notice="The conversation may be recorded after your explicit consent.",
    )
    assert "AI assistance" in text
    assert "No booking is confirmed" in text
    assert "Dr Example" in text

def test_guest_discovery_rejects_local_private_and_non_https_targets():
    assert not _public_candidate_url("http://university.edu.ng/staff")
    assert not _public_candidate_url("https://localhost/staff")
    assert not _public_candidate_url("https://127.0.0.1/private")
    assert not _public_candidate_url("https://192.168.1.20/private")
    assert not _public_candidate_url("https://internal.local/staff")



def test_guest_opt_out_and_hard_bounce_bypass_human_response_queue():
    from app.services.guest_relations import guest_reply_requires_human_review

    assert guest_reply_requires_human_review("acceptance")
    assert guest_reply_requires_human_review("needs_human_review")
    assert not guest_reply_requires_human_review("unsubscribe")
    assert not guest_reply_requires_human_review("bounce")
    assert classify_guest_reply("", "Please remove my email address from your list")[0] == "unsubscribe"


def test_hard_bounce_classifier_is_distinct_from_opt_out():
    assert classify_guest_reply("", "Delivery Status Notification: mailbox unavailable")[0] == "bounce"
    assert classify_guest_reply("", "Please stop emailing me")[0] == "unsubscribe"



def test_guest_reply_classifier_recognises_common_opt_out_wordings():
    cases = [
        "Please unsubscribe me.",
        "Please remove my email address from your list.",
        "Take me off your mailing list.",
        "Do not email me again.",
        "Please opt out my contact details.",
        "Stop contacting me.",
    ]
    for body in cases:
        assert classify_guest_reply("", body)[0] == "unsubscribe", body



def test_invitation_send_reconciliation_requires_manual_mail_system_check():
    from app.services.guest_relations import invitation_send_reconciliation_status
    import pytest

    with pytest.raises(ValueError, match="Only invitations in send-outcome review"):
        invitation_send_reconciliation_status("sending", "confirm_not_sent", True)
    with pytest.raises(ValueError, match="Only invitations in send-outcome review"):
        invitation_send_reconciliation_status("sent", "confirm_not_sent", True)
    assert invitation_send_reconciliation_status("send_uncertain", "confirm_sent", True) == "sent"
    with pytest.raises(ValueError, match="Check the sent mailbox"):
        invitation_send_reconciliation_status("queued", "confirm_sent", False)
    assert invitation_send_reconciliation_status("queued", "confirm_sent", True) == "sent"
    assert invitation_send_reconciliation_status("queued", "confirm_not_sent", True) == "approved_for_sending"


def test_invitation_send_reconciliation_rejects_unknown_decisions():
    from app.services.guest_relations import invitation_send_reconciliation_status
    import pytest
    with pytest.raises(ValueError, match="Choose confirm_sent"):
        invitation_send_reconciliation_status("queued", "retry_now", True)
