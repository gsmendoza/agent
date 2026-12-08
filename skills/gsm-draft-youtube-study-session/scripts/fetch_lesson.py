#!/usr/bin/env python3
"""Fetch a lesson webpage and extract its title and headings as JSON."""

import argparse
from html.parser import HTMLParser
import json
import re
import sys
import urllib.error
import urllib.request


class LessonHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._current_tag: str | None = None
        self._buffer: list[str] = []
        self.page_title: str = ""
        self.h1_titles: list[str] = []
        self.headings: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in {"title", "h1", "h2", "h3"}:
            self._current_tag = tag
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._current_tag is not None:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag != self._current_tag:
            return
        raw = "".join(self._buffer)
        cleaned = clean_heading_text(raw)
        if cleaned:
            if tag == "title" and not self.page_title:
                self.page_title = cleaned
            elif tag == "h1":
                self.h1_titles.append(cleaned)
            elif tag in {"h2", "h3"}:
                self.headings.append({"level": int(tag[1]), "text": cleaned})
        self._current_tag = None
        self._buffer = []


def clean_heading_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    # Strip trailing permalink markers common in Sphinx/docs sites (e.g., ¶, #, §)
    text = re.sub(r"[\s¶§#]+$", "", text).strip()
    return text


def fetch_html(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract lesson title and headings from a URL.")
    parser.add_argument("--url", required=True, help="Lesson URL to fetch")
    parser.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds")
    args = parser.parse_args()

    try:
        html = fetch_html(args.url, timeout=args.timeout)
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(json.dumps({"url": args.url, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    hp = LessonHTMLParser()
    hp.feed(html)

    title = hp.h1_titles[0] if hp.h1_titles else hp.page_title
    result = {
        "url": args.url,
        "title": title,
        "page_title": hp.page_title,
        "headings": hp.headings,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
