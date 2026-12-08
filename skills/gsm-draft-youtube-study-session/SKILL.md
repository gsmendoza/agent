---
name: gsm-draft-youtube-study-session
description: Draft a study session video for publishing to YouTube by transcribing the video, generating a description with chapters and a verified source code link, and rendering a thumbnail image.
user_invocable: true
---

# GSM > Draft YouTube Study Session

## Description

- Draft a study session video for publishing to YouTube by transcribing the video, generating a description with chapters and a verified source code link, and rendering a thumbnail image.

## Configuration

- Configure per-project environment variables in the workspace's `mise.toml` `[env]` block:
  - `GSM_STUDY_SESSION_REPO_URL` (required): URL of the project source code repository (e.g., `https://github.com/gsmendoza/python-tutorial`).
  - `GSM_STUDY_SESSION_REPO_PATH` (required): Local filesystem path to the project source code repository.
  - `GSM_STUDY_SESSION_SERIES_TITLE` (optional): Series name appended to the video title and shown as the thumbnail subtitle (e.g., `Study Sessions: The Python Tutorial`).
  - `GSM_STUDY_SESSION_THUMBNAIL_TEMPLATE` (optional): Path to a custom HTML+CSS thumbnail template supporting `{{LESSON_TITLE}}` and `{{SERIES_TITLE}}`. Defaults to `assets/cover-template.html`.

- Always invoke the skill's scripts via `mise exec --` from the workspace directory.
  - Why: Non-interactive agent subshells do not always run `mise activate`, so `mise exec --` guarantees `mise.toml` `[env]` values are loaded while still respecting shell overrides.

## Input

- Path to the recorded study session video file (e.g., `03-an-informal-introduction-to-python.mkv`).
- URL of the lesson covered in the video.

## Scope

- Do not push the source code or upload the video.

## Instructions

- Let `<skill>` be `/home/gsmendoza/repos/gsmendoza/agent/skills/gsm-draft-youtube-study-session` and `<stem>` be the video path without its extension.

- Fetch the lesson title and headings:
  - Command: `mise exec -- python3 <skill>/scripts/fetch_lesson.py --url "<lesson-url>"`
  - If the page is JS-rendered or blocks direct HTTP fetches, retrieve the title and headings via web/browser tools instead.

- Transcribe the video to `<stem>.srt`:
  - Command: `mise exec -- python3 <skill>/scripts/transcribe.py --video "<video-path>"`
  - Why: Reuses `<stem>.srt` automatically if already cached beside the video, avoiding redundant CPU transcription on re-runs.

- Infer and verify the source code URL:
  - Command: `mise exec -- python3 <skill>/scripts/verify_source_url.py --lesson-title "<lesson-title>"`
  - Follows the convention `<GSM_STUDY_SESSION_REPO_URL>/tree/main/<slugified-lesson-title>`.
  - Pass `--slug <custom-slug>` if the local repository uses a zero-padded or custom directory slug that differs from the auto-slugified title.

  - If `remote_ok` is `false`, keep drafting and include the warning in the final report.
    - Why: Allows drafting the video before the lesson's source code has been pushed while making the missing push explicit.

- Draft `<stem>-description.md` beside the video:
  - Title format: `<Lesson Title> | <Series Title>` when `GSM_STUDY_SESSION_SERIES_TITLE` is set, otherwise `<Lesson Title>`.
    - Keep the title to 100 characters or fewer (YouTube limit).

  - Include the lesson URL and the inferred source code URL.

  - Generate video chapters by matching the fetched lesson headings to the spoken timeline in `<stem>.srt`:
    - Format: `<timestamp> <title>` per line (e.g., `00:00 Intro`).

    - Follow YouTube chapter requirements:
      - Start the first timestamp at `00:00`.
      - Include at least three timestamps in ascending order.
      - Ensure each chapter is at least 10 seconds long.

  - Validate the drafted description:
    - Command: `mise exec -- python3 <skill>/scripts/validate_description.py --file "<stem>-description.md"`
    - Fix any reported issues and re-run until validation passes.

- Render the video thumbnail image to `<stem>-thumbnail.png`:
  - Command: `mise exec -- python3 <skill>/scripts/render_thumbnail.py --lesson-title "<lesson-title>" --output "<stem>-thumbnail.png"`
  - Inspect the rendered PNG to confirm the title fits cleanly without awkward clipping.

## Output

- Files written beside the input video:
  - `<stem>.srt` (cached transcript)
  - `<stem>-description.md` (YouTube title, lesson URL, source code URL, and validated chapters)
  - `<stem>-thumbnail.png` (`1280x720` PNG thumbnail)

- Provide a concise summary containing:
  - Clickable links to all generated files.
  - Source code URL verification status (prominently surface any warning if the URL is not yet reachable).
