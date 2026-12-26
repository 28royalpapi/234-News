from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import ProgrammeOccurrence, Rundown, RundownEditorialReview, RundownSegment
from app.orchestration_models import BroadcastMaster
from app.presenter_models import PresenterProductionJob


def _asset_path(uri: str) -> Path:
    prefix = "private://presenters/video/"
    if not uri.startswith(prefix):
        raise ValueError("Presenter video asset is outside the approved private video namespace")
    filename = uri[len(prefix):]
    if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise ValueError("Presenter video asset reference is invalid")
    root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve() / "video"
    path = (root / filename).resolve()
    if path.parent != root.resolve() or not path.is_file():
        raise FileNotFoundError("Approved presenter video is missing from private media storage: " + filename)
    return path


def assemble_programme_master(db: Session, occurrence_id: str) -> dict:
    occurrence = db.query(ProgrammeOccurrence).filter(
        ProgrammeOccurrence.id == occurrence_id
    ).first()
    if occurrence is None:
        raise ValueError("Programme occurrence not found")
    rundown = db.query(Rundown).filter(Rundown.occurrence_id == occurrence.id).first()
    if rundown is None:
        raise ValueError("The programme occurrence has no generated rundown")
    review = db.query(RundownEditorialReview).filter(
        RundownEditorialReview.rundown_id == rundown.id
    ).order_by(RundownEditorialReview.created_at.desc()).first()
    if review is None or review.decision != "approved":
        raise ValueError("The latest rundown editorial review is not approved")
    if not all((
        review.timing_checked, review.script_checked, review.source_evidence_checked,
        review.visual_rights_checked, review.guest_booking_checked,
    )):
        raise ValueError("The latest rundown approval is missing one or more production checks")

    segments = db.query(RundownSegment).filter(
        RundownSegment.rundown_id == rundown.id
    ).order_by(RundownSegment.position).all()
    if not segments:
        raise ValueError("The approved rundown contains no programme segments")

    video_paths: list[Path] = []
    for segment in segments:
        job = db.query(PresenterProductionJob).filter(
            PresenterProductionJob.rundown_segment_id == segment.id,
            PresenterProductionJob.status == "approved_for_playout",
        ).order_by(PresenterProductionJob.revision.desc()).first()
        if job is None or not job.video_asset_uri:
            raise ValueError(
                f"Segment {segment.position} ({segment.title}) has no approved presenter video"
            )
        video_paths.append(_asset_path(job.video_asset_uri))

    ffmpeg_value = os.getenv("PRESENTER_FFMPEG_PATH", "").strip()
    ffmpeg = ffmpeg_value if ffmpeg_value and Path(ffmpeg_value).is_file() else shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg and FFprobe must be installed before assembling a broadcast master")

    master_row = db.query(BroadcastMaster).filter(
        BroadcastMaster.occurrence_id == occurrence.id
    ).first()
    if master_row is None:
        master_row = BroadcastMaster(occurrence_id=occurrence.id, rundown_id=rundown.id, status="assembling")
        db.add(master_row)
        db.flush()
    elif master_row.status == "ready" and master_row.asset_uri:
        try:
            existing = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve() / "masters" / f"{occurrence.id}.mp4"
            if existing.is_file():
                return {
                    "master_id": master_row.id, "status": "ready",
                    "asset_uri": master_row.asset_uri, "segment_count": master_row.segment_count,
                    "checksum_sha256": master_row.checksum_sha256, "already_assembled": True,
                }
        except OSError:
            pass
        master_row.status = "assembling"

    media_root = Path(os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")).resolve()
    output_dir = media_root / "masters"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{occurrence.id}.mp4"

    with tempfile.TemporaryDirectory(prefix="234-master-") as temp_dir:
        manifest = Path(temp_dir) / "segments.ffconcat"
        lines = ["ffconcat version 1.0"]
        for path in video_paths:
            escaped = str(path).replace("'", "'\\''")
            lines.append("file '" + escaped + "'")
        manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(manifest),
            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-b:a", "160k",
            "-movflags", "+faststart", str(output_path),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=3600, check=False)
        if result.returncode != 0 or not output_path.is_file() or output_path.stat().st_size < 1024:
            error = (result.stderr or result.stdout or "FFmpeg returned no output")[-2500:]
            master_row.status = "failed"
            master_row.last_error = error
            db.commit()
            raise RuntimeError("Broadcast master assembly failed: " + error)

    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(output_path)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if probe.returncode != 0:
        master_row.status = "failed"
        master_row.last_error = "FFprobe could not read the assembled programme master"
        db.commit()
        raise RuntimeError(master_row.last_error)
    try:
        duration = max(1, round(float(probe.stdout.strip())))
    except ValueError as exc:
        raise RuntimeError("FFprobe returned an invalid master duration") from exc

    digest = hashlib.sha256()
    with output_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    master_row.rundown_id = rundown.id
    master_row.asset_uri = f"private://broadcast/masters/{occurrence.id}.mp4"
    master_row.checksum_sha256 = digest.hexdigest()
    master_row.duration_seconds = duration
    master_row.segment_count = len(video_paths)
    master_row.status = "ready"
    master_row.last_error = None
    db.commit()
    return {
        "master_id": master_row.id, "status": master_row.status,
        "asset_uri": master_row.asset_uri, "duration_seconds": duration,
        "segment_count": len(video_paths), "checksum_sha256": master_row.checksum_sha256,
        "already_assembled": False,
    }
