from __future__ import annotations

import hashlib
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid
from datetime import datetime, timezone
from urllib.parse import urlsplit

PERSONAL_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.co.uk", "outlook.com", "hotmail.com",
    "live.com", "icloud.com", "protonmail.com", "proton.me", "aol.com",
}

def canonical_contact_hash(value: str) -> str:
    return hashlib.sha256((value or "").strip().casefold().encode("utf-8")).hexdigest()

def is_public_https_source(url: str) -> bool:
    try:
        parsed = urlsplit(url.strip())
        return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
    except (TypeError, ValueError):
        return False

def validate_public_professional_email(value: str, classification: str) -> bool:
    email = (value or "").strip().casefold()
    if classification != "public_professional" or len(email) > 254:
        return False
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return False
    domain = email.rsplit("@", 1)[1]
    return domain not in PERSONAL_EMAIL_DOMAINS

def classify_guest_reply(subject: str, body: str) -> tuple[str, float]:
    text = f"{subject or ''} {body or ''}".casefold()
    patterns = [
        ("unsubscribe", r"\b(unsubscribe|remove me|remove (?:my )?(?:email|e-mail|address|contact details)|take me off (?:your )?(?:mailing|email|contact) list|opt[ -]?out|do not contact|don't contact|do not email|don't email|stop emailing|stop contacting)\b", 0.99),
        ("bounce", r"\b(undeliverable|delivery status notification|mailbox unavailable|address not found)\b", 0.98),
        ("decline", r"\b(unable to participate|cannot participate|can't participate|not available|decline|regret to inform|won't be able)\b", 0.94),
        ("reschedule", r"\b(reschedule|move (?:this|it|the interview|our conversation)|change the date|another day|different time|postpone)\b", 0.92),
        ("delegate", r"\b(colleague|representative|someone from our organisation|someone from our organization|delegate|instead of me)\b", 0.88),
        ("meeting_format_question", r"\b(zoom|teams|meet link|video call|phone call|in person|in-person)\b", 0.84),
        ("request_information", r"\b(more information|send more details|what are the questions|agenda|format|recorded|recording)\b", 0.86),
        ("acceptance", r"\b(happy to join|happy to participate|pleased to join|accept the invitation|i accept|looking forward to joining)\b", 0.93),
    ]
    for label, pattern, confidence in patterns:
        if re.search(pattern, text):
            return label, confidence
    # "Interested" is deliberately not treated as a booking or firm acceptance.
    return "needs_human_review", 0.35

def build_invitation_body(
    *, guest_name: str, programme_name: str, topic: str, selected_reason: str,
    proposed_start: str, timezone_name: str, duration_minutes: int, meeting_format: str,
    recording_notice: str,
) -> str:
    return (
        f"Dear {guest_name},\n\n"
        f"234 News would like to invite you to contribute to {programme_name}.\n\n"
        f"Proposed discussion: {topic}\n"
        f"Why we approached you: {selected_reason}\n"
        f"Proposed date and time: {proposed_start} ({timezone_name})\n"
        f"Expected duration: {duration_minutes} minutes\n"
        f"Format: {meeting_format.replace('_', ' ')}\n\n"
        f"{recording_notice.strip()}\n\n"
        "Please reply to this message to discuss availability or request further information. "
        "No booking is confirmed until both you and the newsroom explicitly agree on the date and time.\n\n"
        "This invitation is issued by 234 News Guest Relations. AI assistance may be used to "
        "prepare research and correspondence; it does not represent a human employee.\n\n"
        "Kind regards,\n234 News Guest Relations"
    )

def send_smtp_message(*, recipient: str, subject: str, body: str) -> str:
    host = os.getenv("GUEST_SMTP_HOST", "").strip()
    username = os.getenv("GUEST_SMTP_USER", "").strip()
    password = os.getenv("GUEST_SMTP_PASSWORD", "")
    sender = os.getenv("GUEST_SMTP_FROM", "").strip()
    port = int(os.getenv("GUEST_SMTP_PORT", "587"))
    if not all((host, username, password, sender)):
        raise RuntimeError("Guest SMTP is not configured; invitation remains unsent.")
    if not validate_public_professional_email(recipient, "public_professional"):
        raise ValueError("Only a source-backed public professional email can receive an invitation.")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
    reply_to = os.getenv("GUEST_RELATIONS_REPLY_TO", "").strip()
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=25) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(username, password)
        server.send_message(message)
    # SMTP acceptance is recorded as sent, never as recipient delivery.
    return message["Message-ID"]



def guest_reply_requires_human_review(intent: str) -> bool:
    """Opt-outs and delivery failures are actioned immediately, not queued for approval."""
    return intent not in {"unsubscribe", "bounce"}



def invitation_send_reconciliation_status(
    current_status: str, decision: str, mail_system_checked: bool
) -> str:
    """Only release an uncertain SMTP attempt after a human checks the mail system."""
    if current_status not in {"send_uncertain", "queued"}:
        raise ValueError("Only invitations in send-outcome review can be reconciled.")
    if decision not in {"confirm_sent", "confirm_not_sent"}:
        raise ValueError("Choose confirm_sent or confirm_not_sent.")
    if not mail_system_checked:
        raise ValueError("Check the sent mailbox or provider logs before reconciling this attempt.")
    return "sent" if decision == "confirm_sent" else "approved_for_sending"
