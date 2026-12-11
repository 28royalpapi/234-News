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

The first foundation is implemented in the repository and Supabase. The hosted Supabase Edge worker is deployed and invoked by an active once-per-minute pg_cron job; live runs have claimed and completed scheduled research tasks, ingested Nigerian source material, generated source-linked findings and written extractive desk briefs. Generative AI remains disabled until an always-on private Ollama-compatible endpoint is configured. The FastAPI operator dashboard is currently available through the Docker deployment path; a public hosted dashboard/API deployment remains outstanding. We report each of these boundaries separately rather than treating queued work as completed research.

## Run locally

See [Deployment](docs/DEPLOYMENT.md) for local Docker setup, API access, crawler behaviour and Supabase configuration.

## Security

Never commit credentials. Use `.env` locally and keep Supabase service-role keys server-side only.
