# cbnLoad 2.1 — مدیا دانلودر

A modern Windows media downloader: multi-connection direct downloads with
resume, yt-dlp media extraction, real queues, a scheduler that keeps running in
the tray, a fully Persian interface and ten live-switchable themes.

```
python -m pip install -r requirements.txt
python run.py
```

FFmpeg is auto-detected (WinGet/Program Files/PATH). If it is not found, set
the folder in **تنظیمات → ابزارها** (Settings → Tools).

## Prebuilt versions

```
python tools/build_exe.py           # dist/exe/cbnLoad.exe (one file, no console)
python tools/build_single_file.py   # dist/cbnload_single.py (all source in one file)
python dist/cbnload_single.py --selftest   # headless check of the single-file build
python tools/build_brand.py         # re-cut logo.png/.ico + the completion chime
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
  app.py              bootstrap (app id, theme, language, window, tray)
  manager.py          queue coordinator + worker threads + engine routing
  scheduler.py        wall-clock schedule service (tray-safe)
  store.py            atomic state persistence (queues/tasks/schedules)
  settings.py         typed settings + debounced saves
  themes.py           10 palettes -> generated QSS
  i18n.py             English source strings -> Persian, applied live
  sound.py            completion chime (winsound, bundled wav)
  models.py           Task / DownloadQueue / Schedule dataclasses
  engines/
    direct.py         multipart ranged downloader with per-segment resume
    ytdlp_engine.py   media probe, format selection, playlists, sidecars
  tools.py            ffmpeg discovery, ffprobe/hash verification
  netutil.py          token-bucket throttle, proxy test, session factory
  ui/                 sidebar shell, pages, cards, dialogs, logo, icons
tests/                core, manager (end-to-end) and media pipeline tests
tools/                brand/asset build + headless UI smoke check
```

## Features

**Brand** — the app mark is the supplied gradient artwork, keyed off its white
studio backdrop, trimmed and re-cut as `assets/logo.png` plus a multi-size
`logo.ico`. It is the window icon, the tray icon, the sidebar mark and the
EXE icon.

**Language** — a language picker in Settings flips the whole interface between
فارسی and English without a restart: labels, buttons, combo entries,
placeholders, window titles, dialog titles and the tray menu, plus a
right-to-left layout for Persian. Persian is the default.

**UI** — sidebar shell, rounded cards, gradient progress bars, animated
toggles, hover states, filterable download list, real empty states. The
animated aurora backdrop drifts per theme, and dialogs are painted by the same
stylesheet, so **دانلود جدید** wears the current theme too.

**Themes** — twenty palettes, Persian names, applied live with the logo, tray icon
and every page repainted instantly:

| key | name |
| --- | --- |
| `mocha` | بنفش چسی |
| `sky` | سفید مثل بال‌های آزادی |
| `crimson` | قرمز بهاران خون |
| `amoled` | مشکی مشکی (redesigned void: pure black + violet breath) |
| `liberty` | زمرّد رها |
| `gold` | طلای کویر |
| `lotus` | نیلوفری |
| `moonlight` | مهتاب شمال |
| `saffron` | زعفران و دود |
| `gulf` | اقیانوس پارس |

**Feedback** — a short chime plays the moment a file lands on disk (toggle in
Settings → Behaviour; `assets/complete.wav`, played asynchronously so it never
stalls a worker).

**Queues** — any number of named queues, each with its own concurrency and
priority, pause/pause-all, persisted across restarts. The global concurrent
download cap is enforced on top of per-queue caps.

**Scheduler** — one-off, daily and weekday runs. Fires from a daemon thread, so
it keeps working with the window hidden in the tray.

**Routes** — every link offers *همین حالا دانلود کن* (jumps the queue),
*افزودن به صف* and *زمان‌بندی*.

**Direct engine** — probes `Accept-Ranges`, splits into up to 32 byte ranges,
writes into a preallocated staging file, persists the range table to
`<name>.cbnload.state`, and resumes only missing segments after a crash or
pause. Falls back to a single resumable stream when ranges are unsupported.
The final file only appears after the byte count matches the server's
`Content-Length`.

**Media engine** — yt-dlp with real format selection (separate video+audio
merged to MP4 only when codec/container compatible, otherwise MKV), quality
caps, audio-only extraction, subtitles (EN/FA), playlist picking, and the
extractor's own error text translated into a next step. Merged output can be
forced to MP4 or MKV from **تنظیمات → نام‌گذاری و پوشه‌ها**.

**Quality is kept** — the output name carries the resolution
(`Title [1080p].mp4`). Previously a second download at a higher quality reused
the same filename, and yt-dlp reasonably skipped it, so the older 480p file
stayed behind. The pattern is a setting (plain / `[quality]` / `uploader -
title`), and the size reported after a merge is read from the file on disk
rather than from the last stream's progress tick.

**Playlists** — the picker shows a poster thumbnail, duration and index for
every entry (YouTube thumbnails are derived from the video id) and each
playlist downloads into a folder named after it (`Playlists/<playlist>/`, files
named `NNN - title [720p].ext`). The folder behaviour and the number of entries
loaded are settings.

**YouTube & protected sites** — YouTube demands a signed-in session and a
JavaScript runtime for several formats. Settings → *یوتیوب و سایت‌های رسانه*
lets you read cookies straight from your own browser (or a `cookies.txt`),
shows whether Deno/Node was found, and can impersonate a browser (curl-cffi).
Sites that refuse a media request without the page's own context (Pornhub and
friends) get the matching `Referer`/`Origin` headers on the media fetch.
Cookies never leave the machine.

**Metadata** — optional `.description.txt` and `.metadata.json` sidecars
(title, description, dates, tags, uploader, source URL).

**Network** — HTTP/SOCKS5 proxy for the download engine, live connection test
with exit IP (three fallback endpoints, every error reported instead of a stuck
button), shared token-bucket speed limiter, retry count/delay with exponential
backoff.

**Reliability** — atomic state writes, corrupt-state recovery, size and
ffprobe checks (optionally a full decode), duplicate-safe staging names,
rotating logs in `%APPDATA%/cbnLoad/logs`, graceful thread shutdown.

**New controls** — language, file-name pattern, merge container, playlist
folder on/off, playlist load limit, and the completion chime, all saved as soon
as they change.

## Tests

```
python -m unittest discover -s tests -v     # 33 tests
python tools/smoke_ui.py                    # headless window/theme/page check
python tools/build_brand.py                 # regenerate logo.png/.ico + chime
```

The suite spins up local HTTP servers to prove multipart integrity, cancel →
resume, single-stream fallback, the queue cap, and a real MP4 downloaded
through yt-dlp and verified with ffprobe.

## Honest limits

- No DRM removal and no bypassing access controls. The app uses *your* browser
  session when you enable cookies; unsupported URLs return the extractor's own
  error.
- The Pornhub fix is header parity with a browser request. Pornhub changes its
  video endpoints often and some videos stay behind a sign-in wall — enable
  cookies from your browser for those.
- The speed cap is applied per download (shared across its parts); yt-dlp
  receives the same cap per task, so several simultaneous media tasks can
  exceed it in aggregate.
- SOCKS5 needs `PySocks` (in requirements); if it is missing the app says so
  instead of failing silently.
- YouTube cookies can only be read from browsers yt-dlp supports; a locked
  browser profile (Chrome running, keyring prompt) may need the `cookies.txt`
  route instead.
- The single-file build ships without the asset folder, so it draws the
  fallback mark and beeps instead of playing the bundled chime. Build the EXE
  for the full branding.
- Tray behaviour requires a system tray (standard on Windows).
