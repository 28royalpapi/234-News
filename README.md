# 234 Newsroom

A Nigerian-first autonomous media newsroom foundation.

## Initial implementation scope

- Africa/Lagos programme timetable and weekly editorial themes
- Advance research scheduling (T-24h, T-6h, T-2h, T-30m)
- Twelve specialist research desks and a central newsroom director
- Self-hosted RSS/sitemap discovery and article retrieval
- Story dossiers, evidence provenance, claim verification and deduplication
- Visual asset provenance and rights tracking
- Timed programme rundowns
- Newsroom API and operator dashboard
- Docker-based local deployment

## Development status

The core scheduler and hosted Supabase Edge worker are running; the worker is version 12 and is invoked by an active once-per-minute pg_cron job. The worker executes the scheduled research queue, records source-linked findings and extracts article observations. Two official Central Bank of Nigeria JSON feeds (NFEM rates and the USD central-rate table) are polled hourly. Seven additional values from the official CBN Monetary Policy Communiqué No. 165 (dated 24 November 2026) have been imported with a distinct manual-source-import provenance label. The source-observation register contains 52 rows overall, including 42 official JSON-feed records, seven communiqué imports and three article-extracted records. All remain unverified until an editor completes the source, metric, unit and reference-period checks. The worker does not make those editorial decisions itself. Generative AI remains disabled until an always-on private Ollama-compatible endpoint is configured. The FastAPI operator dashboard is available through the Docker deployment path; a public hosted dashboard/API deployment remains outstanding. See [the operational completion register](docs/COMPLETION_REGISTER.md) for the binary status of the first newsroom scope and Guest Relations items.

## Run locally

See [Deployment](docs/DEPLOYMENT.md) for local Docker setup, API access, crawler behaviour and Supabase configuration.

## Security

Never commit credentials. Use `.env` locally and keep Supabase service-role keys server-side only.
