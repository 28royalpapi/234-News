# 234 News Operations Watchdog

Optional host-level recovery companion. Start it only after the host operator has reviewed the Docker socket privilege implications.

## Scope

The watchdog:
- Inspects Docker health for the 234 Newsroom container.
- Confirms the PostgreSQL and Redis containers are running and healthy before it attempts recovery.
- Waits for repeated unhealthy checks before restarting anything.
- Restarts only the single container labelled `com.234.recovery.allow=newsroom` and Compose service `newsroom`.
- Limits recovery attempts to a configured budget inside a rolling time window.
- Posts audit records to the private newsroom incident API.
- Never restarts the database or Redis; never runs shell commands, SQL statements, migrations or secret rotation.

The Compose profile is named `ops` and is disabled by default.

## Start

Set a long random `OPS_WATCHDOG_TOKEN` in the private `.env` file. Start the watchdog profile:

```bash
docker compose --profile ops up -d --build ops-watchdog
```

The watchdog connects to the Docker Engine through `/var/run/docker.sock`. Access to this socket is effectively host-administrator access. Keep this container private, do not publish a port, do not mount the socket into any public service, and disable the profile if the host operator does not accept that trust boundary.

## Recovery rules

- Minimum three consecutive unhealthy observations.
- PostgreSQL and Redis must both report Docker health `healthy`.
- Maximum two restarts in a 30-minute rolling window by default.
- If a dependency is unhealthy, the watchdog records an incident and does not restart the application.
- A restart failure or exhausted restart budget raises a critical incident for human intervention.
- Docker Compose's own `restart: unless-stopped` policy remains the first-line restart for an exited process. This watchdog adds recovery for a running-but-unhealthy application.

## Audit and limitations

Incidents are posted to `POST /api/orchestration/operations/incidents` using a separate bearer token. They appear in the protected operations incident list. A human operator can close an incident with a resolution note.

This is not a general-purpose server administrator. It cannot repair a database, modify a schema, restore a backup, change environment secrets or restart other services. Those operations remain human-controlled.
