# 234 News production hosting (persistent Linux host)

## What this deployment runs

This deployment keeps the Python newsroom application, Redis scheduler/job queue, HTTPS reverse proxy and the allow-listed operations watchdog running on a persistent Linux host. PostgreSQL is the dedicated 234 News Supabase project, accessed only through the server-side connection string. The browser never receives a database URL, service-role key, social token or newsroom operator key.

The Supabase Edge worker remains the independent research-ingestion component. This production host runs the Python FastAPI scheduler and agent queue; the Edge worker does not replace it.

## Prerequisites

- A Linux VM/VPS with Docker Engine and Docker Compose v2.
- A domain whose DNS A/AAAA records point to the host.
- Firewall access to TCP 80/443 (and UDP 443 for HTTP/3).
- The dedicated 234 News Supabase Postgres connection-pooler URL, plus network access from the host.
- Server-side secrets generated and stored by the operator.
- Persistent disk for Redis data and programme/presenter media.

The core service does not require a GPU. Voice/video generation and continuous playout are separate GPU/media services and must not be treated as available merely because the main app is healthy.

## Configure secrets

1. Copy `deploy/production/.env.example` to `deploy/production/.env`.
2. Set `PUBLIC_HOST` and `ACME_EMAIL`.
3. Set `DATABASE_URL` to the dedicated 234 News Supabase Postgres connection-pooler DSN. Use the session/direct pooler mode documented for the selected server workload. Require TLS.
4. Generate separate high-entropy secrets for `REDIS_PASSWORD`, `NEWSROOM_API_KEY` and `OPS_WATCHDOG_TOKEN`. Use at least 32 random bytes for each, and make the two API keys different.
5. Keep the file mode restricted (for example `chmod 600 deploy/production/.env`). Do not commit it, attach it to a ticket, or paste it into chat.

For example, on the host, use `openssl rand -hex 32` separately for each secret. The example values in the template are placeholders and must never be used in production.

## DNS and start

After the host firewall and DNS are ready:

```bash
cp deploy/production/.env.example deploy/production/.env
# Edit deploy/production/.env and replace every required placeholder.
chmod 600 deploy/production/.env

docker compose --env-file deploy/production/.env -f docker-compose.production.yml config --quiet
docker compose --env-file deploy/production/.env -f docker-compose.production.yml up --build -d
docker compose --env-file deploy/production/.env -f docker-compose.production.yml ps
```

Caddy obtains and renews the TLS certificate for `PUBLIC_HOST`. The newsroom container is not directly exposed to the public network; Caddy is the only public HTTP(S) entry point. The compose file keeps Redis on the private Docker network and uses a password. The watchdog can restart only the labelled newsroom app container; it is not authorised to restart PostgreSQL, Redis or Caddy.

## Acceptance checks

Do not call the host production-ready until all checks pass:

1. `https://PUBLIC_HOST/api/health` returns healthy over TLS.
2. `https://PUBLIC_HOST/`, `/news`, `/watch` and `/schedule` render.
3. The operator dashboard accepts the private `NEWSROOM_API_KEY`; no credential is embedded in the public site.
4. The FastAPI process can read/write the 234 News Supabase database and the Redis scheduler reports healthy.
5. The scheduler heartbeat advances and the Python agent queue can claim and complete a harmless test job.
6. The watchdog records a test incident and can restart only the labelled app container.
7. Public media paths are reachable over HTTPS and storage survives a container recreation.
8. Backups for Supabase, Redis and media are configured and a restore test is completed.

The compose health check only proves that the application HTTP health endpoint responds. It does not prove the AI model, voice renderer, avatar renderer, YouTube, Meta, X, LiveKit or live video pipeline is connected.

## Not included in this core deployment

- GPU TTS/avatar containers and model checkpoints.
- MediaMTX/HLS/RTMP playout services and the 24-hour broadcast rehearsal.
- LiveKit conferencing and guest email/mailbox connections.
- OAuth consent and refresh-token lifecycle for social accounts.
- Agent Reach installation/browser profile; social intelligence remains disabled by default.

These are separate profiles/workers. Add them only after the core host passes its acceptance checks and the required accounts/model rights are authorised.

## Rollback

Keep the last known-good Git commit and built image. To roll back, check out the reviewed commit, rebuild the image and restart the compose project. Do not reset Supabase migrations or restore a database snapshot as part of an application rollback. Database changes require a separate reviewed migration plan.
