#!/usr/bin/env python3
"""Infer and verify the lesson's source code URL in the project repository."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request


def slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def normalize_repo_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    return url


def check_remote_url(url: str, timeout: int = 15) -> tuple[bool, int | None, str | None]:
    headers = {"User-Agent": "gsm-draft-youtube-study-session/1.0"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                return 200 <= status < 400, status, None
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code == 405:
                continue
            return False, exc.code, f"HTTP {exc.code}: {exc.reason}"
        except (urllib.error.URLError, TimeoutError) as exc:
            return False, None, str(exc)
    return False, None, "Unable to verify URL"


def main() -> int:
    parser = argparse.ArgumentParser(description="Infer and verify the source code URL for a lesson.")
    parser.add_argument("--lesson-title", required=True, help="Lesson title used to infer the directory slug")
    parser.add_argument("--slug", default=None, help="Explicit directory slug override (e.g., 03-intro)")
    parser.add_argument(
        "--repo-url",
        default=os.environ.get("GSM_STUDY_SESSION_REPO_URL"),
        help="Repository URL (default: $GSM_STUDY_SESSION_REPO_URL)",
    )
    parser.add_argument(
        "--repo-path",
        default=os.environ.get("GSM_STUDY_SESSION_REPO_PATH"),
        help="Local repository path (default: $GSM_STUDY_SESSION_REPO_PATH)",
    )
    parser.add_argument("--branch", default="main", help="Git branch name (default: main)")
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds")
    args = parser.parse_args()

    if not args.repo_url:
        print(
            json.dumps(
                {
                    "error": (
                        "Repository URL is required. Set GSM_STUDY_SESSION_REPO_URL in mise.toml "
                        "or pass --repo-url."
                    )
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    slug = args.slug or slugify(args.lesson_title)
    repo_url = normalize_repo_url(args.repo_url)
    target_url = f"{repo_url}/tree/{args.branch}/{slug}"

    local_path: str | None = None
    local_exists: bool | None = None
    if args.repo_path:
        candidate = Path(args.repo_path).expanduser() / slug
        local_path = str(candidate)
        local_exists = candidate.exists()

    remote_ok, http_status, err_detail = check_remote_url(target_url, timeout=args.timeout)

    warning: str | None = None
    if not remote_ok:
        warning = (
            f"Source code URL is not reachable ({err_detail or 'unknown error'}): {target_url}. "
            "Has the lesson's source code been committed and pushed?"
        )
        if local_exists is False:
            warning += f" Local path was also not found: {local_path}"

    result = {
        "lesson_title": args.lesson_title,
        "slug": slug,
        "url": target_url,
        "local_path": local_path,
        "local_exists": local_exists,
        "remote_ok": remote_ok,
        "http_status": http_status,
        "warning": warning,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
