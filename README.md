# cbnLoad 2.0

A modern Windows download manager: multi-connection direct downloads with
resume, yt-dlp media extraction, real queues, a scheduler that keeps running
in the tray, and five live-switchable themes.

```
python -m pip install -r requirements.txt
python run.py
```

FFmpeg is auto-detected (WinGet/Program Files/PATH). If it is not found, set
the folder in **Settings → Tools**.

## Prebuilt versions

```
python tools/build_exe.py           # dist/exe/cbnLoad.exe (one file, no console)
python tools/build_single_file.py   # dist/cbnload_single.py (all source in one file)
python dist/cbnload_single.py --selftest   # headless check of the single-file build
```

The single-file build embeds every module verbatim and registers the package at
start-up, so it stays readable while running exactly like the package.

## What was rebuilt

The previous version was a single 1,000-line Tkinter script with one hard-coded
palette, one implicit queue and no persistence beyond a JSON list. The working
parts were kept — the yt-dlp format chooser, the ffmpeg integrity checks, safe
filename handling, and the queue state machine — and re-homed in a modular
package with a real UI.

```
cbnload/
  app.py              bootstrap (app id, theme, window, tray)
  manager.py          queue coordinator + worker threads + engine routing
  scheduler.py        wall-clock schedule service (tray-safe)
  store.py            atomic state persistence (queues/tasks/schedules)
  settings.py         typed settings + debounced saves
  themes.py           5 palettes -> generated QSS
  models.py           Task / DownloadQueue / Schedule dataclasses
  engines/
    direct.py         multipart ranged downloader with per-segment resume
    ytdlp_engine.py   media probe, format selection, playlists, sidecars
  tools.py            ffmpeg discovery, ffprobe/hash verification
  netutil.py          token-bucket throttle, proxy test, session factory
  ui/                 sidebar shell, pages, cards, dialogs, logo, icons
tests/                core, manager (end-to-end) and media pipeline tests
tools/                asset build + headless UI smoke check
```

## Features

**UI** — sidebar shell, rounded cards, gradient progress bars, animated
toggles, hover states, filterable download list, real empty states, a
programmatically drawn logo exported to PNG/ICO.

**Themes** — Velvet Mocha (Catppuccin), Sky White, Crimson Spring, Void Black
(AMOLED) and Liberty (signature teal/gold). Selecting a theme regenerates the
whole stylesheet and repaints the logo, tray icon and every page instantly;
the choice is persisted.

**Queues** — any number of named queues, each with its own concurrency and
priority, pause/pause-all, persisted across restarts. The global concurrent
download cap is enforced on top of per-queue caps.

**Scheduler** — one-off, daily and weekday runs. Fires from a daemon thread, so
it keeps working with the window hidden in the tray.

**Routes** — every link offers *Download now* (jumps the queue), *Add to queue*
and *Schedule*.

**Direct engine** — probes `Accept-Ranges`, splits into up to 32 byte ranges,
writes into a preallocated staging file, persists the range table to
`<name>.cbnload.state`, and resumes only missing segments after a crash or
pause. Falls back to a single resumable stream when ranges are unsupported.
The final file only appears after the byte count matches the server's
`Content-Length`.

**Media engine** — yt-dlp with real format selection (separate video+audio
merged to MP4 only when codec/container compatible, otherwise MKV), quality
caps, audio-only extraction, subtitles (EN/FA), playlist picking, and the
extractor's own error text translated into a next step.

**YouTube & protected sites** — YouTube now demands a signed-in session and a
JavaScript runtime for several formats. Settings → *YouTube & media sites* lets
you read cookies straight from your own browser (or a `cookies.txt`), shows
whether Deno/Node was found, and can impersonate a browser (curl-cffi) for
sites that reject plain clients. Cookies never leave the machine.

**Metadata** — optional `.description.txt` and `.metadata.json` sidecars
(title, description, dates, tags, uploader, source URL).

**Network** — HTTP/SOCKS5 proxy for the download engine, live connection test
with exit IP (three fallback endpoints, every error reported instead of a stuck
button), shared token-bucket speed limiter, retry count/delay with exponential
backoff.

**Reliability** — atomic state writes, corrupt-state recovery, size and
ffprobe checks (optionally a full decode), duplicate-safe staging names,
rotating logs in `%APPDATA%/cbnLoad/logs`, graceful thread shutdown.

## Tests

```
python -m unittest discover -s tests -v     # 33 tests
python tools/smoke_ui.py                    # headless window/theme/page check
python tools/build_assets.py                # regenerate logo.png/.ico/.svg
```

The suite spins up local HTTP servers to prove multipart integrity, cancel →
resume, single-stream fallback, the queue cap, and a real MP4 downloaded
through yt-dlp and verified with ffprobe.

## Honest limits

- No DRM removal and no bypassing access controls. The app uses *your* browser
  session when you enable cookies; unsupported URLs return the extractor's own
  error.
- The speed cap is applied per download (shared across its parts); yt-dlp
  receives the same cap per task, so several simultaneous media tasks can
  exceed it in aggregate.
- SOCKS5 needs `PySocks` (now in requirements); if it is missing the app says so
  instead of failing silently.
- YouTube cookies can only be read from browsers yt-dlp supports; a locked
  browser profile (Chrome running, keyring prompt) may need the `cookies.txt`
  route instead.
- Tray behaviour requires a system tray (standard on Windows).
- Playlists are flattened to individual tasks; no per-playlist single-folder
  resume map beyond the file names.
