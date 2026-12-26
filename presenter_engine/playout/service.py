from __future__ import annotations

import asyncio
import os
import shutil
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field


API_TOKEN = os.getenv("PLAYOUT_API_TOKEN", "").strip()
MEDIA_ROOT = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve()
MASTER_ROOT = (MEDIA_ROOT / "masters").resolve()
FFMPEG = os.getenv("PLAYOUT_FFMPEG_PATH", "ffmpeg")
WEB_RTMP_TARGET = os.getenv("MEDIAMTX_PUBLISH_URL", "rtmp://mediamtx:1935/234-news/live").strip()
MAX_DURATION_SECONDS = int(os.getenv("PLAYOUT_MAX_DURATION_SECONDS", "14400"))
process_state: dict[str, Any] = {
    "session_id": None,
    "process": None,
    "started_at": None,
    "source_file": None,
    "last_error": None,
    "monitor_task": None,
}
app = FastAPI(title="234 News Broadcast Playout Engine", version="0.1.0")
state_lock = asyncio.Lock()


def _authorize(authorization: str | None) -> None:
    if not API_TOKEN:
        raise HTTPException(503, "PLAYOUT_API_TOKEN is not configured")
    if authorization != f"Bearer {API_TOKEN}":
        raise HTTPException(401, "Invalid playout service token")


def _safe_master_path(path_text: str) -> Path:
    path = Path(path_text).resolve()
    try:
        path.relative_to(MASTER_ROOT)
    except ValueError as exc:
        raise HTTPException(403, "Playout can read only programme masters in private storage") from exc
    if not path.is_file() or path.suffix.lower() != ".mp4":
        raise HTTPException(404, "Programme master MP4 does not exist")
    return path


class StartRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)
    source_path: str = Field(min_length=8, max_length=1200)
    youtube_ingest_target: str | None = Field(default=None, max_length=1200)


class StopRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)


def _redact_stream_target(value: str | None) -> str | None:
    if not value:
        return None
    if "@" in value:
        prefix, _suffix = value.split("@", 1)
        return prefix.split("://", 1)[0] + "://[REDACTED]@" + _suffix
    parts = value.rsplit("/", 1)
    return (parts[0] + "/[REDACTED]") if len(parts) == 2 else "[REDACTED]"


async def _monitor(session_id: str, process: asyncio.subprocess.Process) -> None:
    try:
        _, stderr = await process.communicate()
        if process.returncode not in (0, -2, 255):
            # Do not persist raw FFmpeg logs; they can contain a signed stream URL.
            process_state["last_error"] = f"FFmpeg exited with code {process.returncode}"
        if process_state.get("session_id") == session_id:
            process_state["process"] = None
    except asyncio.CancelledError:
        raise


@app.get("/health")
def health():
    return {
        "service": "234-news-broadcast-playout",
        "ready": bool(shutil.which(FFMPEG)),
        "ffmpeg_available": bool(shutil.which(FFMPEG)),
        "active_session_id": process_state.get("session_id") if process_state.get("process") else None,
        "process_running": bool(process_state.get("process") and process_state["process"].returncode is None),
        "last_error": process_state.get("last_error"),
        "token_required": True,
    }


@app.post("/v1/start")
async def start(payload: StartRequest, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    source = _safe_master_path(payload.source_path)
    if not shutil.which(FFMPEG):
        raise HTTPException(503, "FFmpeg is not installed in the playout container")
    if not WEB_RTMP_TARGET.startswith("rtmp://"):
        raise HTTPException(503, "The internal MediaMTX RTMP publishing target is not configured")
    async with state_lock:
        current = process_state.get("process")
        if current is not None and current.returncode is None:
            if process_state.get("session_id") == payload.session_id:
                return {
                    "started": True, "already_running": True,
                    "session_id": payload.session_id, "started_at": process_state.get("started_at"),
                }
            raise HTTPException(409, "Another 234 News programme is already using the single live output")
        outputs = [f"[f=flv:onfail=abort]{WEB_RTMP_TARGET}"]
        if payload.youtube_ingest_target:
            if not payload.youtube_ingest_target.startswith("rtmps://"):
                raise HTTPException(422, "YouTube live output must use encrypted RTMPS")
            outputs.append(f"[f=flv:onfail=ignore]{payload.youtube_ingest_target}")
        tee_target = "|".join(outputs)
        command = [
            FFMPEG, "-hide_banner", "-loglevel", "warning", "-nostats",
            "-re", "-i", str(source),
            "-t", str(MAX_DURATION_SECONDS),
            "-map", "0:v:0", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "-r", "30", "-g", "60", "-keyint_min", "60",
            "-b:v", "3500k", "-maxrate", "3500k", "-bufsize", "7000k",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            "-f", "tee", tee_target,
        ]
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise HTTPException(503, "FFmpeg could not start the broadcast encoder") from exc
        await asyncio.sleep(1.0)
        if process.returncode is not None:
            raise HTTPException(502, f"FFmpeg exited during startup with code {process.returncode}")
        process_state.update({
            "session_id": payload.session_id,
            "process": process,
            "started_at": time.time(),
            "source_file": source.name,
            "last_error": None,
        })
        process_state["monitor_task"] = asyncio.create_task(_monitor(payload.session_id, process))
        return {
            "started": True,
            "session_id": payload.session_id,
            "started_at_epoch": process_state["started_at"],
            "website_output": "connected_to_internal_mediamtx",
            "youtube_output": "configured" if payload.youtube_ingest_target else "not_configured",
            "source_name": source.name,
        }


@app.post("/v1/stop")
async def stop(payload: StopRequest, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    async with state_lock:
        if process_state.get("session_id") != payload.session_id:
            raise HTTPException(404, "No active playout session matches this ID")
        process = process_state.get("process")
        if process is None or process.returncode is not None:
            return {"stopped": True, "already_stopped": True, "session_id": payload.session_id}
        process.send_signal(2)
        try:
            await asyncio.wait_for(process.wait(), timeout=15)
        except asyncio.TimeoutError:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        monitor = process_state.get("monitor_task")
        if monitor and not monitor.done():
            monitor.cancel()
        process_state["process"] = None
        process_state["monitor_task"] = None
        return {"stopped": True, "session_id": payload.session_id}


@app.get("/v1/status")
def status(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    process = process_state.get("process")
    running = bool(process and process.returncode is None)
    elapsed = max(0, int(time.time() - process_state["started_at"])) if running and process_state.get("started_at") else 0
    return {
        "session_id": process_state.get("session_id"),
        "running": running,
        "elapsed_seconds": elapsed,
        "source_name": process_state.get("source_file"),
        "last_error": process_state.get("last_error"),
    }
