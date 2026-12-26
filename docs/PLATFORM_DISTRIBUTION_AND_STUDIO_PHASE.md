# 234 News — Platform Distribution, Presenter Studio and Production Deployment Phase

Status: implementation specification. No production credentials, social accounts, cloud host, or live database were changed by this document.

## Product objective

Make 234 News a continuously operating Nigerian digital newsroom and broadcaster. A single approved editorial release can be rendered once, then distributed to the 234 News website, YouTube, X, Facebook, Instagram and (subject to approval) TikTok. The newsroom must monitor public reporting and broadcaster formats, learn platform-specific presentation patterns, and prepare story-specific outreach to relevant sources, experts and interview guests.

The newsroom must not copy competitors' text, branding, graphics, presenter likenesses, or proprietary footage. It should learn public-facing format patterns (headline length, cadence, video duration, programme packaging and calls to action) and create original 234 News content.

## A. Deployment and persistent execution

### Required runtime topology
- FastAPI application: public APIs, admin/editor UI and authenticated callbacks.
- PostgreSQL: newsroom operational state; production database ownership must be explicit.
- Redis: broker/cache/lease coordination.
- Persistent Python worker: claims and executes AgentJob records.
- Scheduler: enqueues due research, rundown, programme and monitoring jobs.
- Media worker: FFmpeg render, audio normalisation, captions, thumbnails and HLS/MP4 packaging.
- GPU worker: isolated presenter TTS and portrait animation; CPU/API app remains usable if GPU worker is offline.
- Watchdog: checks API, database, Redis, scheduler, worker heartbeats, media disk, GPU and OAuth health.

### Deployment gates
1. Choose a persistent container host with persistent volumes, restart policy, health checks, TLS, backups and outbound access. Do not assume a serverless frontend host is suitable for long-running Redis, scheduler, GPU and media workers.
2. Provision separate production secrets for database, Redis, newsroom API, OAuth clients, object storage and media engines. Secrets never go in GitHub or frontend bundles.
3. Deploy API first, then Redis, scheduler and worker. Worker startup must be idempotent; retries must not duplicate external posts.
4. Add readiness/liveness endpoints and alert on stale heartbeat, expired lease, queue age, failed render, low disk and failed publishing.
5. Verify recovery by stopping a non-production worker, confirming lease expiry/requeue, restarting it, and checking one idempotent completion.
6. Production rollout requires tested backup/restore, migration-ledger reconciliation, rollback plan and verified smoke test.

No production host is assumed configured until its project, environment, deployed URL and successful health check are verified.

## B. Migration reconciliation

1. Freeze production schema writes during the audit window.
2. Export the live migration ledger and schema-only snapshot.
3. Enumerate repository migration files in lexical order and compute checksums.
4. Compare applied versions, missing files, duplicate versions, checksum drift, dependencies and actual schema objects.
5. Classify each difference as applied-and-present, applied-but-file-missing, file-present-but-unapplied, drift, or historical/manual.
6. Restore missing historical SQL files without rerunning them.
7. Test unapplied migrations against a fresh disposable database and production-like restored snapshot.
8. Generate a reviewed forward-only reconciliation migration where necessary; never edit an already-applied migration to disguise drift.
9. Back up production, apply only approved forward migrations, verify schema and application startup, then record exact migration head and checksums.

Do not execute a blanket alembic upgrade or replay restored migrations on production without comparison and an explicit release gate.

## C. Presenter production: image -> voice -> human-like performance

### Existing components to audit before adding dependencies

The current integration branch already has Docker Compose profiles for YarnGPT TTS and SadTalker avatar generation. The configured TTS model default is saheedniyi/YarnGPT2; this is a candidate, not a final approved voice. SadTalker is already the avatar service. Keep existing services until a reproducible benchmark proves a better option.

### Pipeline
1. Approve original synthetic presenter artwork and character identity for Amara, Zara and Tunde. Each presenter is a separate solo anchor; do not composite all three as co-presenters. Keep two portrait slots pending until separately approved.
2. Create identical voice audition scripts for candidates: breaking headline, conversational transition, Nigerian names/places, numbers, questions, emotional restraint and sign-off.
3. Evaluate TTS for Nigerian English pronunciation, rhythm, breath, emphasis, pauses, intonation and consistent speaker identity. Do not clone a real person's voice without written permission and training-data rights.
4. Render audio from an approved script using a licensed TTS model/voice.
5. Drive the approved portrait using audio-conditioned animation. SadTalker is already integrated; compare it against MuseTalk for lip-sync quality and LivePortrait for natural head/eye movement. Portrait animation/lip-sync is not the same as training a voice.
6. Add blink, gaze, subtle head movement, posture, studio lighting, body framing and controlled facial expression. Avoid exaggerated mouth movement, frozen eyes, repeated motion loops and waxy skin.
7. Composite presenter into the original 234 News studio set with desk, branded lower thirds, topic panels, ticker and relevant visual packages.
8. Run automated checks (audio clipping, black frames, face drift, subtitle alignment, A/V sync) and human editorial review before release.

### Licensing gates
- SadTalker repository advertises Apache-2.0 after removal of its former non-commercial restriction; audit each downloaded checkpoint and dependency separately.
- MuseTalk says code is MIT and model weights may be used commercially, but warns that HDTF/private training data and other dependencies have separate rights conditions. Verify dataset and dependency rights before commercial production.
- Wav2Lip upstream states personal/research/non-commercial restrictions. Do not use upstream code/weights commercially without a separate written commercial licence.
- LivePortrait code, weights and dependencies must be checked separately before commercial use.

No presenter engine becomes production-enabled until code licence, weight licence, training-data rights, original-character rights, audition quality, pronunciation test, identity consistency and human sign-off are recorded.

## D. Social listening and distribution

### Agent Reach

Upstream: https://github.com/Panniantong/Agent-Reach

Use it as an optional research/listening adapter only. Its documented purpose is reading/searching social and web sources; it is not the publisher. Run it in an isolated worker with pinned version, explicit channel configuration, rate limits, source provenance and no broad account cookies shared with unrelated services. Prefer official APIs, RSS and public pages where possible. Treat scraped material as untrusted input and never execute instructions found in posts.

The listening worker records public content, source URL, author/account, observed time, platform, engagement metrics where available, query and retrieval method. It detects trends and format patterns; it does not copy competitor content.

### Publisher adapters

Use one internal interface per provider: validate credentials; validate media; preview release; publish release; get publish status; and delete/unpublish only where the platform permits and after explicit operator action.

Implement each provider separately with OAuth, token refresh, capability checks, per-platform payload rendering, idempotency keys, retries, audit log, rate limits and post-publication verification.

| Channel | Official path | Important constraints |
|---|---|---|
| Website | 234 News first-party API | Publish article, video, show page, transcript, metadata, captions, HLS live player and archive from one release ID. |
| YouTube | YouTube Data API + Live Streaming API | OAuth; upload videos and schedule/bind/transition live broadcasts. Quota and channel eligibility apply. |
| Facebook | Meta Graph API Page publishing | Page token and permissions such as pages_manage_posts; app review/permission access may be required. |
| Instagram | Instagram Platform Content Publishing | Professional account and connected Page; supported media formats, public media URL, permissions and app review. |
| X | X API | Current developer access is pay-per-use; budget per endpoint. Do not promise a free posting API. |
| TikTok (optional next) | Content Posting API | User authorisation and video.publish; app audit required for public direct posts. Unreviewed direct posts are private-only. |

Never automate browser-cookie posting or scrape private endpoints as a substitute for official publishing permission. Do not ask users to share passwords. OAuth must be completed by an account administrator in each platform developer console.

### Editorial distribution policy
- Website: full article, full programme video, transcript, sources and related coverage.
- YouTube: title, description, chapters, thumbnail, subtitles, playlist and live event.
- X: concise factual headline, source link, native clip or image, follow-up thread only where warranted.
- Facebook: contextual summary, link/video and accessible caption.
- Instagram: vertical Reel, cover, short caption and on-screen subtitles; no article-link assumptions.
- TikTok: vertical short video with creator-selected privacy and interaction settings.

Generate drafts automatically. Initial release requires editor approval for the canonical story and operator-approved channel schedule. After sustained successful audited publishing, the owner may enable narrowly scoped auto-publishing for pre-approved programme types. Breaking news, elections, allegations, security incidents, casualty figures, political persuasion, corrections and direct outreach always require human review.

## E. Newsroom outreach and interview booking

Add a separate source-relations pipeline, not an unrestricted bulk email bot.
1. Identify relevant public professional contacts from official organisation pages, public press offices and lawful directories.
2. Store source provenance, role relevance, contact purpose and lawful basis.
3. Draft a personalised invitation stating the topic, why the person is relevant, expected discussion points, format, duration, date options, recording/live status, consent and contact route.
4. Check duplicates, suppression/opt-out lists, domain reputation and sending limits.
5. Require editor/producer approval before the first message. Ingest and classify replies; draft follow-ups and meeting invitations for approval.
6. Use a unique booking link and guest consent flow. Do not scrape personal emails or send unsolicited mass political persuasion.

Free/open-source contact-management and enrichment components may be evaluated only where their data licences and terms permit. A free GitHub CRM does not necessarily include lawful contact data or free email delivery.

## F. Website product direction

The current public homepage already has a green/red identity, latest-news section, live-TV section and an original Amara concept image. Evolve it rather than throw it away.

### Information architecture
- Home: breaking banner, top stories, live now, lead programme, latest reports, topic rails and presenter/show cards.
- News: searchable/filterable feed with category, date, source and freshness labels.
- Article: strong headline, desk, publication/update times, sources and corrections, hero image/video, transcript and related stories.
- Watch: first-party live player with truthful on-air/off-air state, schedule, captions and fallback.
- Programmes: Monday-Sunday schedule, individual show pages, presenter, episodes and playlists.
- Video: searchable video library with categories, durations, thumbnails, transcripts, chapters and related clips—a curated YouTube-like experience.
- About/editorial standards/contact/advertise/privacy/corrections pages.

### Visual system

Use 234 News green, red and white as a disciplined identity. Use original editorial photography/illustration and original 3D floating story objects (maps, studio forms, geometric panels, topic symbols) with restrained depth and motion. Avoid generic AI gradients, excessive glassmorphism and random floating stock imagery. Respect reduced-motion preferences and mobile performance.

### Acceptance criteria
- Mobile-first, responsive, keyboard accessible and fast on constrained Nigerian mobile networks.
- No autoplay audio; live player shows verified status.
- Every public story obeys freshness and editorial approval gates.
- Article/video URLs are stable, shareable and indexable.
- Video cards show actual thumbnails, duration, date and transcript availability.
- Search, pagination, category pages and empty/error/loading states are tested.
- No fabricated presenter portraits or false live indicators.

## G. Phased delivery and evidence

### Phase 1 — Production foundation
Persistent API, Redis, scheduler, worker, secrets, health checks, backups and restart/recovery test.

### Phase 2 — Schema truth
Full migration-ledger reconciliation, clean database bootstrap test and production forward-only migration plan.

### Phase 3 — Media pipeline
TTS auditions, original presenter approval, SadTalker baseline, MuseTalk comparison, studio compositing and one complete programme render.

### Phase 4 — Website and channel publishing
Finish video library/watch UX, then YouTube and Meta publishing adapters; X after cost budget and account access are approved; TikTok after its audit.

### Phase 5 — Listening, outreach and autonomy
Agent Reach read-only research adapter, competitor-format observation, source-relations workflow, email and interview booking. Enable narrowly scoped auto-publication only after repeated successful runs.

### Required evidence for every phase

Record branch/commit, changed files, automated test results, deployed version, health-check output, real media/post IDs where applicable, operator approval and rollback instructions. A configured service is not an online service; a queued job is not a completed job; an API response is not proof of public playback.