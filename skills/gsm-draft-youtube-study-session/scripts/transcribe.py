#!/usr/bin/env python3
"""Transcribe a study session video to a cached .srt file using local faster-whisper."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

VENV_DIR = Path.home() / ".local" / "share" / "gsm-draft-youtube-study-session" / ".venv"


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def find_compatible_python() -> str:
    """Prefer a Python 3.10-3.13 interpreter with ensurepip (for faster-whisper/av wheels)."""
    candidates: list[str | None] = []
    if shutil.which("mise"):
        proc = subprocess.run(
            ["mise", "exec", "python@3.12", "--", "python3", "-c", "import sys; print(sys.executable)"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            candidates.append(proc.stdout.strip())
    candidates.extend([
        shutil.which("python3.12"),
        shutil.which("python3.13"),
        shutil.which("python3.11"),
        shutil.which("python3.10"),
        "/usr/bin/python3",
        sys.executable,
    ])
    for candidate in candidates:
        if not candidate or not Path(candidate).exists():
            continue
        proc = subprocess.run(
            [
                candidate,
                "-c",
                "import ensurepip, sys; print(sys.version_info.major, sys.version_info.minor)",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            parts = proc.stdout.strip().split()
            if len(parts) == 2 and int(parts[0]) == 3 and 10 <= int(parts[1]) <= 13:
                return candidate
    return sys.executable


def ensure_faster_whisper() -> None:
    try:
        import faster_whisper  # noqa: F401
        return
    except ImportError:
        pass

    venv_python = VENV_DIR / "bin" / "python"
    if Path(sys.prefix).resolve() == VENV_DIR.resolve():
        raise RuntimeError("faster-whisper is still missing inside the dedicated venv.")

    if not venv_python.exists():
        base_python = find_compatible_python()
        VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
        print(f"Creating isolated venv at {VENV_DIR} using {base_python}...", file=sys.stderr)
        try:
            subprocess.run([base_python, "-m", "venv", str(VENV_DIR)], check=True)
        except subprocess.CalledProcessError:
            shutil.rmtree(VENV_DIR, ignore_errors=True)
            raise

    check = subprocess.run(
        [
            str(venv_python),
            "-c",
            "import av, faster_whisper; assert int(av.__version__.split('.')[0]) < 16",
        ],
        capture_output=True,
        check=False,
    )
    if check.returncode != 0:
        print("Installing faster-whisper into isolated venv (one-time setup)...", file=sys.stderr)
        subprocess.run(
            [str(venv_python), "-m", "pip", "install", "--quiet", "faster-whisper", "av<16"],
            check=True,
        )

    os.execv(str(venv_python), [str(venv_python), *sys.argv])


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe a video to a cached SRT file via faster-whisper.")
    parser.add_argument("--video", required=True, help="Path to input video file")
    parser.add_argument("--output", default=None, help="Output SRT path (default: <video-stem>.srt)")
    parser.add_argument(
        "--model",
        default=os.environ.get("GSM_STUDY_SESSION_WHISPER_MODEL", "base.en"),
        help="Whisper model size (default: base.en)",
    )
    parser.add_argument("--force", action="store_true", help="Re-transcribe even if cached SRT exists")
    args = parser.parse_args()

    video_path = Path(args.video).expanduser().resolve()
    if not video_path.is_file():
        print(json.dumps({"error": f"Video file not found: {video_path}"}, indent=2), file=sys.stderr)
        return 1

    output_path = (
        Path(args.output).expanduser().resolve()
        if args.output
        else video_path.with_suffix(".srt")
    )

    if output_path.is_file() and not args.force:
        print(
            json.dumps(
                {
                    "status": "cached",
                    "video": str(video_path),
                    "output": str(output_path),
                },
                indent=2,
            )
        )
        return 0

    ensure_faster_whisper()
    from faster_whisper import WhisperModel

    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(video_path), vad_filter=True)

    lines: list[str] = []
    count = 0
    for idx, seg in enumerate(segments, start=1):
        text = seg.text.strip()
        if not text:
            continue
        start_ts = format_srt_timestamp(seg.start)
        end_ts = format_srt_timestamp(seg.end)
        lines.append(f"{idx}\n{start_ts} --> {end_ts}\n{text}\n")
        count += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "transcribed",
                "video": str(video_path),
                "output": str(output_path),
                "model": args.model,
                "language": getattr(info, "language", None),
                "duration_seconds": round(getattr(info, "duration", 0.0), 2),
                "segments": count,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
