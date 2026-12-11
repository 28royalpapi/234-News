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

**The hosted autonomous worker is not yet operational.** The current Supabase queue contains persisted programme tasks, but a continuously running FastAPI/Redis worker has not been deployed to a server. Do not treat queued tasks or dashboard research statuses as completed research. Run the Docker Compose stack on an always-on host, connect it to the 234 News Postgres database and Redis, set a strong NEWSROOM_API_KEY, and verify task processing before claiming continuous operation.

**Local AI is implemented but disabled until a model endpoint is configured.** OLLAMA_MODEL is blank by default; therefore no AI research briefs or presenter narration have been generated in the live database. The provider interface currently has a self-hosted Ollama adapter. Keep the model server private and use a model that the chosen host can actually run.

**Live-data extraction remains partial.** The source-observation API stores values, units, reference periods and timestamps and classifies freshness, but automatic extraction of market quotes, regulator statistics and other structured data feeds is not yet running. Do not describe periodically published or manually entered observations as live.

**Visual research is candidate discovery, not automatic rights clearance.** Wikimedia Commons search supports still images and video metadata. Results remain unapproved until a human checks the specific file page, licence, attribution and whether the media depicts the event or is merely illustrative. Rundown segments include linked visual candidates and explicit rights holds where available; an empty visual search is a recorded gap.

RSS/Atom and sitemap discovery are used before browser fallback. The SearXNG and GDELT integrations remain optional future discovery connectors. News source RSS/sitemap availability is discovered at runtime rather than assumed, and an empty source result is recorded honestly.

Virtual presenters, voice synthesis, live interviews and social publishing remain intentionally outside this phase.

## Visual media research

The first no-paid-key media discovery connector searches Wikimedia Commons through its public MediaWiki API. It retrieves original-file and file-page URLs, uploader timestamp, media type, and available creator/licence metadata. Commons metadata may be incomplete or free-text: the search endpoint therefore stores every result as an unapproved, illustrative candidate. It never marks a result cleared for broadcast automatically.

Before broadcast, an editor must inspect the Commons file page, the specific licence and its attribution conditions, the media's creation/event date where available, and its relevance to the current story. The uploaded file timestamp is not assumed to be the date the photograph or video was created. Each candidate retains its original file URL, file-page URL, creator field, licence URL and attribution note.

The MediaWiki API client includes a meaningful User-Agent and limits the number of results per request. It retries once after a 429 or 503 response, respecting Retry-After within a bounded wait.
