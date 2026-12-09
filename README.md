# 234 Newsroom

A Nigerian-first, evidence-backed newsroom operations platform. All editorial scheduling uses **Africa/Lagos (WAT)**.

## First implementation milestone

- Editable programme timetable and seven distinct weekly themes.
- Twelve specialised research desks and a central newsroom data model.
- T-24h, T-6h, T-2h and T-30m research task generation.
- Configurable institutional and publisher source registry.
- RSS/Atom discovery plus first-party HTTP article retrieval and Trafilatura extraction.
- Canonical URL deduplication and content hashes.
- Story, claim/evidence, media-rights and rundown data models.
- Rundown duration validation and a functional API-backed operator dashboard.
- Docker Compose deployment and automated tests.

A source homepage is **not** assumed to have an RSS feed. Configure a verified feed URL before ingestion. The system does not label articles verified merely because they were retrieved. AI synthesis is not enabled by default; no commercial model key is required for this baseline.

## Run locally

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:8000 and API documentation at http://localhost:8000/docs.

For a local non-Docker run, install with `pip install -e ".[dev]"`, set `DATABASE_URL`, then run `uvicorn app.main:app --reload`.

## API highlights

- `GET /health`
- `GET /api/timetable`
- `PATCH /api/programmes/{id}`
- `GET /api/desks`
- `GET /api/sources`
- `PATCH /api/sources/{id}` — configure a verified `feed_url`
- `POST /api/sources/{id}/ingest`
- `GET /api/articles`
- `POST /api/research/schedule` — ISO-8601 broadcast timestamp with timezone required
- `GET /api/research/tasks`
- `POST /api/rundowns/validate`
- `GET /api/stories`
- `GET /api/media`

## Important implementation boundaries

This commit is a functioning foundation, not a claim that autonomous research is complete. The research task table creates and persists deadlines; a durable worker that executes them, a robust robots.txt policy layer, browser crawling, full story/claim workflows, editorial authentication/RLS and Supabase production migrations are subsequent build steps. Unknown media rights are never considered cleared. No credentials belong in Git.
