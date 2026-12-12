# 234 News Guest Relations and Interview Management

Guest Relations is an integrated department of 234 News, not a separate application. It shares the newsroom's programme catalogue and occurrence records. Guest identities, professional sources, credentials, contact routes, invitations, response history, interviews, meeting events and fallback records are stored in the dedicated 234 News database.

## Implemented foundation in this branch

### Guest discovery and professional research
- A public-source discovery adapter uses self-hosted SearXNG when `SEARXNG_BASE_URL` is configured.
- Candidate pages are fetched over public HTTPS, checked against robots.txt, and extracted with Trafilatura. Local/private network destinations, social profile sites and non-public pages are rejected.
- Relevance scores are search hints, not proof of expertise. Candidates are saved with source URLs, excerpts and explicit unverified status.
- Candidate contact emails must be public professional addresses. Personal mailbox providers are rejected, the email must be visible on a cited page, and the contact's source URL must be part of the stored guest record. Do not guess or infer an address.
- A local-LLM guest profile endpoint constructs a source-bound research prompt and rejects biography/credential claims that cite unknown sources. Profiles remain `editor_review_required`; the LLM never upgrades qualifications to verified.
- This is not a fully automated autonomous discovery/research service until SearXNG and the local model are configured on a persistent host.

### Invitations and mailbox
- Invitation copy is prepared using the guest, programme, topic, selection rationale, WAT time, duration, format and recording notice. It identifies 234 News and discloses AI assistance.
- Each email requires a separate editor approval. No bulk campaign mode is enabled.
- SMTP uses STARTTLS and records only SMTP acceptance as `sent`; it does not claim actual delivery.
- Same guest/contact invitations are rate-limited to one in 30 days. The do-not-contact register is checked before drafting/sending; unsubscribe replies add suppression.
- TLS IMAP reads unread messages and matches an invitation's message ID/reference chain. Unmatched messages remain unread for human triage.
- Reply classification is deterministic. It is a triage hint and not a final booking decision. Human review is recorded separately. The mailbox poll is a manual operator action, not a persistent background IMAP daemon.

### Scheduling and fallback
- Interview proposals link the specific guest, invitation, programme, proposed time and a prepared fallback segment.
- The system checks for overlapping appointments. A general "interested" reply does not confirm a booking.
- The editor reviews a reply, records exact guest availability against that proposal, then explicitly confirms one of those exact times.
- A separate PostgreSQL `pg_cron` job (`234-news-interview-fallbacks`) runs every minute. Its `SECURITY DEFINER` function activates an existing prepared fallback only after an explicitly confirmed and editor-approved interview has passed its grace period, a real ready/active meeting room exists, guest participants are tracked, and no guest remains connected. A disconnected guest receives a reconnection grace period measured from the last departure, never earlier than the scheduled start plus grace. Activation ends the meeting room, revokes guest links, marks attendance absent and writes a meeting audit event. The SQL function has been exercised against synthetic no-show, connected-guest and reconnection-grace cases inside rolled-back transactions; the scheduled job has also recorded a successful execution. The production guest/interview tables remain empty, so no real guest event has been processed yet.
- A meeting can be created only after an exact booking and editorial approval.

### LiveKit meeting adapter and browser entry points
- A provider abstraction is present, with a self-hosted LiveKit Python SDK adapter. Jitsi is not wired and is not represented as working.
- When LiveKit is configured, the API can create a private room, generate high-entropy one-time guest links (only token hashes are stored), hold participants until producer admission, issue short-lived room-scoped guest and producer tokens, record participant join/leave webhooks and revoke access when the room is ended.
- Browser pages are included for guests and producers. They provide video/audio join and microphone/camera/leave controls.
- Recording is deliberately OFF. No egress/recording, speech transcription or transcript archive pipeline has been deployed.
- The LiveKit web client is pinned in the guest/producer page. For public deployment, serve static assets from the same trusted HTTPS domain and ensure the LiveKit media endpoint uses WSS. Keep API keys and secrets server-side.
- Code and schema are not proof of a live conference service: no 234 News LiveKit server is configured, no public domain/ports/TURN are set up and no two-person end-to-end meeting test has passed.

## Enable public-source guest discovery

Install and secure a self-hosted SearXNG instance. Set this private server-side variable:

```dotenv
SEARXNG_BASE_URL=http://searxng:8080
```

The endpoint refuses to run if it is not configured. Search results are research leads, not verified biographies. An editor must inspect source material before relying on any credential or sending an invitation.

## Enable guest email

Configure server-side values in the host's secret manager or private `.env`; never add them to browser JavaScript or Git:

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

The service needs a real domain, mail server or relay, correctly configured MX/SPF/DKIM/DMARC, TLS, IP reputation, monitoring, backups and maintenance. Mailcow is an option to evaluate, not a free or deployed mail service. The SMTP adapter can also be replaced without redesigning guest records.

## Enable self-hosted LiveKit

Configure these secrets only on the FastAPI host:

```dotenv
MEETING_PROVIDER=livekit
LIVEKIT_API_URL=https://<your-livekit-domain>
LIVEKIT_PUBLIC_URL=wss://<your-livekit-domain>
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
APP_PUBLIC_URL=https://<your-234-news-domain>
```

Production requires HTTPS for the server API endpoint and WSS for browser media. Self-hosted deployment also needs DNS, TLS termination, open firewall ports, UDP media connectivity and TURN planning for networks that block direct media. Use the official LiveKit self-hosting guide before exposing rooms publicly. Keep webhook signature verification enabled. Test from at least two separate networks before inviting real guests.

## Database and security

The guest schema and access tables are applied to the dedicated 234 News Supabase project. Guest and contact tables have RLS enabled; direct `anon` and `authenticated` table access is revoked. The trusted FastAPI backend uses a server-side database connection. In production, set `NEWSROOM_API_KEY`, HTTPS and a secure host. Keep database credentials, SMTP passwords and LiveKit secrets out of frontend code and Git.

Local SQLite development does not automatically create the PostgreSQL Guest Relations tables. Use the Guest Relations Supabase migrations against the PostgreSQL database configured in `DATABASE_URL`. The migrations in `supabase/migrations` must remain in sync with the live database schema.

## Current deployment boundary

The Guest Relations schema is live in Supabase and this branch contains the integrated API/dashboard and adapter code. However:
- This feature branch/PR has not been merged to `main`.
- The FastAPI API/dashboard is not publicly deployed.
- SearXNG, SMTP, IMAP, Ollama and LiveKit are not configured on an always-on 234 News host.
- No guest contact records or invitations have been created or sent.
- No real human-to-human meeting has been tested.
- No recording or transcription has been enabled.

The Supabase Edge worker can continue its scheduled research while the user is offline, but it does not run the Python Guest Relations adapters, browser crawler, local LLM, SMTP/IMAP listener or LiveKit server. These require a persistent service host.

## AI interviewer and presenter boundaries

Guest profile generation is source-cited local-LLM assistance and remains subject to editorial review. The interview reply classifier is deterministic, not an AI interviewer. A genuine interviewer needs real-time streaming audio, speech recognition, conversation memory, model reasoning, turn-taking, TTS, latency measurements and human testing against unexpected answers. The broadcast-presenter and interview-presenter animation modes, synthetic faces, voice identity and Nigerian English/Pidgin/Yoruba/Igbo/Hausa speech are separate later work. No language fluency or naturalness should be claimed without testing representative speakers.

## Operator API

Under `/api/guest-relations`:
- `GET /summary`, `GET /discover`, `GET /guests`, `GET /guests/{id}`, `POST /guests`, `POST /guests/{id}/research`
- `GET /invitations`, `POST /invitations`, `POST /invitations/{id}/approve-send`
- `POST /mailbox/poll`, `POST /responses/ingest`, `GET /responses`, `POST /responses/{id}/review`, `POST /responses/{id}/time-options`
- `GET /interviews`, `POST /interviews`, `POST /interviews/{id}/confirm`, `POST /interviews/{id}/attendance`, `POST /interviews/{id}/editorial-approval`
- `POST /interviews/{id}/meeting-room`, `GET /meeting-rooms`, `GET /meeting-rooms/{id}/guests`, `POST /meeting-rooms/{id}/admit/{guest_id}`, `POST /meeting-rooms/{id}/producer-link`, `POST /meeting-rooms/{id}/end`
- `POST /public/meeting-access/{code}/token`, `GET /guest/interview/{code}`, `GET /producer/interview/{room_id}`, `POST /webhooks/livekit`

The implementation retains audit history for relationships, response reviews, booking and meeting events. The public guest join link contains a random access code; only its hash is stored. A producer's temporary room token is a bearer credential and must only be shared with the assigned producer.
