#!/usr/bin/env python3
"""Render a 1280x720 YouTube thumbnail PNG from an HTML+CSS template using headless Chrome."""

import argparse
import html
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile


def read_png_dimensions(png_path: Path) -> tuple[int, int]:
    data = png_path.read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {png_path}")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def find_chrome() -> str:
    for candidate in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError("Could not find google-chrome or chromium in PATH.")


def main() -> int:
    skill_dir = Path(__file__).resolve().parent.parent
    default_template = skill_dir / "assets" / "cover-template.html"

    parser = argparse.ArgumentParser(description="Render a YouTube thumbnail PNG from an HTML template.")
    parser.add_argument("--lesson-title", required=True, help="Lesson title rendered in {{LESSON_TITLE}}")
    parser.add_argument(
        "--series-title",
        default=os.environ.get("GSM_STUDY_SESSION_SERIES_TITLE", ""),
        help="Series subtitle rendered in {{SERIES_TITLE}} (default: $GSM_STUDY_SESSION_SERIES_TITLE)",
    )
    parser.add_argument(
        "--template",
        default=os.environ.get("GSM_STUDY_SESSION_THUMBNAIL_TEMPLATE") or str(default_template),
        help="HTML template path (default: $GSM_STUDY_SESSION_THUMBNAIL_TEMPLATE or bundled cover-template.html)",
    )
    parser.add_argument("--output", required=True, help="Output PNG path (e.g., <stem>-thumbnail.png)")
    parser.add_argument("--width", type=int, default=1280, help="Thumbnail width in pixels (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Thumbnail height in pixels (default: 720)")
    args = parser.parse_args()

    template_path = Path(args.template).expanduser().resolve()
    if not template_path.is_file():
        print(json.dumps({"error": f"Template file not found: {template_path}"}, indent=2), file=sys.stderr)
        return 1

    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    template_html = template_path.read_text(encoding="utf-8")
    rendered_html = template_html.replace("{{LESSON_TITLE}}", html.escape(args.lesson_title))
    rendered_html = rendered_html.replace("{{SERIES_TITLE}}", html.escape(args.series_title))

    try:
        chrome = find_chrome()
    except FileNotFoundError as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tmp:
        tmp.write(rendered_html)
        tmp_path = Path(tmp.name)

    try:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={args.width},{args.height}",
            f"--screenshot={output_path}",
            tmp_path.as_uri(),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not output_path.is_file():
            print(
                json.dumps(
                    {
                        "error": "Headless Chrome failed to render thumbnail.",
                        "returncode": proc.returncode,
                        "stderr": proc.stderr.strip(),
                    },
                    indent=2,
                ),
                file=sys.stderr,
            )
            return 1

        width, height = read_png_dimensions(output_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    print(
        json.dumps(
            {
                "output": str(output_path),
                "template": str(template_path),
                "width": width,
                "height": height,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
