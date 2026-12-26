from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from uuid import uuid4

import torch
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse


API_TOKEN = os.getenv("PRESENTER_AVATAR_TOKEN", "").strip()
MEDIA_ROOT = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve()
CHECKPOINT_DIR = Path(os.getenv("SADTALKER_CHECKPOINT_DIR", "/opt/SadTalker/checkpoints")).resolve()
SADTALKER_ROOT = Path(os.getenv("SADTALKER_ROOT", "/opt/SadTalker")).resolve()
PYTHON = os.getenv("SADTALKER_PYTHON", "/opt/SadTalker/.venv-py311/bin/python")
MAX_AUDIO_BYTES = int(os.getenv("SADTALKER_MAX_AUDIO_BYTES", str(80 * 1024 * 1024)))
RENDER_TIMEOUT = int(os.getenv("SADTALKER_RENDER_TIMEOUT_SECONDS", "1200"))
RENDER_LOCK = threading.Semaphore(1)

app = FastAPI(title="234 News SadTalker Avatar Renderer", version="0.1.0")


def _authorize(authorization: str | None) -> None:
    if not API_TOKEN:
        raise HTTPException(503, "PRESENTER_AVATAR_TOKEN is not configured")
    if authorization != f"Bearer {API_TOKEN}":
        raise HTTPException(401, "Invalid avatar-render service token")


def _resolve_approved_asset_uri(uri: str) -> Path:
    prefix = "private://presenters/avatars/"
    if not uri.startswith(prefix):
        raise HTTPException(422, "Only a private 234 News presenter-avatar asset is accepted")
    relative = uri[len(prefix):]
    if not relative or "/" in relative or "\\" in relative or relative in {".", ".."}:
        raise HTTPException(422, "Invalid presenter-avatar asset reference")
    path = (MEDIA_ROOT / "avatars" / relative).resolve()
    avatar_root = (MEDIA_ROOT / "avatars").resolve()
    if path.parent != avatar_root or not path.is_file():
        raise HTTPException(404, "Original presenter artwork was not found in private storage")
    return path


def _check_models() -> list[str]:
    required = (
        CHECKPOINT_DIR / "SadTalker_V0.0.2_512.safetensors",
        CHECKPOINT_DIR / "mapping_00229-model.pth.tar",
    )
    return [str(path.name) for path in required if not path.is_file() or path.stat().st_size == 0]


@app.get("/health")
def health():
    missing = _check_models()
    return {
        "service": "234-news-sadtalker-avatar",
        "ready": bool(torch.cuda.is_available()) and not missing,
        "cuda_available": bool(torch.cuda.is_available()),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "checkpoints_ready": not missing,
        "missing_checkpoints": missing,
        "checkpoint_dir": str(CHECKPOINT_DIR),
        "token_required": True,
    }


@app.post("/v1/render")
def render_avatar(
    audio: UploadFile = File(...),
    presenter_slug: str = Form(..., min_length=2, max_length=80),
    presenter_display_name: str = Form(..., min_length=1, max_length=120),
    synthetic_disclosure: str = Form(..., min_length=1, max_length=100),
    original_avatar_asset_uri: str = Form(..., min_length=1, max_length=1200),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}", presenter_slug):
        raise HTTPException(422, "Invalid presenter slug")
    if synthetic_disclosure != "AI-GENERATED PRESENTER":
        raise HTTPException(422, "The synthetic-presenter disclosure label is required")
    if audio.content_type not in {"audio/wav", "audio/x-wav", "application/octet-stream"}:
        raise HTTPException(415, "Avatar renderer requires a WAV narration file")
    avatar_path = _resolve_approved_asset_uri(original_avatar_asset_uri)
    missing = _check_models()
    if missing:
        raise HTTPException(503, "SadTalker checkpoints are missing: " + ", ".join(missing))
    if not torch.cuda.is_available():
        raise HTTPException(503, "A CUDA GPU is required for the configured SadTalker production worker")
    audio_bytes = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Narration audio exceeds the configured size limit")
    if not audio_bytes.startswith(b"RIFF") or audio_bytes[8:12] != b"WAVE":
        raise HTTPException(415, "Narration file is not a valid WAV container")

    with RENDER_LOCK:
        with tempfile.TemporaryDirectory(prefix="234-sadtalker-") as directory:
            work = Path(directory)
            audio_path = work / "narration.wav"
            audio_path.write_bytes(audio_bytes)
            result_name = f"{presenter_slug}-{uuid4().hex}"
            result_dir = work / "results"
            command = [
                PYTHON,
                str(SADTALKER_ROOT / "inference.py"),
                "--driven_audio", str(audio_path),
                "--source_image", str(avatar_path),
                "--checkpoint_dir", str(CHECKPOINT_DIR),
                "--result_dir", str(result_dir),
                "--result_name", result_name,
                "--size", "512",
                "--batch_size", "1",
                "--preprocess", "crop",
                "--facerender", "facevid2vid",
                "--still",
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=str(SADTALKER_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=RENDER_TIMEOUT,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(504, "SadTalker render exceeded the configured time limit") from exc
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "SadTalker returned an unknown error")[-3000:]
                raise HTTPException(502, "SadTalker render failed: " + detail)
            output_path = result_dir / f"{result_name}.mp4"
            if not output_path.is_file() or output_path.stat().st_size < 1024:
                raise HTTPException(502, "SadTalker did not produce a valid MP4 output")
            staging_dir = MEDIA_ROOT / "staging" / "sadtalker"
            staging_dir.mkdir(parents=True, exist_ok=True)
            shared_path = staging_dir / f"{result_name}.mp4"
            shared_path.write_bytes(output_path.read_bytes())
    return FileResponse(
        shared_path,
        media_type="video/mp4",
        filename=shared_path.name,
        headers={
            "X-234-Avatar-Engine": "sadtalker",
            "X-234-Presenter-Slug": presenter_slug,
            "X-234-Synthetic": "true",
        },
    )
