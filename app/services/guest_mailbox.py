from __future__ import annotations

import imaplib
import os
import re
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email import message_from_bytes
from email.header import decode_header, make_header
from email.policy import default
from email.utils import parsedate_to_datetime


@dataclass(frozen=True)
class GuestReplyMessage:
    uid: str
    message_id: str
    thread_id: str
    references: tuple[str, ...]
    subject: str
    body: str
    received_at: datetime


def _decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, UnicodeError, TypeError):
        return value


def _message_body(message) -> str:
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.get_content_type() != "text/plain":
            continue
        if part.get_content_disposition() == "attachment":
            continue
        try:
            content = part.get_content()
        except (LookupError, UnicodeError, AttributeError):
            payload = part.get_payload(decode=True) or b""
            content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        text = str(content or "")
        # Keep the original answer but trim obvious quoted history.
        text = re.split(r"(?im)^\s*(?:On .{5,200}wrote:|From:\s|-{2,}\s*Original Message\s*-{2,})", text, maxsplit=1)[0]
        return text.strip()[:20000]
    return ""


def parse_reply_message(raw: bytes, uid: str) -> GuestReplyMessage | None:
    message = message_from_bytes(raw, policy=default)
    message_id = str(message.get("Message-ID") or "").strip()
    in_reply_to = str(message.get("In-Reply-To") or "").strip()
    references_header = str(message.get("References") or "").strip()
    references = tuple(re.findall(r"<[^>]+>", references_header))
    thread_id = in_reply_to or (references[-1] if references else "")
    if not thread_id or not _message_body(message):
        return None
    raw_date = message.get("Date")
    try:
        received = parsedate_to_datetime(raw_date) if raw_date else datetime.now(timezone.utc)
        if received.tzinfo is None:
            received = received.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        received = datetime.now(timezone.utc)
    return GuestReplyMessage(
        uid=uid,
        message_id=message_id,
        thread_id=thread_id,
        references=references,
        subject=_decode_header_value(message.get("Subject")),
        body=_message_body(message),
        received_at=received,
    )


def fetch_unread_guest_replies(limit: int = 30) -> tuple[list[GuestReplyMessage], object]:
    host = os.getenv("GUEST_IMAP_HOST", "").strip()
    username = os.getenv("GUEST_IMAP_USER", "").strip()
    password = os.getenv("GUEST_IMAP_PASSWORD", "")
    port = int(os.getenv("GUEST_IMAP_PORT", "993"))
    mailbox = os.getenv("GUEST_IMAP_MAILBOX", "INBOX").strip() or "INBOX"
    if not all((host, username, password)):
        raise RuntimeError("Guest IMAP is not configured; incoming replies have not been polled.")
    if port != 993:
        raise RuntimeError("Only implicit-TLS IMAP on port 993 is supported by this adapter.")
    client = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context())
    try:
        client.login(username, password)
        status, _ = client.select(mailbox, readonly=False)
        if status != "OK":
            raise RuntimeError("Could not select the configured guest-relations mailbox.")
        status, data = client.uid("search", None, "UNSEEN")
        if status != "OK":
            raise RuntimeError("Could not list unread guest-relations messages.")
        uids = (data[0] or b"").split()[-max(1, min(limit, 100)):]
        output: list[GuestReplyMessage] = []
        for uid in uids:
            status, fetched = client.uid("fetch", uid, "(RFC822)")
            if status != "OK":
                continue
            raw = next((part[1] for part in fetched if isinstance(part, tuple) and isinstance(part[1], bytes)), None)
            if not raw:
                continue
            parsed = parse_reply_message(raw, uid.decode("ascii", errors="replace"))
            if parsed:
                output.append(parsed)
        return output, client
    except Exception:
        try:
            client.logout()
        except Exception:
            pass
        raise


def mark_guest_reply_seen(client, uid: str) -> None:
    status, _ = client.uid("store", uid.encode("ascii"), "+FLAGS", "(\\Seen)")
    if status != "OK":
        raise RuntimeError("Guest reply was processed but its mailbox read flag could not be updated.")
