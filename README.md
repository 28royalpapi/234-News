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

## Public website and strict live coverage

The public homepage is served at `/`. The existing protected newsroom dashboard remains at `/operator`, and the protected live-event desk is at `/operator/live`.

The public site uses a deliberately fail-closed live-news policy:

- A story must already have human editorial approval and an accepted verification state.
- Live evidence must be full-text reporting, published within the last 60 minutes and retrieved within the last 15 minutes.
- Candidate links, contextual links, contradictions, syndicated duplicates and feed-only summaries do not count as independent corroboration.
- A live declaration must cite one of the currently eligible source articles and is automatically expired after five minutes.
- The public endpoint repeats the checks on every read, so stale evidence suppresses the story even if an operator previously declared it live.
- An editor must explicitly confirm that the event is still ongoing. A recent publication timestamp alone never creates live status.

The live desk requires the existing `X-Newsroom-Key` operator authentication. It records the editor, evidence URL, live-check note and each state change in an audit table. The new additive schema is in `supabase/migrations/202612220001_live_event_publication_guard.sql`.

### Broadcast integration boundary

The public live-player area is ready to display an authorised HTTPS web-player URL through `PUBLIC_LIVE_STREAM_URL`. No broadcast stream URL is currently configured, so the player truthfully shows that the channel is not connected. This website work does not create a camera feed, studio encoder, broadcast control room or stream distribution service; those still require a real production stream and rights to distribute it.

### Local preview

Start the FastAPI service using the Docker instructions in [Deployment](docs/DEPLOYMENT.md), then open:

- Public website: `http://localhost:8000/`
- Existing operator dashboard: `http://localhost:8000/operator`
- Live-event desk: `http://localhost:8000/operator/live`

Set `PUBLIC_LIVE_STREAM_URL` only after the authorised stream is available. Keep `NEWSROOM_API_KEY` configured in production and never place it in the public page.


### Editorial media and structured-data review

Visual media cannot be cleared by directly toggling `reuse_approved`. Editors use `POST /api/visual-assets/{asset_id}/review` with their name, five separate checks and a review note. Decisions are retained in `visual_asset_rights_reviews`; a metadata change after clearance revokes the previous clearance. A rights-cleared image can still be illustrative and must not be presented as proof of the current event.

Structured observations are not verified merely because they were scraped or entered. Editors use `POST /api/observations/{observation_id}/review` and inspect the source page, metric, unit and reference period. A registered primary institution/regulator can verify its own observation; a secondary publisher requires a matching numeric observation from a different registered publisher, with the same metric, unit and reference period. Decisions and history are stored in `source_observation_reviews`. The legacy no-evidence `/verify` endpoint is disabled.

Migrations:
- `supabase/migrations/202612230001_visual_asset_rights_review_audit.sql`
- `supabase/migrations/202612230002_source_observation_review_audit.sql`
- `supabase/migrations/202612230003_observation_provenance_fields.sql`



### Human story-link review queue

Retrieved articles can be proposed as related reports for an existing story dossier. The public similarity score is only a discovery hint. Operators can inspect the candidate publisher, publication/retrieval dates, full-text availability and the evidence already attached to the dossier through `GET /api/story-link-candidates`.

A candidate is linked through `POST /api/story-link-candidates/{candidate_id}/review`. Supporting/primary acceptance requires an editor to confirm that the original reporting was inspected and is independent. The API rejects feed summaries, incomplete text, same-publisher matches and known syndicated copies. Only a registered primary institution/regulator can be classified as primary evidence. Context and contradictory roles remain distinct and do not count as corroboration. Every decision is attributed to a named editor; accepting evidence updates verification status but leaves the dossier in `needs_review` for the separate editorial approval decision.

The schema migration is `supabase/migrations/202612230004_story_link_candidate_review.sql`.


### Rundown readiness and editorial approval

The operator dashboard can run a programme-level preflight using `GET /api/rundowns/{rundown_id}/readiness`. It checks total segment timing, presenter narration against word targets, transition instructions, full-text article references linked to a verified story, event-specific rights-cleared visual assets, and confirmed/consented/technically ready guests for interview or discussion segments.

An editor records a named decision through `POST /api/rundowns/{rundown_id}/review`. Approval is blocked unless preflight is clear and the timing, script, source-evidence, visual-rights and guest-booking checks have all been explicitly confirmed. Blocked decisions are retained with their blockers in `rundown_editorial_reviews`. Review history is available at `GET /api/rundowns/{rundown_id}/review-history`.

Editorial approval is not a broadcast-start signal. The API deliberately returns `broadcast_ready: false`; a real studio feed, final technical checks and transmission control remain separate.
