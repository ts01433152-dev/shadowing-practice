# CLAUDE.md

Guidance for AI assistants (and humans) working in this repository.

## What this project is

**Shadowing Practice** is a small desktop tool for language *shadowing* practice
(listening to native speech and repeating it in real time) using YouTube videos.
A single Python script launches a local web server, opens a browser-based UI, and
acts as a **CORS-free proxy** that fetches YouTube transcripts (and optional
translations) on behalf of the page.

The browser cannot fetch YouTube's transcript endpoints directly (CORS + login
walls), so the Python script does the fetching server-side and hands clean JSON
back to the front-end.

## Repository layout

```
shadowing-practice/
├── 啟動Shadowing練習.py    # The entire backend: launcher + HTTP server + transcript proxy
└── CLAUDE.md               # This file
```

That's it — the repo currently contains **one source file**. The filename is
Chinese: `啟動Shadowing練習.py` ("Launch Shadowing Practice"). Always quote it
in shell commands because of the non-ASCII characters and the implicit need for
proper UTF-8 handling.

### The missing front-end

The script serves an HTML file it expects to find next to itself:

```python
FILE = "shadowing_practice.html"
if not os.path.exists(FILE):
    FILE = "index.html"
```

**Neither `shadowing_practice.html` nor `index.html` is checked into the repo.**
The script exits with an error if no HTML file is present. If you are asked to
run, test, or modify the UI, the HTML file must be supplied separately (the user
keeps it alongside the script locally). Keep the server's JSON contract stable so
any front-end that depends on it continues to work — see "API contract" below.

## How to run

```bash
python3 "啟動Shadowing練習.py"
```

- Requires **Python 3** (uses `http.server`, `socketserver`, f-strings, etc.).
- On first run it **auto-installs** `youtube-transcript-api` via pip if missing
  (best-effort; the script still works without it via other fetch paths).
- Serves on **port 8765** and auto-opens `http://localhost:8765/<FILE>` in the
  default browser.
- Stop with `Ctrl+C` or by closing the window.

There is no build step, no test suite, no linter config, and no dependency
manifest (`requirements.txt`/`pyproject.toml`). The only third-party dependency
is `youtube-transcript-api`, installed on demand at runtime.

## Architecture & request flow

The script is procedural and runs everything in `__main__` at import time
(no `if __name__ == "__main__":` guard). High-level flow:

1. `chdir` to the script's own directory so static files resolve relative to it.
2. Try to import `youtube_transcript_api`; pip-install it if absent.
3. Locate the HTML file; exit if none found.
4. Start `ShadowingHandler` (a `SimpleHTTPRequestHandler` subclass) on port 8765
   in a daemon thread.
5. Open the browser and block in a `while True: sleep(1)` loop until interrupted.

### HTTP endpoints (`ShadowingHandler.do_GET`)

| Path                  | Query params              | Returns |
|-----------------------|---------------------------|---------|
| `/<anything static>`  | —                         | Static files (default `SimpleHTTPRequestHandler`) |
| `/transcript`         | `v` (video id), `tlang?`  | Transcript JSON for a video, optionally translated |
| `/transcript/track`   | `url` (caption baseUrl)   | Events for one specific caption track |

All JSON responses go through `send_json`, which sets
`Access-Control-Allow-Origin: *` and `charset=utf-8`. Logging is suppressed
(`log_message` is a no-op).

### Transcript fetching strategy (`fetch_transcript`)

The proxy is deliberately resilient and tries several sources **in order**,
returning the first that yields events:

1. **Raw `timedtext` JSON3 API** (`/api/timedtext?...&fmt=json3`) across several
   lang/kind combos. This is preferred because it can include word-level
   `segs[].tOffsetMs` timing used for karaoke-style highlighting.
2. **`youtube-transcript-api`** (`fetch_via_yta`) — supports both the v0.5
   class-method API (`get_transcript`) and the v0.6+ instance API
   (`YouTubeTranscriptApi().fetch/list`). Segment-level only (no word timing).
3. **Scraping the watch page** for `ytInitialPlayerResponse` → `captionTracks`,
   with brace-matching to repair truncated JSON, plus a regex fallback that pulls
   `baseUrl`s straight from the HTML.
4. **`timedtext` fallback** with more lang/kind combinations.

English tracks (non-auto first) are prioritized via the `priority()` sort key.
On total failure it returns a `{'error': ...}` dict with a human-readable hint.

### Translation (`translate_texts` / `translate_chunk`)

- Uses the unofficial **Google Translate gtx endpoint**.
- Batches lines into chunks (≤1500 chars or ≤50 lines) to limit request size.
- Maps language aliases: `zh-Hant`→`zh-TW`, `zh-Hans`→`zh-CN`.
- Joins lines with `\n` and relies on the response preserving line count; it
  warns and pads/truncates on mismatch so indices stay aligned with events.

`fetch_transcript_with_translation` fetches the original transcript first, then
overwrites each event's `segs` with translated text when `tlang` is set.

## API contract (keep this stable)

The front-end depends on the shape of the JSON. An event looks like:

```json
{ "tStartMs": 1234, "dDurationMs": 3000, "segs": [{ "utf8": "text" }] }
```

A successful transcript response includes:

```json
{ "source": "timedtext|yta|captions",
  "lang": "en", "langName": "English",
  "events": [ ... ],
  "tracks": [ { "lang": "en", "name": "English", "url": "" } ] }
```

Errors are `{ "error": "message" }`. When editing the backend, **do not rename
these keys** (`events`, `segs`, `utf8`, `tStartMs`, `dDurationMs`, `tracks`,
`error`) without updating the front-end in lockstep.

## Conventions & gotchas

- **Bilingual code/comments.** User-facing strings and many comments are in
  Traditional Chinese; identifiers are English. Match the surrounding style —
  keep Chinese for end-user messages, English for code.
- **Defensive, never-throw fetching.** Network code is wrapped in broad
  `try/except` that falls through to the next strategy. Preserve this pattern;
  the goal is "return *something* usable," not strict error propagation.
- **Browser-mimicking headers.** Requests use a desktop-Chrome `User-Agent` and
  `Accept-Language` (`HEADERS`). Some YouTube endpoints fail without them.
- **Hard-coded port 8765** with `allow_reuse_address = True`. If you make the
  port configurable, keep 8765 as the default so existing front-ends/bookmarks
  work.
- **No dependency pinning.** `youtube-transcript-api` may be v0.5 or v0.6+; any
  code touching it must keep supporting both API shapes (see `fetch_via_yta`).
- Unofficial YouTube/Google endpoints are **undocumented and brittle**; expect to
  add new lang/kind combos or patterns over time rather than relying on one path.

## Git workflow

- Active development branch: **`claude/claude-md-docs-dCh9q`** (create locally if
  needed; never push elsewhere without explicit permission).
- Push with `git push -u origin <branch>`.
- Do **not** open a pull request unless explicitly asked.
- Commit messages: short, descriptive, imperative mood.
