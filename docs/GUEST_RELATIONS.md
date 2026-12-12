# 234 News Guest Relations

Guest Relations is an integrated department of the existing newsroom. It uses the same programme catalogue, programme occurrences and editorial controls.

## Foundation now in the repository

- Source-backed guest records, source/credential provenance, public contact routes and relationship history.
- Guest candidates can be searched through a self-hosted SearXNG instance, then checked and saved by an editor. The ranking is a keyword relevance hint, not a credential verification.
- Guest profiles store source evidence and keep qualifications unverified until editorial review.
- Invitation drafts are personalised and disclose AI assistance, programme, topic, date, duration and recording notice.
- Invitations require individual editor approval. The SMTP adapter uses STARTTLS and does not call SMTP acceptance "delivered".
- A TLS-only IMAP adapter reads unread replies that reference a stored invitation Message-ID. Unmatched messages are left unread. Responses are classified and logged, but every response remains subject to review.
- An expression of interest is not a booking. Booking requires an explicit acceptance and a separately recorded exact time.
- Interview records, availability windows, briefings, questions, attendance states, consent records, transcript/claim archive tables and programme fallback records are persisted.
- A guest may be marked absent only after a confirmed start time and the configured grace period; the fallback must already exist.

## Enable public-source guest discovery

Install and secure a self-hosted SearXNG instance. Set the private server-side environment variable:

```dotenv
SEARXNG_BASE_URL=http://searxng:8080
```

The discovery adapter requests public HTTPS pages only, checks robots.txt and uses Trafilatura. It does not bypass authentication or paywalls. Results are research leads, not verified biographies. An editor must inspect the source before saving a candidate or asserting a qualification. Email candidates are restricted to publicly visible professional-style addresses from the page's own institutional domain; personal mailbox domains are rejected.

## Enable one-to-one guest email

Configure server-side SMTP and IMAP credentials in the host's secret store or private `.env`. Never place them in the browser, repository or a client-visible variable.

```dotenv
GUEST_SMTP_HOST=
GUEST_SMTP_PORT=587
GUEST_SMTP_USER=
GUEST_SMTP_PASSWORD=
GUEST_SMTP_FROM=
GUEST_RELATIONS_REPLY_TO=
GUEST_IMAP_HOST=
GUEST_IMAP_PORT=993
GUEST_IMAP_USER=
GUEST_IMAP_PASSWORD=
GUEST_IMAP_MAILBOX=INBOX
```

SMTP sends only after the individual invitation's `approve-send` action. The server enforces public-professional contact checks, a 30-day same-contact frequency limit and the do-not-contact register. SMTP acceptance is recorded as `sent`; actual delivery requires a delivery-status notification or mailbox evidence. Replies are currently polled through the operator endpoint `POST /api/guest-relations/mailbox/poll`; it is not an always-running IMAP daemon until a persistent host and scheduled worker are configured.

Do not enable a campaign-wide unrestricted send mode. Mailcow remains an optional infrastructure evaluation, not a deployed component. A real self-hosted mail service needs a domain, correct MX/SPF/DKIM/DMARC, TLS, IP reputation, server storage and maintenance. Open-source software does not make reliable email delivery infrastructure free or automatic.

## Current meeting and recording boundary

The database foundation stores meeting rooms, participants, events, consent records, recordings and transcripts. The current PR does **not** deploy LiveKit or Jitsi, issue guest room tokens, provide the complete embedded meeting UI, or pass a real two-person meeting test. No recording or transcription service is enabled. Recording must remain disabled until the relevant consent records are granted and the recording infrastructure is implemented and tested.

The attendance and fallback API provides the control path, but live automatic presence detection requires a deployed meeting provider and verified participant webhooks. Without those, the system cannot reliably distinguish a late guest from a disconnected guest and must not autonomously mark someone absent.

## Local and hosted database requirements

The Guest Relations API uses the 234 News PostgreSQL schema. Apply the Guest Relations migrations to the database used by the FastAPI process. Guest tables have RLS enabled and no browser-role policies; direct `anon` and `authenticated` access is revoked. The operator API uses a trusted server-side database connection and must be protected by `NEWSROOM_API_KEY` in production.

The migration is applied to the dedicated 234 News Supabase project. The FastAPI application and the operator dashboard are still not publicly hosted. The Supabase Edge worker does not run the Python SearXNG/Trafilatura crawler, SMTP/IMAP process, LiveKit server or local LLM.

## AI interview and virtual presenter

The reply rules in this foundation are deterministic classifications, not generative AI. A real AI Guest Researcher needs the private inference service configured; the future AI interviewer needs streaming audio, speech recognition, conversation state, a local model, speech synthesis and tested turn-taking. Broadcast and interview animation modes, a synthetic presenter identity and Nigerian-language speech must be evaluated with real speech samples. No native-language fluency is assumed until measured.

## API surface

The operator API is under `/api/guest-relations`:
- `GET /summary`, `GET /discover`, `GET /guests`, `GET /guests/{id}`
- `POST /guests`, `POST /invitations`, `GET /invitations`
- `POST /invitations/{id}/approve-send`, `POST /mailbox/poll`, `POST /responses/ingest`
- `POST /interviews`, `GET /interviews`, `POST /interviews/{id}/confirm`, `POST /interviews/{id}/attendance`

Every contact, response, booking and editorial state change should be auditable. Guest contact details remain server-only.
