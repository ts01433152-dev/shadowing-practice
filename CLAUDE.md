# CLAUDE.md

Project memory for the **Shadowing Practice** tool. Read this first when working in this repo.

## What this project is

A self-contained YouTube-transcript shadowing practice app for language learners.
There is no build step and no package manifest — it is a single Python launcher
that starts a local web server and opens an HTML practice page in the browser.

## Layout

- `啟動Shadowing練習.py` — the launcher. Starts an HTTP server on port `8765`,
  serves the practice page, and exposes a transcript-proxy API.
- The launcher serves `shadowing_practice.html` if present, otherwise `index.html`.
  (Neither HTML file is currently committed — the launcher expects one to sit
  next to it.)

## How to run

```bash
python3 啟動Shadowing練習.py
```

It auto-installs `youtube-transcript-api` (via pip) on first run if missing,
then opens `http://localhost:8765/<page>.html`.

## Transcript proxy API (served by the launcher)

- `GET /transcript?v=VIDEO_ID[&tlang=zh-Hant]` — fetch a video's transcript,
  optionally translated. Returns JSON `{events: [...]}` or `{error: "..."}`.
- `GET /transcript/track?url=<encoded baseUrl>` — fetch one specific caption track.

### Transcript fetch fallback order (see `fetch_transcript`)
1. Raw `timedtext` JSON3 API (word-level timing for karaoke highlighting)
2. `youtube-transcript-api` (segment-level only)
3. Scrape `ytInitialPlayerResponse` from the watch page
4. `timedtext` API with assorted lang/kind combos

Translation goes through the public Google Translate `translate_a/single`
endpoint in chunked batches (`translate_texts` / `translate_chunk`).

## Conventions

- UI strings and user-facing print output are in Traditional Chinese; keep that.
- No external dependencies beyond the standard library + optional
  `youtube-transcript-api`. Don't add a framework or a build system.
- The code intentionally supports both v0.5 and v0.6+ of `youtube-transcript-api`.
  Preserve both code paths when editing `fetch_via_yta`.
