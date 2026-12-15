# MovieListApp

A self-hosted movie library that scans your local disks / NAS, identifies films, enriches them with metadata, finds posters and subtitles, tracks which files a browser can play, and watches your download folder so finished files are classified and filed automatically.

The web front-end is plain static HTML/CSS/JS (works straight from `file://`, no server required) with a **Chinese / English language toggle** in the header. Everything else is Python standard library — no third-party packages.

## Contents

- [Features](#features)
- [System architecture](#system-architecture)
- [Repository layout](#repository-layout)
- [Quick start](#quick-start)
- [Configuration (`.env`)](#configuration-env)
- [Web UI and playback](#web-ui-and-playback)
- [Build pipeline scripts](#build-pipeline-scripts)
- [Automation agent](#automation-agent)
- [Data model](#data-model)
- [Sanitized demo build](#sanitized-demo-build)
- [Tests](#tests)
- [Scheduling](#scheduling)
- [Limitations and notes](#limitations-and-notes)
- [Troubleshooting](#troubleshooting)

---

## Features

**Web UI (`index.html` / `app.js` / `style.css`)**

- Filter by genre, language, decade and rating; full-text search across title, original title, cast, director and file paths.
- Sort by rating, year, title, runtime, file size or random; paginated grid; detail sheet with poster/backdrop, overview, cast and crew.
- One-click **中文 / EN** language toggle in the top bar (persisted in `localStorage`).
- Playback module: flags every file as playable in all browsers (`all`), desktop browsers only (`desk`) or external player only (`none`), using codec / container information from `ffprobe`.
  - In-browser `<video>` playback with a clear error message when decoding fails.
  - "Copy path" for PotPlayer / VLC, "Copy SMB" link when `MOVIE_NAS_HOST` is configured.
  - Trailer button when TMDB returned a trailer URL; subtitle file names shown in the detail view.
- Lazy-loaded posters with a deterministic gradient placeholder (the UI still looks complete with no images at all).
- No network calls at runtime: `data.js` is a script, so the page works offline and from `file://` or an SMB share.

**Build pipeline (`tools/scripts/`)**

- Idempotent recursive scan of movie / TV folders into SQLite (`scan.py`).
- Messy filename and folder clean-up: release tags, watermarks, Chinese promo words, resolution tokens (`parse_movie.py`).
- TMDB matching with confidence scoring and caching (`match_tmdb.py`); high-confidence matches only.
- Playback compatibility probing via `ffprobe` (`probe_media.py`).
- Static site generation (`build_site.py`) and publishing (`publish.py`).
- Demo data generator (`seed_demo.py`) and one-command sanitized distribution builder (`sanitize_dist.py`).

**Automation agent (`tools/agent/`)**

- Auto-detects library roots (`/Volumes/*` on macOS, mounted paths on Linux, configured paths on Windows).
- Classifies each file as `movie`, `tv` or `unknown` (season folders, `SxxExx`, `第N集`, …).
- Duplicate detection with `(name, size)` and a `blake2b` sample fingerprint (first + last 1 MiB).
- Metadata fallback chain: **TMDB → local `data.js` cache → legacy SQLite (`MOVIE_LEGACY_DB`) → filename heuristics**.
- Subtitles: sidecar `.srt/.ass/.ssa/.vtt`, `Subs/` and `字幕/` folders, embedded subtitle count via `ffprobe`, optional OpenSubtitles.
- Trailers: TMDB `/videos` → trailer URL stored per title.
- Optional LLM disambiguation for ambiguous filenames; candidates go to a **human review queue** and are never applied automatically.
- Watch folders for finished downloads: stability detection (two consecutive unchanged size/mtime, ignores `.part`, `.!qB`, `.aria2`, `.crdownload`), then classify → dedupe → enrich → move / copy / hardlink into the library, with JSON rollback files.
- All destructive actions are **dry-run by default**; `--apply` is required to move files.

---

## System architecture

```
                 ┌──────────────────────────────────────────────────────────┐
                 │                     Web UI (static)                      │
                 │  index.html + app.js (i18n zh/en) + style.css + data.js  │
                 │  filters · detail sheet · <video> player · copy path/SMB │
                 └───────────────▲──────────────────────────────────────────┘
                                 │ data.js (window.LIBRARY)  + assets/
┌────────────────────────────────┴───────────────────────────────────────────┐
│                          Build pipeline (Python)                           │
│  scan.py → parse_movie.py → match_tmdb.py → probe_media.py → build_site.py │
└───────────────▲───────────────────────────────────────────────▲────────────┘
                │           SQLite catalogue (data/library.sqlite)             │
┌───────────────┴───────────────────────────────────────────────┴────────────┐
│                        Automation agent (tools/agent)                      │
│  scanner → classify → dedupe → enrich (TMDB/cache/subtitles/trailer)       │
│  watcher (incoming folders) → organize (move/copy/link + rollback)         │
│  review queue (optional LLM) · reports (Markdown) · scheduler templates    │
└───────────────┬───────────────────────────────────────────────┬────────────┘
                │ scan roots                                    │ watch folders
        ┌───────▼────────┐                               ┌──────▼──────────┐
        │ 电影/ (movies) │                               │  incoming/      │
        │ 剧集/ (TV)     │                               │  qBittorrent/…  │
        └────────────────┘                               └─────────────────┘
```

The site output (`site/`) is a flat folder: `index.html`, `app.js`, `style.css`,
`data.js` and `assets/`. Publish it next to the media root (for example into
`MovieListApp/` beside `电影/` and `剧集/`) so the player's relative paths
(`../电影/...`) resolve.

---

## Repository layout

```
.
├── index.html              # web UI shell (all static labels carry data-i18n keys)
├── app.js                  # filters, detail sheet, playback module, zh/en i18n
├── style.css               # dark theme
├── data.js                 # NOT committed — generated by build_site.py / seed_demo.py
├── assets/                 # NOT committed — posters, backdrops, placeholder.svg
├── .env.example            # configuration template (copy to .env)
├── .gitignore
└── tools/
    ├── run_agent.py        # launcher: python3 tools/run_agent.py <command>
    ├── scripts/
    │   ├── config.py           # .env / env loader, paths, ffprobe discovery
    │   ├── scan.py             # library → SQLite
    │   ├── parse_movie.py      # filename/folder parsing
    │   ├── parse_run.py        # apply parser to all rows, dump TSV for inspection
    │   ├── match_tmdb.py       # TMDB matching + poster/backdrop download
    │   ├── probe_media.py      # ffprobe + play_flags (all/desk/none)
    │   ├── build_site.py       # SQLite → site/data.js (+ --sanitize)
    │   ├── publish.py          # copy site/ to MOVIE_APP_DIR
    │   ├── seed_demo.py        # synthetic demo catalogue
    │   ├── sanitize_dist.py    # one-command clean dist/ + self-check
    │   ├── fix_matches.py      # manual match corrections helper
    │   ├── show*.py            # small review/inspection helpers
    │   └── probe_*.py          # ad-hoc debugging helpers
    └── agent/
        ├── cli.py / __main__.py
        ├── common.py           # sys.path bootstrap, helpers
        ├── db.py               # items schema + agent_runs/tasks/log tables
        ├── scanner.py          # multi-root scanner
        ├── classify.py         # movie/tv/unknown classification + destination paths
        ├── dedupe.py           # sample fingerprint + duplicate lookup
        ├── metadata.py         # TMDB client, scoring, images
        ├── localcache.py       # data.js cache + legacy SQLite fallback
        ├── subtitles.py        # sidecar + optional OpenSubtitles
        ├── probe.py            # optional ffprobe wrapper
        ├── llm.py              # optional OpenAI-compatible disambiguation
        ├── enrich.py           # per-row enrichment + review queue
        ├── organize.py         # transfer + rollback
        ├── watcher.py          # download-folder stability detection
        ├── pipeline.py         # scan/enrich/watch/build orchestration + reports
        ├── schedule/           # launchd plist + cron / Task Scheduler notes
        └── tests/              # unittest suite (synthetic data only)
```


---

## Quick start

Requirements: Python 3.9+ (standard library only). Optional: `ffprobe`/`ffmpeg`
for playback flags, `yt-dlp`, TMDB credentials.

```bash
git clone https://github.com/Joe2010x/MovieListApp.git
cd MovieListApp

# 1) Configure
cp .env.example .env
$EDITOR .env            # set MOVIE_NAS_ROOT, optionally TMDB_READ_TOKEN / TMDB_API_KEY

# 2) Try the UI immediately with synthetic demo data
python3 tools/scripts/sanitize_dist.py     # builds dist/ with demo data.js + placeholder
cd dist && python3 -m http.server 8000     # open http://localhost:8000

# 3) Real library: scan → enrich → build
python3 tools/run_agent.py roots           # confirm detected scan roots
python3 tools/run_agent.py scan            # fill data/library.sqlite
python3 tools/run_agent.py enrich --probe  # metadata, subtitles, trailers, play flags
python3 tools/run_agent.py build           # writes site/data.js + assets
python3 tools/scripts/publish.py           # copy site/ to MOVIE_APP_DIR on the NAS

# 4) Watch your download folder (dry-run first!)
python3 tools/run_agent.py watch --once           # plan only
python3 tools/run_agent.py watch --once --apply   # move files into 电影/ or 剧集/
```

> The generated `data.js`, `assets/`, `data/`, `site/`, `dist/` and `.env` are
> git-ignored so your personal library is never pushed.

---

## Configuration (`.env`)

Copy `.env.example` → `.env` in the repository root. `tools/scripts/config.py`
loads it automatically with a tiny built-in parser; **real environment
variables take precedence** over `.env` values. `MOVIE_ENV_FILE=/path/to/file`
can point to a different env file.

| Variable | Purpose | Default |
|---|---|---|
| `MOVIE_NAS_HOST` | Host name for `smb://` links / UNC paths in the UI. Empty hides "Copy SMB". | empty |
| `MOVIE_NAS_ROOT` | Root folder containing `电影/` and `剧集/` on this machine. | empty |
| `MOVIE_LIBRARY_ROOT` | Root folder the agent writes imported files into. | `MOVIE_NAS_ROOT` |
| `MOVIE_INCOMING_DIR` | Watch folders for finished downloads (`:` / `;` separated). | `./incoming` |
| `MOVIE_SCAN_ROOTS` | Explicit scan roots (overrides auto-detection). | empty |
| `MOVIE_DATA_DIR` | SQLite database, caches, reports. | `./data` |
| `MOVIE_SITE_DIR` | Generated site output. | `./site` |
| `MOVIE_APP_DIR` | Publish target used by `publish.py`. | project root |
| `MOVIE_NAS_SHARE` | Share name used in SMB/UNC paths. | `Movie` |
| `TMDB_READ_TOKEN` | TMDB v4 read access token (`eyJ…`). | empty |
| `TMDB_API_KEY` | TMDB v3 API key (32 hex chars). | empty |
| `FFPROBE_BIN` / `FFMPEG_BIN` / `YTDLP_BIN` | Explicit tool paths; empty → `PATH` lookup. | auto |
| `OPENSUB_API_KEY` | Optional OpenSubtitles REST API key. | empty |
| `LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL` | Optional OpenAI-compatible endpoint for title disambiguation. | empty |
| `MOVIE_LEGACY_DB` | Optional old SQLite catalogue used as a metadata fallback. | empty |

**TMDB credentials**: create an account at themoviedb.org → Settings → API.
Either the v4 *API Read Access Token* or the v3 *API Key* is enough; set both if
you have them. Without credentials everything still runs: metadata falls back to
the local `data.js` cache, a legacy database, or filename heuristics.

**How scanning roots are chosen**

1. `--roots` on the command line, or `MOVIE_SCAN_ROOTS`.
2. `MOVIE_NAS_ROOT/电影` and `MOVIE_NAS_ROOT/剧集`.
3. Auto-detection: on macOS/Linux looks for `/Volumes/*/电影`, `/mnt/*/剧集`, …;
   any folder named `电影` or `剧集` is mapped to the movie / TV section.


---

## Web UI and playback

- **Language toggle**: the `EN` / `中文` button in the header switches every
  static label, placeholder, tooltip, filter option, playback hint, help text
  and dynamic message. The choice is stored in `localStorage` (`mv_lang`).
  Movie metadata (titles, overviews, genres) comes from your database and is
  not translated.
- **Playback flags** are computed by `probe_media.py` from container, video
  codec, audio codec, pixel format and subtitle streams:
  - `all` (green "▶ Playable"): MP4/MOV, H.264 or HEVC 8-bit, AAC/MP3 — plays in
    desktop and iOS browsers.
  - `desk` (yellow "▶ Desktop"): desktop browsers only, usually MKV.
  - `none` (grey "↗ External"): DTS/AC3/TrueHD audio, 10-bit/HDR, RMVB/AVI…, use
    VLC / PotPlayer.
- In-browser playback uses `<video src="../电影/...">`, i.e. the site folder
  must sit directly under the library root on the same share. For SMB links set
  `MOVIE_NAS_HOST` before building `data.js`.
- The UI is fully functional without poster images; missing images fall back to
  a coloured placeholder generated from the title hash.

---

## Build pipeline scripts

Run from the repository root (each script reads `.env` / environment):

| Script | What it does |
|---|---|
| `tools/scripts/scan.py` | Walk `MOVIE_NAS_ROOT/电影|剧集`, insert/update rows in `MOVIE_DATA_DIR/library.sqlite` (idempotent by `rel_path`). |
| `tools/scripts/parse_run.py` | Re-run filename parsing on all rows, dump `data/parse_debug.tsv`. |
| `tools/scripts/match_tmdb.py` | Search TMDB, keep high-confidence matches, download posters/backdrops, write metadata columns. |
| `tools/scripts/probe_media.py` | `ffprobe` every file (header only) and store `play_flags`, `play_note`, codec info. |
| `tools/scripts/build_site.py` | Build `site/data.js` (`window.LIBRARY`) and copy poster/backdrop assets. `--sanitize` strips images and rewrites paths. |
| `tools/scripts/publish.py` | Copy `site/` to `MOVIE_APP_DIR` (skips `TMDB/` and `tools/`). |
| `tools/scripts/seed_demo.py` | Create a synthetic demo catalogue (no real titles, paths or images). |
| `tools/scripts/sanitize_dist.py` | Assemble a clean `dist/` folder, generate demo data, run a forbidden-string self-check. |
| `tools/scripts/show*.py`, `fix_matches.py`, `probe_*.py` | Small inspection/debug helpers. |

`sanitize_dist.py` fails (non-zero exit) if any forbidden pattern remains:
private LAN IPs, local user paths, JWT/32-hex secrets, adult-section keywords,
or references to removed features.

---

## Automation agent

Run as `python3 tools/run_agent.py <command>` (or `cd tools && python3 -m agent …`).

| Command | Description |
|---|---|
| `roots` | Show scan roots that would be used. |
| `status` | Catalogue summary: sections, metadata status, play flags, pending reviews. |
| `scan [--roots …] [--dry-run] [--prune]` | Scan library roots; `--prune` removes rows whose files disappeared. |
| `enrich [--limit N] [--no-assets] [--llm] [--opensub] [--probe] [--dry-run]` | Metadata, posters, subtitles, trailer URLs, fingerprints, optional ffprobe and LLM review candidates. |
| `watch [--once] [--apply] [--mode move\|copy\|link] [--interval 60] [--cycles N] [--watch-dir DIR] [--library-root DIR]` | Watch download folders; dry-run unless `--apply`. |
| `import [--apply] [--watch-dir DIR] [--rollback FILE]` | One-shot import from watch folders, or roll back a previous transfer. |
| `review [--list] [--accept ID] [--reject ID]` | Inspect / accept / reject LLM disambiguation candidates. |
| `build [--sanitize]` | Rebuild `data.js` from the catalogue. |
| `run [--limit N] [--no-assets] [--sanitize]` | scan + enrich + build in one go. |

**How a watched file is processed**

1. Ignore temp/download-in-progress names (`.part`, `.!qB`, `.aria2`, `.crdownload`, …).
2. Consider it finished after two consecutive polls with unchanged size and mtime
   (or, with `--once`, after the file has been untouched for 10 seconds).
3. Skip duplicates by fingerprint / name+size against the catalogue and the batch.
4. Classify (`movie` / `tv` / `unknown`) and build the destination:
   `电影/<title>/<file>`, `剧集/<show>/Season NN/<file>`, `未分类/<bucket>/<file>`.
5. Metadata (TMDB → cache → heuristics), sidecar subtitles moved along with the file.
6. Move / copy / hardlink inside `MOVIE_LIBRARY_ROOT` (guard refuses destinations
   outside the root), write `data/rollback_<timestamp>.json`.

**Safety**

- Dry-run by default; `--apply` required for any file operation.
- Destination guard: refuses to write outside `MOVIE_LIBRARY_ROOT`.
- Never overwrites: adds ` (2)`, ` (3)` suffixes.
- `import --rollback <file> --apply` restores moved files / removes copies and links.
- Reports: every run writes a Markdown summary + JSON payload under `MOVIE_DATA_DIR`.

**Subtitles / trailers / probes**

- Subtitles: same-folder `<video-stem>*.srt/.ass/.ssa/.vtt` and `Subs/`, `Subtitles/`,
  `字幕/` folders; embedded subtitle count from `ffprobe`; optional OpenSubtitles
  (set `OPENSUB_API_KEY`). Subtitle names appear in the detail sheet.
- Trailers: first YouTube trailer from TMDB `/videos` is stored as `trailer_url`
  and shown as a "▶ Trailer" button.
- Probes: `enrich --probe` runs `ffprobe` and fills `play_flags` so the playback
  badges work for newly imported files too.


---

## Data model

`MOVIE_DATA_DIR/library.sqlite`

**`items`** — one row per video file (the main columns):

| Group | Columns |
|---|---|
| Identity | `id`, `section` (`movie` / `tv` / `unknown`), `rel_path` (unique), `filename`, `folder_path`, `size` |
| Parsed | `parsed_title`, `parsed_year` |
| Metadata | `meta_status`, `match_score`, `matched_by`, `match_source`, `tmdb_id`, `title`, `original_title`, `year`, `release_date`, `rating`, `votes`, `runtime`, `genres`, `language`, `country`, `overview`, `director`, `cast_json`, `poster`, `backdrop`, `trailer_url` |
| Extras | `fingerprint`, `sub_paths`, `tags`, `watched`, `note`, `added_at`, `searched_at`, `updated_at` |
| Probe | `probe_container`, `probe_vcodec`, `probe_acodec`, `probe_pix_fmt`, `probe_w`, `probe_h`, `probe_dur`, `probe_subs`, `play_flags`, `play_note`, `probed_at` |

**Agent tables**: `agent_runs` (run history), `agent_tasks` (organize / review
queue), `agent_log` (event log), plus `kv` for watcher state.

`build_site.py` groups rows by `tmdb_id` into `window.LIBRARY.movies`, with
nested `files[]` and a top-level `config` object (`nasHost`, `nasShare`).

---

## Sanitized demo build

```bash
python3 tools/scripts/sanitize_dist.py --out dist
```

What it does:

1. Copies only the public front-end, `.env.example`, `.gitignore`, `README.md`
   and `tools/` (skipping `__pycache__`, `*.sqlite`, `dist/`).
2. Generates a synthetic catalogue via `seed_demo.py` (16 invented movies + 2
   shows with `all`/`desk`/`none` play flags, no real titles or paths).
3. Runs `build_site.py --sanitize`: no poster/backdrop downloads, only
   `assets/placeholder.svg`, relative paths rewritten to `media/<filename>`,
   `config.nasHost` blanked.
4. Scans every text file in `dist/` and fails if it finds a private IP, a local
   user path, a JWT/32-hex secret, adult-section keywords, or removed feature
   names.

---

## Tests

```bash
python3 -m unittest discover -s tools/agent/tests -v
```

15 tests cover filename classification, destination paths, fingerprinting and
deduplication, watch-folder stability and temp-file filtering, dry-run / apply /
rollback transfers, outside-root guards, end-to-end import into a temporary
library, TMDB result scoring and details extraction. All test data is synthetic.

---

## Scheduling

Templates in `tools/agent/schedule/`:

- **macOS**: `com.movielib.agent.plist` (launchd, every 30 minutes, edit paths first).
- **Linux/macOS**: cron line running `tools/run_agent.py watch --once --apply`.
- **Windows**: Task Scheduler command with the same arguments.
- For near-real-time handling run the agent as a long-lived process:
  `python3 tools/run_agent.py watch --interval 60 --apply`.

---

## Limitations and notes

- **Scope of "automatic download"**: the agent watches folders you already
  download into and files the completed files. It does not fetch movies from
  third-party sites, bypass DRM or scrape streaming services. Metadata,
  posters, subtitles and trailer links are fetched from TMDB / public APIs.
- **TV shows** are scanned, classified, enriched and reported, but the current
  web grid only renders the `movie` section.
- `ffprobe` is optional; without it the playback badges stay empty until you
  install FFmpeg (`brew install ffmpeg`, `apt install ffmpeg`, or set
  `FFPROBE_BIN`).
- Metadata from TMDB is copyrighted by TMDB; posters/backdrops are third-party
  images and are intentionally excluded from git and from the sanitized build.
- The in-browser player depends on browser codec support; unsupported files
  are reported clearly in the UI and can be opened with VLC / PotPlayer.
- No license file is included — add one if you plan to accept contributions or
  redistribute.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `roots` shows nothing | Set `MOVIE_NAS_ROOT` (folder containing `电影/` and `剧集/`) or `MOVIE_SCAN_ROOTS`. |
| Everything is "Unidentified" | No TMDB credentials and no local cache match — set `TMDB_READ_TOKEN` / `TMDB_API_KEY` in `.env`, or accept raw titles. |
| No "Copy SMB" buttons | Set `MOVIE_NAS_HOST` in `.env`, then rerun `tools/run_agent.py build`. |
| Playback badges are empty | Install `ffprobe` (FFmpeg) and run `tools/run_agent.py enrich --probe`. |
| Player shows a decode error | Codec/container not supported by the browser (see flags); use VLC / PotPlayer via the copy buttons. |
| Watched file not picked up | It must be at least 20 MB, not a temp extension, and stable for two polls (or 10 s with `--once`). |
| Need to undo an import | `python3 tools/run_agent.py import --rollback data/rollback_<ts>.json --apply`. |

