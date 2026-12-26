from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
)


def _filter_path(path: Path) -> str:
    # Escape FFmpeg filtergraph path separators; shell=False is used for invocation.
    return path.resolve().as_posix().replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def render_234_branding(
    source_video: Path,
    output_video: Path,
    headline: str,
    presenter_name: str,
    programme_name: str = "234 NEWS",
    ffmpeg_path: str = "/usr/bin/ffmpeg",
    timeout_seconds: int = 300,
) -> None:
    if not source_video.is_file():
        raise FileNotFoundError("Avatar renderer did not create the source MP4")
    font = next((Path(p) for p in FONT_CANDIDATES if Path(p).is_file()), None)
    if font is None:
        raise RuntimeError("A supported font is not installed in the newsroom image")
    output_video.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="234-brand-") as folder:
        temp = Path(folder)
        headline_file = temp / "headline.txt"
        presenter_file = temp / "presenter.txt"
        label_file = temp / "label.txt"
        headline_file.write_text(headline.replace("\n", " ").strip()[:180], encoding="utf-8")
        presenter_file.write_text(presenter_name.replace("\n", " ").strip()[:100], encoding="utf-8")
        programme_label = programme_name.replace("\n", " ").strip()[:70]
        label_file.write_text(
            f"234 NEWS | {programme_label} | AI-GENERATED PRESENTER",
            encoding="utf-8",
        )
        font_arg = _filter_path(font)
        headline_arg = _filter_path(headline_file)
        presenter_arg = _filter_path(presenter_file)
        label_arg = _filter_path(label_file)
        video_filter = (
            "drawbox=x=0:y=ih-112:w=iw:h=112:color=0x07121de8:t=fill,"
            "drawbox=x=0:y=ih-112:w=7:h=112:color=0x66d9d0:t=fill,"
            f"drawtext=fontfile='{font_arg}':textfile='{headline_arg}':"
            "fontcolor=white:fontsize=25:x=28:y=h-84,"
            f"drawtext=fontfile='{font_arg}':textfile='{presenter_arg}':"
            "fontcolor=0x9edbd5:fontsize=16:x=28:y=h-49,"
            f"drawtext=fontfile='{font_arg}':textfile='{label_arg}':"
            "fontcolor=white:fontsize=14:box=1:boxcolor=0x9b352b@0.95:"
            "boxborderw=8:x=w-tw-24:y=24"
        )
        command = [
            ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source_video), "-vf", video_filter,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
            str(output_video),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout_seconds, check=False
        )
        if result.returncode != 0 or not output_video.is_file():
            raise RuntimeError(
                "FFmpeg 234 News branding failed: " + (result.stderr or "output file missing")[-2000:]
            )
