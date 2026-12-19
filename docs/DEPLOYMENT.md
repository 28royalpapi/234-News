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

3. Open the dashboard at http://localhost:8000.
4. Check the API at http://localhost:8000/api/health and API documentation at http://localhost:8000/docs.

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

Evidence-cited research briefs use a self-hosted Ollama service. No paid LLM inference API is required. The Ollama container is optional and stores downloaded model files in the persistent `ollama-data` Docker volume.

1. Start the Ollama service:

   ~~~bash
   docker compose --profile local-ai up -d ollama
   ~~~

   Wait until it is healthy:

   ~~~bash
   docker compose ps ollama
   ~~~

2. Pull a model appropriate for the host's available memory and CPU/GPU. A practical first evaluation target is `qwen3.5:4b`; Ollama lists its model files at approximately 3.3–4.0 GB. Model-file size is not the full runtime memory requirement. Check host resources before pulling it. Smaller Qwen3.5 variants are available when the host cannot support the 4B model. See the [official Ollama Qwen3.5 model tags](https://ollama.com/library/qwen3.5/tags).

   ~~~bash
   docker compose exec ollama ollama pull qwen3.5:4b
   docker compose exec ollama ollama list
   ~~~

3. Configure the same model name in the server-side `.env` file:

   ~~~dotenv
   OLLAMA_BASE_URL=http://ollama:11434
   OLLAMA_MODEL=qwen3.5:4b
   OLLAMA_TIMEOUT_SECONDS=120
   ~~~

4. Restart the newsroom application:

   ~~~bash
   docker compose up -d --build newsroom
   ~~~

5. Open the operator dashboard's research readiness section. `GET /api/research-readiness` checks whether Ollama is reachable and whether the configured model is actually installed. The dashboard should report **ready**, not merely configured, before AI research is treated as available.

Leave `OLLAMA_MODEL` blank to intentionally disable AI synthesis. Crawling, candidate triage, evidence storage, scheduling and editorial controls continue to work without a model. The Ollama container's health check confirms that the local service responds; the separate research-readiness check confirms that the requested model is present.

The brief generator supplies only retrieved article text and source metadata to the model. It removes syndicated duplicates from the input set and rejects summaries or key points that cite article IDs not supplied to the model. Output is stored as a draft requiring human editorial review. Citation validation is not independent fact verification: editors must inspect original sources before broadcast and must not treat model confidence labels as verification statuses. Before production use, editors should compare generated drafts with the original source articles and reject unsupported claims.

## Security boundary

The compose file binds port 8000 to localhost. Keep the service behind authentication and HTTPS before exposing it to the public internet. Set a strong NEWSROOM_API_KEY for operator write actions. Supabase service-role keys must remain server-side only.

## Current implementation boundary

The repository contains the first newsroom foundation and the 234 News Supabase schema is active. The database stores the weekly timetable, upcoming programme occurrences, research checkpoints, desk assignments, findings, source articles, dossiers, visual candidates, timed rundowns, editorial decisions and programme archive snapshots.

The operator dashboard supports schedule/theme/desk/source edits, story dossier inspection, approve/hold/reject decisions and source-linked research review. An approval is blocked until the dossier is corroborated by two independent full-article source groups or confirmed by a registered primary source. Corrections and editorial decisions are retained in history. A programme can be archived only after its after-broadcast checkpoint, and the archive snapshot preserves the programme's research and production records.

### Hosted autonomous execution (Supabase)

The 234 News Supabase project now has a deployed `newsroom-worker` Edge Function and an active `pg_cron` job named `234-newsroom-autonomous-worker` scheduled every minute. The cron job invokes the worker through the Supabase Edge Runtime. The worker authenticates its invocation, maintains the rolling programme horizon, claims persisted due tasks, records each run, retries failed tasks with bounded backoff, and writes results to the database. This hosted worker does not depend on the operator opening the dashboard or keeping a personal computer online.

Operational verification on 13 December 2026: the `newsroom-worker` is deployed as version 12 and the `234-newsroom-autonomous-worker` cron remains active every minute. The worker's CBN structured-data collector successfully polled two official CBN JSON feeds and inserted 42 source-native observations across the NFEM daily rate series and the CBN USD central-rate table. The newsroom also imported seven observations from the CBN Monetary Policy Communiqué No. 165, dated 24 November 2026, after inspecting the original PDF page containing the domestic indicators. A separate query confirmed 52 source observations in total at that audit point: 42 official API-feed records, seven manual CBN-communiqué imports and three article-extracted records, with zero editor-verified. These are point-in-time checks, not a guarantee that every future source or request will succeed.

The hosted Edge worker uses direct HTTP/RSS/Atom/sitemap retrieval. The full Python service remains the richer local crawler path: Trafilatura extraction, Crawl4AI and Playwright browser fallback. The Edge worker does not currently execute those Python browser components. Do not describe a blocked source as crawled; record the block and continue with other sources.

### AI model execution

The worker currently has no configured Ollama inference endpoint. It therefore writes deterministic, source-linked extractive digests with status `extractive_review_required`; these are not generative AI analysis and do not establish truth. Existing briefs marked `awaiting_ai_model` remain explicitly pending. To enable generative desk briefs and narration, provision an always-on private Ollama-compatible inference host, then set `OLLAMA_BASE_URL` and `OLLAMA_MODEL` as Supabase Edge Function secrets (never commit them). A model host on an operator's laptop is not sufficient for unattended operation if that machine may be off. No commercial LLM key is required by the current provider interface.

### Dashboard and production application hosting

The FastAPI dashboard and complete operator API are implemented and tested in the repository and can be started with Docker Compose. They are not yet deployed as a public hosted operator application: no Vercel project is currently connected to this repository. The Supabase autonomous worker is hosted independently and continues to execute its scheduled jobs. Before exposing the dashboard, deploy the API behind HTTPS and operator authentication, provide its server-side database connection securely, and verify all dashboard actions against the production database. Do not expose service-role credentials or the worker secret to browser JavaScript.

**Structured source ingestion is operational for the two CBN JSON feeds; overall structured-observation acceptance is NOT COMPLETE.** The hosted worker polls `https://www.cbn.gov.ng/api/GetAllNFEM_Rates` and `https://www.cbn.gov.ng/api/GetAllExchangeRatesGRAPH` no more than once per hour. NFEM weighted-average/high/low/closing/simple-average values are stored as separate metrics from the CBN currency-table USD central rate. The CBN PDF communiqué import added October 2026 headline inflation (14.06%), core inflation (10.78%), food inflation (19.13%), composite PMI (53.2 points), external reserves (US$54.02 billion as of 17 November 2026), import cover (10.26 months) and the 23.00% monetary policy rate. These seven values are explicitly labelled `manual_source_import`; they are not reported as an automated feed. Every observation records its acquisition method, publisher source URL, publication-date precision, retrieval time, unit and reference period. Poll state and errors are stored in `source_observation_feed_state`; operators can inspect it at the authenticated `GET /api/observation-feeds` endpoint and in the dashboard's Official structured data feeds panel. All newly imported records use `verified_at = null`. The editorial review endpoint requires a named human editor to check the source page, metric label, unit and period; secondary-source figures also require an independent registered publisher. The wider requirement remains NOT COMPLETE: NBS, NUPRC, NERC, NGX and other primary feeds are not yet operational, and no observation has been editor-verified.

**Visual research is candidate discovery, not automatic rights clearance.** Wikimedia Commons search supports still images and video metadata. Results remain unapproved until a human checks the specific file page, licence, attribution and whether the media depicts the event or is merely illustrative. Rundown segments include linked visual candidates and explicit rights holds where available; an empty visual search is a recorded gap.

RSS/Atom and sitemap discovery are used before browser fallback. The SearXNG and GDELT integrations remain optional future discovery connectors. News source RSS/sitemap availability is discovered at runtime rather than assumed, and an empty source result is recorded honestly.

Virtual presenters, voice synthesis, live interviews and social publishing remain intentionally outside this phase.

## Visual media research

The first no-paid-key media discovery connector searches Wikimedia Commons through its public MediaWiki API. It retrieves original-file and file-page URLs, uploader timestamp, media type, and available creator/licence metadata. Commons metadata may be incomplete or free-text: the search endpoint therefore stores every result as an unapproved, illustrative candidate. It never marks a result cleared for broadcast automatically.

Before broadcast, an editor must inspect the Commons file page, the specific licence and its attribution conditions, the media's creation/event date where available, and its relevance to the current story. The uploaded file timestamp is not assumed to be the date the photograph or video was created. Each candidate retains its original file URL, file-page URL, creator field, licence URL and attribution note.

The MediaWiki API client includes a meaningful User-Agent and limits the number of results per request. It retries once after a 429 or 503 response, respecting Retry-After within a bounded wait.
