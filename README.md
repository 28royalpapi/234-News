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

This repository is being built in evidence-backed milestones. A feature is not operational until its underlying process is implemented and tested. AI-assisted synthesis remains disabled unless an explicitly configured local model is available.

## Run locally

See [Deployment](docs/DEPLOYMENT.md) for local Docker setup, API access, crawler behaviour and Supabase configuration.

## Security

Never commit credentials. Use `.env` locally and keep Supabase service-role keys server-side only.
