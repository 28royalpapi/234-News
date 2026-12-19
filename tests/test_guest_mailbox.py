from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timezone

from app.services.guest_mailbox import parse_reply_message

def test_parse_reply_message_extracts_thread_subject_and_plain_text():
    message = EmailMessage()
    message["Message-ID"] = "<reply-1@example.org>"
    message["In-Reply-To"] = "<invitation-1@example.org>"
    message["Subject"] = "Re: 234 News interview"
    message["Date"] = format_datetime(datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc))
    message.set_content("Thank you. I would be happy to join.\n\nOn Friday, 234 News wrote:\n> Original invitation")
    parsed = parse_reply_message(message.as_bytes(), "12")
    assert parsed is not None
    assert parsed.uid == "12"
    assert parsed.thread_id == "<invitation-1@example.org>"
    assert parsed.subject == "Re: 234 News interview"
    assert "happy to join" in parsed.body
    assert "Original invitation" not in parsed.body

def test_mailbox_message_without_known_reply_thread_is_ignored():
    message = EmailMessage()
    message["Message-ID"] = "<new-thread@example.org>"
    message["Subject"] = "Unrelated message"
    message.set_content("Hello 234 News")
    assert parse_reply_message(message.as_bytes(), "13") is None
