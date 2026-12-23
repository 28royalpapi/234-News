# Local deployment

## Requirements

- Docker Engine and Docker Compose plugin
- At least 4 GB RAM recommended for the browser crawler
- An internet connection for retrieving public publisher and institutional pages

## Start the local newsroom

1. Copy the example environment file:

   ~~~bash
   cp .env.example .env
   ~~~

2. Start the services:

   ~~~bash
   docker compose up --build -d
   ~~~

3. Open the public reader website at http://localhost:8000/.
4. Open the latest 24-hour source-reported news page at http://localhost:8000/news.
5. Open the existing newsroom operator dashboard at http://localhost:8000/operator.
6. Open the protected editor live-event desk at http://localhost:8000/operator/live.
7. A public event page is available at /live/{story_id} only while the event passes the current live-publication checks.
8. A source article page is available at /article/{article_id}, and category filters are available at /category/{category}.
7. Check the API at http://localhost:8000/api/health and API documentation at http://localhost:8000/docs.

The application seeds 13 programmes across all seven days, seven editorial themes, 12 research desks and the initial Nigerian source registry. It then creates upcoming programme occurrences and their T-24h, T-6h, T-2h, T-30m, on-air and after-broadcast tasks.

## Supabase connection

The repository contains a Supabase SQL migration at:

supabase/migrations/202612090001_initial_newsroom.sql

Apply it only to the dedicated 234 News Supabase project after confirming its project reference. The API connects using a server-side PostgreSQL connection string in DATABASE_URL. Do not place database passwords or service-role keys in frontend files or commit them to Git.

For a Supabase deployment, use the project's connection-pooler URL in transaction/session mode as appropriate for the hosting environment and keep credentials in the host's secret manager. The migration enables RLS and revokes direct anon and authenticated table access; the trusted server-side connection is the intended data path in this foundation build.

## Crawler behaviour

- Feed discovery checks RSS/Atom autodiscovery and common feed paths.
- Sitemap discovery is attempted when no usable feed is found.
- Robots rules are checked before fetching a source and its discovered article URLs.
- Trafilatura extracts static article text and metadata.
- Crawl4AI is attempted for pages with insufficient static extraction; Playwright is the secondary browser fallback.
- A feed summary is stored as a feed summary, not misrepresented as a complete article.
- Crawl errors and last successful retrievals are recorded per source.

No paid crawling/search API is required. The first source scan is deliberately limited; run ingestion again or use the API with a chosen source to expand coverage.

## Scheduling and live-broadcast monitoring

The FastAPI lifespan seeds missing programme occurrences and their research tasks for an eight-day horizon. Each occurrence receives the T-24h, T-6h, T-2h, T-30m, ON_AIR and AFTER_BROADCAST tasks. Additional ON_AIR_UPDATE tasks are created at ten-minute intervals while the programme is scheduled to be on air.

The scheduler uses Redis as a distributed lock. When Redis is unavailable, it skips that tick and leaves due work persisted rather than allowing multiple application instances to process the same queue concurrently. Keep Redis available in production and set REDIS_URL to the correct Redis service. Failed tasks are retried twice with bounded 2-minute and 4-minute delays; a third failed attempt is marked failed for operator review.

## Local AI provider

Evidence-cited research briefs use an optional self-hosted Ollama service. No paid LLM API is required.

1. Start the optional Ollama container:

   ~~~bash
   docker compose --profile local-ai up -d ollama
   ~~~

2. Pull a model appropriate for the host's memory and compute. Replace the placeholder with a model available in the Ollama library:

   ~~~bash
   docker compose exec ollama ollama pull <model-name>
   ~~~

3. Set these values in the server-side .env file:

   ~~~dotenv
   OLLAMA_BASE_URL=http://ollama:11434
   OLLAMA_MODEL=<model-name>
   OLLAMA_TIMEOUT_SECONDS=120
   ~~~

4. Restart the newsroom service:

   ~~~bash
   docker compose up -d --build newsroom
   ~~~

Leave OLLAMA_MODEL blank to disable AI synthesis. Crawling, candidate triage, evidence storage, scheduling and editorial controls continue to work without a model.

The brief generator supplies only retrieved article text and source metadata to the model. It removes syndicated duplicates from the input set and rejects summaries or key points that cite article IDs not supplied to the model. Output is stored as a draft requiring human editorial review. Citation validation is not independent fact verification: editors must inspect original sources before broadcast and must not treat model confidence labels as verification statuses.

## Security boundary

The compose file binds port 8000 to localhost. Keep the service behind authentication and HTTPS before exposing it to the public internet. Set a strong NEWSROOM_API_KEY for operator write actions. Supabase service-role keys must remain server-side only.

## Current implementation boundary

The repository contains the first newsroom foundation and the 234 News Supabase schema is active. The database stores the weekly timetable, upcoming programme occurrences, research checkpoints, desk assignments, findings, source articles, dossiers, visual candidates, timed rundowns, editorial decisions and programme archive snapshots.

The operator dashboard supports schedule/theme/desk/source edits, story dossier inspection, approve/hold/reject decisions and source-linked research review. An approval is blocked until the dossier is corroborated by two independent full-article source groups or confirmed by a registered primary source. Corrections and editorial decisions are retained in history. A programme can be archived only after its after-broadcast checkpoint, and the archive snapshot preserves the programme's research and production records.

### Hosted autonomous execution (Supabase)

The 234 News Supabase project now has a deployed `newsroom-worker` Edge Function and an active `pg_cron` job named `234-newsroom-autonomous-worker` scheduled every minute. The cron job invokes the worker through the Supabase Edge Runtime. The worker authenticates its invocation, maintains the rolling programme horizon, claims persisted due tasks, records each run, retries failed tasks with bounded backoff, and writes results to the database. This hosted worker does not depend on the operator opening the dashboard or keeping a personal computer online.

Operational verification on 11 December 2026: the Edge Function was upgraded to version 3; the cron schedule was confirmed active; successive invocations were recorded; a due task was claimed and completed with no task failures; that run attempted four sources, saved two articles, created 54 research findings and wrote five extractive research briefs. These figures are a point-in-time verification, not a guarantee that every future source or run will succeed. The worker retries transient HTTP/network failures once with bounded backoff, records failures and robots.txt blocks, and continues with other available sources rather than silently treating them as successful.

The hosted Edge worker uses direct HTTP/RSS/Atom/sitemap retrieval. The full Python service remains the richer local crawler path: Trafilatura extraction, Crawl4AI and Playwright browser fallback. The Edge worker does not currently execute those Python browser components. Do not describe a blocked source as crawled; record the block and continue with other sources.

### AI model execution

The worker currently has no configured Ollama inference endpoint. It therefore writes deterministic, source-linked extractive digests with status `extractive_review_required`; these are not generative AI analysis and do not establish truth. Existing briefs marked `awaiting_ai_model` remain explicitly pending. To enable generative desk briefs and narration, provision an always-on private Ollama-compatible inference host, then set `OLLAMA_BASE_URL` and `OLLAMA_MODEL` as Supabase Edge Function secrets (never commit them). A model host on an operator's laptop is not sufficient for unattended operation if that machine may be off. No commercial LLM key is required by the current provider interface.

### Dashboard and production application hosting

The FastAPI dashboard and complete operator API are implemented and tested in the repository and can be started with Docker Compose. They are not yet deployed as a public hosted operator application: no Vercel project is currently connected to this repository. The Supabase autonomous worker is hosted independently and continues to execute its scheduled jobs. Before exposing the dashboard, deploy the API behind HTTPS and operator authentication, provide its server-side database connection securely, and verify all dashboard actions against the production database. Do not expose service-role credentials or the worker secret to browser JavaScript.

**Live-data extraction remains partial.** The source-observation API stores values, units, reference periods and timestamps and classifies freshness, but automatic extraction of market quotes, regulator statistics and other structured data feeds is not yet running. Do not describe periodically published or manually entered observations as live.

**Visual research is candidate discovery, not automatic rights clearance.** Wikimedia Commons search supports still images and video metadata. Results remain unapproved until a human checks the specific file page, licence, attribution and whether the media depicts the event or is merely illustrative. Rundown segments include linked visual candidates and explicit rights holds where available; an empty visual search is a recorded gap.

RSS/Atom and sitemap discovery are used before browser fallback. The SearXNG and GDELT integrations remain optional future discovery connectors. News source RSS/sitemap availability is discovered at runtime rather than assumed, and an empty source result is recorded honestly.

Virtual presenters, voice synthesis, live interviews and social publishing remain intentionally outside this phase.



### Programme rundown readiness and approval

The operator dashboard exposes a rundown preflight and an auditable editor review. The preflight checks that segment durations match the programme slot, presenter narration meets its target word count, transitions are documented, each article reference belongs to a verified dossier and has full text (not a feed summary), every visual cue has a reviewed non-illustrative rights-cleared asset, and any interview/discussion segment has a confirmed booking, granted recording consent, editorial approval and technical readiness.

Use `GET /api/rundowns/{rundown_id}/readiness` to inspect blockers and `POST /api/rundowns/{rundown_id}/review` to record an approve, hold or reject decision. An approve action requires the five editor checklist confirmations as well as a clear automated preflight. A blocked approval is retained as an `approval_blocked` review with its blocker list; it does not change the rundown to approved. Review history is available at `GET /api/rundowns/{rundown_id}/review-history`.

The additive audit schema is `supabase/migrations/202612230005_rundown_editorial_review_audit.sql`. Apply it before using these endpoints against production. Editorial approval does not start the transmission: the actual broadcast stream, control-room checks and on-air authorisation remain separate.

### Related-report candidate review

The operator dashboard has a story-link review queue. A similarity score is only a suggestion to an editor. Before accepting a supporting/primary report, inspect the proposed article and the evidence already attached to the story. The backend requires an explicit independence acknowledgement and blocks feed summaries, short/incomplete extracts, registered-source host duplicates and known syndicated copies. Primary-role evidence is restricted to registered primary institutions/regulators. Context and contradictory evidence are stored under their own roles and do not count as independent support.

Accepting a candidate updates the evidence dossier and recomputes its verification state, but always leaves the story at `needs_review`; it does not publish or editorially approve the story. Rejections are attributed to a named editor and preserved in the candidate and editorial-decision history. The review queue is available at `GET /api/story-link-candidates` and decisions are submitted to `POST /api/story-link-candidates/{candidate_id}/review`.

Apply `supabase/migrations/202612230004_story_link_candidate_review.sql` as part of the backend release.

### Editorial review of broadcast visuals and structured figures

Before an image or video is reused in a broadcast, an editor must inspect its original source page, licence terms, attribution, story relevance and the media/event date (or explicitly record that the date is unavailable). Submit the decision through `POST /api/visual-assets/{asset_id}/review`. A decision is auditable; direct API updates cannot set `reuse_approved=true`. Changing licence/source/attribution metadata after approval revokes that clearance. Reuse permission is not proof that a picture depicts the event: illustrative assets remain labelled illustrative.

For structured numbers and observations, `GET /api/observations` shows publisher, source URL, publication/retrieval timestamps, freshness and review status. Use `POST /api/observations/{observation_id}/review` to record the editor and checks. Verification is limited to a single numeric value with unit and reference period, and the source URL must match its registered publisher. A registered primary institution/regulator may verify its own observation. Secondary reporting requires an exact matching numeric observation from another registered publisher, with the same metric, unit and reference period. All decisions are retained in a review history. The old no-payload `/verify` endpoint returns a conflict and cannot bypass the checks.

Apply the following additive migrations during the backend release:
- `supabase/migrations/202612230001_visual_asset_rights_review_audit.sql`
- `supabase/migrations/202612230002_source_observation_review_audit.sql`
- `supabase/migrations/202612230003_observation_provenance_fields.sql`

### Public latest-news reader

The public reader at /news presents source-reported items whose publication timestamp falls within the selected recent window and whose retrieval timestamp is recent. The default public page uses a 24-hour window, category filtering and headline/body/publisher search. It labels feed-summary-only records separately and links readers to the original publisher. It does not present an article as a verified or ongoing event. The homepage shows a three-item latest-report preview. Older or stale material is excluded from the current reader feed rather than passed off as current.

## Public live-edition website

The public homepage reads the live desk and programme schedule from the FastAPI public endpoints. It does not display the latest article list as if it were an ongoing event. Each public live event must have an approved dossier, a recognised verification status, sufficiently recent full-text evidence, and an explicit editor declaration that the event remains ongoing. Every declaration expires after five minutes; public reads repeat the evidence and approval checks.

The editor uses /operator/live and authenticates with the existing NEWSROOM_API_KEY via the X-Newsroom-Key header. Keep the key out of public HTML and browser-persistent storage. The normal operator dashboard remains at /operator.

For an authorised studio channel embed, set PUBLIC_LIVE_STREAM_URL in the server's environment to a supported HTTPS web-player URL (currently YouTube or Vimeo hosts are accepted by the homepage embed). Leave it blank until the broadcast player is genuinely configured. For an event-specific video feed, the editor can attach an HTTPS source to the event declaration; the public event page embeds supported YouTube/Vimeo event URLs or provides a safe external link for other HTTPS providers.

The live-event database schema is added in supabase/migrations/202612220001_live_event_publication_guard.sql. Apply this migration to the dedicated 234 News Supabase project as part of the backend release, then verify the FastAPI service's DATABASE_URL points to that same production database. A local Docker default database is separate from the hosted Supabase worker database; do not deploy the API against an empty local database and assume that it will read Supabase worker data.

The website and API changes in this feature are not publicly hosted by this repository's current configuration. Deploy the FastAPI container behind HTTPS, keep operator authentication enabled, apply database migrations, configure the stream only after a real licensed stream exists, and run the public/operator acceptance checks against the deployed application before announcing it.

## Visual media research

The first no-paid-key media discovery connector searches Wikimedia Commons through its public MediaWiki API. It retrieves original-file and file-page URLs, uploader timestamp, media type, and available creator/licence metadata. Commons metadata may be incomplete or free-text: the search endpoint therefore stores every result as an unapproved, illustrative candidate. It never marks a result cleared for broadcast automatically.

Before broadcast, an editor must inspect the Commons file page, the specific licence and its attribution conditions, the media's creation/event date where available, and its relevance to the current story. The uploaded file timestamp is not assumed to be the date the photograph or video was created. Each candidate retains its original file URL, file-page URL, creator field, licence URL and attribution note.

The MediaWiki API client includes a meaningful User-Agent and limits the number of results per request. It retries once after a 429 or 503 response, respecting Retry-After within a bounded wait.
