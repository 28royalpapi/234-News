from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

import docker
import requests
from docker.errors import DockerException, NotFound

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("234-news-ops-watchdog")

POLL_SECONDS = max(10, int(os.getenv("OPS_WATCHDOG_POLL_SECONDS", "20")))
UNHEALTHY_POLLS = max(2, int(os.getenv("OPS_WATCHDOG_UNHEALTHY_POLLS", "3")))
MAX_RESTARTS = max(1, int(os.getenv("OPS_WATCHDOG_MAX_RESTARTS", "2")))
RESTART_WINDOW_SECONDS = max(600, int(os.getenv("OPS_WATCHDOG_WINDOW_SECONDS", "1800")))
API_URL = os.getenv("OPS_WATCHDOG_API_URL", "").strip()
TOKEN = os.getenv("OPS_WATCHDOG_TOKEN", "").strip()
STATE_PATH = Path(os.getenv("OPS_WATCHDOG_STATE_PATH", "/state/restart-history.json"))
SERVICE_LABEL = "com.docker.compose.service"
ALLOW_LABEL = "com.234.recovery.allow"
ALLOW_VALUE = "newsroom"
DEPENDENCIES = ("db", "redis")

state_lock = Lock()
unhealthy_streak = 0
last_notice: dict[str, float] = {}
restart_history: list[float] = []


def _load_history() -> None:
    global restart_history
    try:
        payload = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        values = payload.get("restart_times", [])
        restart_history = [float(x) for x in values if isinstance(x, (int, float))]
    except (OSError, ValueError, TypeError):
        restart_history = []


def _save_history() -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps({"restart_times": restart_history}), encoding="utf-8")
    temp.replace(STATE_PATH)


def _record_incident(
    *,
    incident_type: str,
    severity: str,
    message: str,
    action: str,
    container_id: str | None = None,
    restart_count: int = 0,
    metadata: dict[str, Any] | None = None,
) -> None:
    now = time.time()
    with state_lock:
        last = last_notice.get(incident_type, 0.0)
        if now - last < 300:
            return
        last_notice[incident_type] = now
    if not API_URL or not TOKEN:
        logger.warning("Incident not sent to newsroom API; watchdog API URL/token are not configured")
        return
    try:
        response = requests.post(
            API_URL,
            json={
                "service": "newsroom",
                "incident_type": incident_type,
                "severity": severity,
                "message": message[:3000],
                "recovery_action": action,
                "container_id": container_id[:120] if container_id else None,
                "restart_count": restart_count,
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "metadata": metadata or {},
            },
            headers={"Authorization": f"Bearer {TOKEN}"},
            timeout=8,
        )
        if response.status_code >= 400:
            logger.error("Newsroom incident API rejected the report (HTTP %s)", response.status_code)
    except requests.RequestException as exc:
        logger.error("Could not submit an operations incident: %s", type(exc).__name__)


def _find_one(client: docker.DockerClient, service_name: str):
    matches = client.containers.list(
        all=True,
        filters={"label": [f"{SERVICE_LABEL}={service_name}"]},
    )
    if not matches:
        return None
    # Compose project may run more than one deployment; require one explicitly labelled container.
    if service_name == "newsroom":
        matches = [
            container for container in matches
            if container.labels.get(ALLOW_LABEL) == ALLOW_VALUE
        ]
    return matches[0] if len(matches) == 1 else None


def _service_health(container) -> tuple[str, str | None]:
    container.reload()
    state = container.attrs.get("State") or {}
    status = str(state.get("Status") or container.status)
    health = ((state.get("Health") or {}).get("Status"))
    if status not in {"running"}:
        return status, health
    return status, str(health or "unknown")


def _dependencies_healthy(client: docker.DockerClient) -> tuple[bool, dict[str, str]]:
    statuses: dict[str, str] = {}
    for dependency in DEPENDENCIES:
        container = _find_one(client, dependency)
        if container is None:
            statuses[dependency] = "container_missing_or_ambiguous"
            continue
        state, health = _service_health(container)
        statuses[dependency] = f"{state}/{health}"
    ok = all(value == "running/healthy" for value in statuses.values())
    return ok, statuses


def _trim_restart_history(now: float) -> None:
    global restart_history
    restart_history = [value for value in restart_history if now - value <= RESTART_WINDOW_SECONDS]


def _restart_newsroom(client: docker.DockerClient, container, dependency_status: dict[str, str]) -> None:
    now = time.time()
    _trim_restart_history(now)
    if len(restart_history) >= MAX_RESTARTS:
        _record_incident(
            incident_type="recovery_rate_limited",
            severity="critical",
            message="Newsroom remains unhealthy but automatic restart limit was reached; human intervention is required.",
            action="escalate_without_restart",
            container_id=container.id,
            restart_count=len(restart_history),
            metadata={"dependencies": dependency_status, "window_seconds": RESTART_WINDOW_SECONDS},
        )
        logger.critical("Restart budget exhausted; refusing another automatic restart")
        return

    # Re-check the allow-list immediately before the recovery action.
    container.reload()
    if container.labels.get(ALLOW_LABEL) != ALLOW_VALUE or container.labels.get(SERVICE_LABEL) != "newsroom":
        _record_incident(
            incident_type="recovery_allowlist_violation",
            severity="critical",
            message="The target container no longer has the expected recovery allow-list labels; restart refused.",
            action="refused",
            container_id=container.id,
        )
        return

    next_count = len(restart_history) + 1
    _record_incident(
        incident_type="restart_started",
        severity="warning",
        message="Newsroom container was repeatedly unhealthy while PostgreSQL and Redis remained healthy. The allow-listed application restart is beginning.",
        action="restart_newsroom",
        container_id=container.id,
        restart_count=next_count,
        metadata={"dependencies": dependency_status},
    )
    logger.warning("Restarting allow-listed newsroom container %s (attempt %s/%s)", container.short_id, next_count, MAX_RESTARTS)
    try:
        container.restart(timeout=20)
    except (DockerException, NotFound) as exc:
        _record_incident(
            incident_type="restart_failed",
            severity="critical",
            message=f"Docker could not restart the allow-listed newsroom service: {type(exc).__name__}.",
            action="restart_failed",
            container_id=container.id,
            restart_count=next_count,
        )
        logger.exception("Newsroom restart failed")
        return

    restart_history.append(now)
    _save_history()
    _record_incident(
        incident_type="restart_completed",
        severity="warning",
        message="The allow-listed newsroom application container was restarted. The watchdog is now monitoring its health recovery.",
        action="restart_completed",
        container_id=container.id,
        restart_count=len(restart_history),
        metadata={"dependencies": dependency_status},
    )


def run_once(client: docker.DockerClient) -> None:
    global unhealthy_streak
    target = _find_one(client, "newsroom")
    if target is None:
        _record_incident(
            incident_type="container_not_found",
            severity="critical",
            message="No unique allow-listed newsroom container was found; automatic recovery is disabled.",
            action="no_action",
        )
        return

    state, health = _service_health(target)
    if state != "running":
        deps_ok, dep_status = _dependencies_healthy(client)
        if not deps_ok:
            _record_incident(
                incident_type="dependency_unhealthy",
                severity="critical",
                message="Newsroom container is not running, but one or more dependencies are not healthy. No restart or database action will be attempted.",
                action="escalate_without_restart",
                container_id=target.id,
                metadata={"dependencies": dep_status, "newsroom_state": state},
            )
            return
        _record_incident(
            incident_type="service_exited",
            severity="critical",
            message=f"Newsroom container state is {state}; PostgreSQL and Redis are healthy. Allow-listed restart requested.",
            action="restart_newsroom",
            container_id=target.id,
            metadata={"dependencies": dep_status},
        )
        _restart_newsroom(client, target, dep_status)
        return

    if health == "healthy":
        if unhealthy_streak:
            logger.info("Newsroom Docker health returned to healthy")
        unhealthy_streak = 0
        return

    if health in {"starting", "unknown"}:
        return

    if health != "unhealthy":
        return

    unhealthy_streak += 1
    logger.warning("Newsroom container health is unhealthy (%s/%s)", unhealthy_streak, UNHEALTHY_POLLS)
    if unhealthy_streak < UNHEALTHY_POLLS:
        return

    deps_ok, dep_status = _dependencies_healthy(client)
    if not deps_ok:
        _record_incident(
            incident_type="dependency_unhealthy",
            severity="critical",
            message="Newsroom failed its health check, but PostgreSQL or Redis is not healthy. No application restart will be attempted until dependencies recover.",
            action="escalate_without_restart",
            container_id=target.id,
            metadata={"dependencies": dep_status},
        )
        unhealthy_streak = 0
        return

    unhealthy_streak = 0
    _restart_newsroom(client, target, dep_status)


def main() -> None:
    if not TOKEN or not API_URL:
        raise RuntimeError("OPS_WATCHDOG_TOKEN and OPS_WATCHDOG_API_URL must be configured")
    _load_history()
    client = docker.from_env()
    logger.info(
        "234 News operations watchdog started; allow-list is only the Compose newsroom service; "
        "database and Redis restarts are forbidden."
    )
    while True:
        try:
            run_once(client)
        except DockerException as exc:
            logger.error("Docker API unavailable: %s", type(exc).__name__)
        except Exception:
            logger.exception("Unexpected watchdog cycle failure")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
