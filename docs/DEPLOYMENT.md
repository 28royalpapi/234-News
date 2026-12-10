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
- Different source websites are retrieved concurrently with a bounded limit (INGESTION_CONCURRENCY, default 3, maximum 8); database writes are applied serially after retrieval to avoid sharing a SQLAlchemy session across concurrent tasks.

No paid crawling/search API is required. The first source scan is deliberately limited; run ingestion again or use the API with a chosen source to expand coverage.

## Desk research workflow

The programme scheduler creates a research assignment for each relevant specialist desk. At the scheduled research stages, the newsroom ingests the configured public sources and runs deterministic keyword triage against the retrieved articles. Candidate findings are stored with the desk, article, publisher/source URL, extraction method, publication/retrieval timestamps, matched terms, relevance score and syndication group.

- GET /api/assignments lists scheduled desk assignments and candidate counts.
- GET /api/assignments/{assignment_id}/findings returns source-linked article candidates for an assignment.
- POST /api/assignments/{assignment_id}/refresh refreshes candidate triage using already retrieved material.
- A candidate is not a verified claim. An editor must inspect the original source and attach claim-level evidence to a story dossier before verification or publication.
- Assignments can be marked completed by an operator; later refreshes do not reopen completed assignments.

This is a deterministic research triage layer, not an LLM-powered reporter. It does not independently confirm facts, create quotations, or write broadcast scripts.

## Local AI provider

AI synthesis is not automatically switched on. To use a local Ollama instance, set OLLAMA_BASE_URL and OLLAMA_MODEL in the server environment. If not configured, the system continues to ingest and preserve evidence but does not invent scripts, claims or verification statuses.

## Security boundary

The compose file binds port 8000 to localhost. Keep the service behind authentication and HTTPS before exposing it to the public internet. Set a strong NEWSROOM_API_KEY for operator write actions. Supabase service-role keys must remain server-side only.

## Current limitations

This is the foundation milestone, not the complete broadcasting platform. Human editorial approval, AI synthesis, live interviews, virtual presenters and social publishing are not claimed as implemented. News source RSS/sitemap availability is discovered at runtime rather than assumed. An empty source result is recorded honestly.

## Visual media research

The first no-paid-key media discovery connector searches Wikimedia Commons through its public MediaWiki API. It retrieves original-file and file-page URLs, uploader timestamp, media type, and available creator/licence metadata. Commons metadata may be incomplete or free-text: the search endpoint therefore stores every result as an unapproved, illustrative candidate. It never marks a result cleared for broadcast automatically.

Before broadcast, an editor must inspect the Commons file page, the specific licence and its attribution conditions, the media's creation/event date where available, and its relevance to the current story. The uploaded file timestamp is not assumed to be the date the photograph or video was created. Each candidate retains its original file URL, file-page URL, creator field, licence URL and attribution note.

The MediaWiki API client includes a meaningful User-Agent and limits the number of results per request. It retries once after a 429 or 503 response, respecting Retry-After within a bounded wait.
