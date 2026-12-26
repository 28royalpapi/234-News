from __future__ import annotations

import asyncio
import logging
import os
import signal
from datetime import datetime, timezone
from uuid import uuid4

from redis.asyncio import Redis

from app.agent_runtime import run_agent_jobs
from app.config import REDIS_URL

logger = logging.getLogger("234.agent_worker")
HEARTBEAT_KEY = "234-newsroom:agent-worker-heartbeat"


async def _heartbeat(redis: Redis, worker_id: str, interval: int) -> None:
    while True:
        try:
            await redis.set(
                HEARTBEAT_KEY,
                f"{worker_id}|{datetime.now(timezone.utc).isoformat()}",
                ex=max(60, interval * 4),
            )
        except Exception:
            logger.exception("Could not refresh agent worker heartbeat")
        await asyncio.sleep(interval)


async def serve() -> None:
    interval = max(1, int(os.getenv("AGENT_WORKER_INTERVAL_SECONDS", "3")))
    concurrency = max(1, min(12, int(os.getenv("AGENT_WORKER_CONCURRENCY", "3"))))
    heartbeat_interval = max(5, int(os.getenv("AGENT_WORKER_HEARTBEAT_SECONDS", "20")))
    worker_id = os.getenv("AGENT_WORKER_ID", f"234-agent-{uuid4().hex[:10]}")
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stopping.set)
        except NotImplementedError:
            pass
    heartbeat_task = asyncio.create_task(_heartbeat(redis, worker_id, heartbeat_interval))
    logger.info("Agent worker %s started (concurrency=%s)", worker_id, concurrency)
    try:
        await redis.ping()
        while not stopping.is_set():
            try:
                claimed = await run_agent_jobs(limit=concurrency)
                if claimed:
                    logger.info("Worker %s processed %s agent job(s)", worker_id, claimed)
            except Exception:
                logger.exception("Agent worker iteration failed; jobs remain recoverable")
            try:
                await asyncio.wait_for(stopping.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        try:
            current = await redis.get(HEARTBEAT_KEY)
            if current and current.startswith(worker_id + "|"):
                await redis.delete(HEARTBEAT_KEY)
        except Exception:
            logger.warning("Could not clear worker heartbeat during shutdown")
        await redis.aclose()
        logger.info("Agent worker %s stopped", worker_id)


def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(serve())


if __name__ == "__main__":
    main()
