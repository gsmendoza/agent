#!/usr/bin/env python3
"""Validate a drafted YouTube description markdown file against YouTube rules."""

import argparse
import json
from pathlib import Path
import re
import sys

CHAPTER_RE = re.compile(r"^\s*(?:[-*]\s+)?(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+?)\s*$")
MAX_TITLE_LENGTH = 100
MIN_CHAPTERS = 3
MIN_CHAPTER_GAP_SECONDS = 10


def parse_timestamp(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 2:
        minutes, seconds = parts
        return minutes * 60 + seconds
    if len(parts) == 3:
        hours, minutes, seconds = parts
        return hours * 3600 + minutes * 60 + seconds
    raise ValueError(f"Unsupported timestamp format: {ts}")


def extract_title(lines: list[str]) -> str | None:
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        stripped = re.sub(r"^#+\s*", "", stripped)
        stripped = re.sub(r"^Title:\s*", "", stripped, flags=re.IGNORECASE)
        return stripped.strip()
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate YouTube title and chapter constraints.")
    parser.add_argument("--file", required=True, help="Path to <stem>-description.md")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.is_file():
        print(json.dumps({"valid": False, "errors": [f"File not found: {path}"]}, indent=2))
        return 1

    lines = path.read_text(encoding="utf-8").splitlines()
    errors: list[str] = []

    title = extract_title(lines)
    if not title:
        errors.append("Missing video title on the first non-empty line.")
    elif len(title) > MAX_TITLE_LENGTH:
        errors.append(
            f"Video title exceeds {MAX_TITLE_LENGTH} characters ({len(title)} chars): {title}"
        )

    chapters: list[tuple[str, int, str]] = []
    for line in lines:
        match = CHAPTER_RE.match(line)
        if match:
            ts_str, label = match.group(1), match.group(2)
            chapters.append((ts_str, parse_timestamp(ts_str), label))

    if len(chapters) < MIN_CHAPTERS:
        errors.append(
            f"Found {len(chapters)} chapter(s); YouTube requires at least {MIN_CHAPTERS} chapters."
        )

    if chapters:
        if chapters[0][1] != 0:
            errors.append(
                f"First chapter must start at 00:00 (found {chapters[0][0]} {chapters[0][2]})."
            )
        for idx in range(1, len(chapters)):
            prev_ts, prev_sec, _ = chapters[idx - 1]
            curr_ts, curr_sec, curr_label = chapters[idx]
            if curr_sec <= prev_sec:
                errors.append(
                    f"Chapters must be in strictly ascending order: {curr_ts} ({curr_label}) follows {prev_ts}."
                )
            elif curr_sec - prev_sec < MIN_CHAPTER_GAP_SECONDS:
                errors.append(
                    f"Chapter gap between {prev_ts} and {curr_ts} is {curr_sec - prev_sec}s; "
                    f"YouTube requires at least {MIN_CHAPTER_GAP_SECONDS}s per chapter."
                )

    result = {
        "file": str(path),
        "valid": len(errors) == 0,
        "title": title,
        "title_length": len(title) if title else 0,
        "chapter_count": len(chapters),
        "errors": errors,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
