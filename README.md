# cbnLoad 4.0 — مدیا دانلودر

A modern Windows media downloader: multi-connection direct downloads with
resume, yt-dlp media extraction, real queues, a scheduler that keeps running in
the tray, a Persian/English interface and forty live-switchable themes.

```
python -m pip install -r requirements.txt
python run.py
```

FFmpeg is auto-detected (WinGet/Program Files/PATH). If it is not found, set
the folder in **تنظیمات → ابزارها** (Settings → Tools).

## نصب برای کاربر‌ها (v4)

فقط یک فایل: `dist/v4/cbnLoad-Setup-4.0.0.exe` (حدود ۸۷ مگابایت). کاربر
دوبار کلیک می‌کند، مسیر نصب را انتخاب می‌کند و برنامه با یک ویزارد انیمیشنی
نصب می‌شود — بدون نیاز به دسترسی ادمین، در `%LOCALAPPDATA%\Programs\cbnLoad`
یا هر مسیری که خودش بخواهد. حذف هم از **Apps & features** ویندوز یا
`uninstall.exe` داخل پوشه‌ی نصب انجام می‌شود.

```
python tools/build_app.py         # dist/v4/app/cbnLoad/  (پوشه‌ی سبک برنامه)
python tools/build_installer.py   # dist/v4/cbnLoad-Setup-4.0.0.exe  (تک‌فایل)
python tools/render_installer.py  # build/preview/setup-*.png (بازبینی چشمی)
```

`build_installer.py` سه کار می‌کند: پوشه‌ی برنامه را با PyInstaller می‌سازد،
حذف‌کننده را می‌سازد، و هر دو را در `payload.zip` (فشرده‌سازی LZMA) می‌گذارد و
نصب‌کننده را دور آن freeze می‌کند. خود نصب‌کننده در `installer/` است: پنجره‌ی
بدون قاب، پس‌زمینه‌ی متحرک، سوییچ‌های انیمیشنی، حلقه‌ی پیشرفت و انتقال نرم
بین صفحه‌ها.

**چرا onedir و نه onefile؟** نسخه‌های قبلی با `--onefile` ساخته می‌شدند: هر بار
اجرا، حدود ۱۰۰ مگابایت در `%TEMP%` باز می‌شد و برنامه چند ثانیه دیر بالا
می‌آمد. حالا نصب‌کننده یک بار فایل‌ها را می‌نویسد و برنامه مستقیم از پوشه‌ی
خودش اجرا می‌شود. کنارش ماژول‌های بلااستفاده حذف شده‌اند (numpy، secretstorage،
پلاگین‌های Pillow، `opengl32sw.dll`، ترجمه‌های Qt): پوشه از ۱۶۴ به ~۱۰۹
مگابایت و payload از ۶۶ به ۵۲ مگابایت رسید.

### تست بدون کلیک

```
dist/v4/cbnLoad-Setup-4.0.0.exe --silent --dir "D:\Apps\cbnLoad"   # نصب بی‌صدا
"D:\Apps\cbnLoad\uninstall.exe" /S                                  # حذف بی‌صدا
```

## Prebuilt versions (v3 و قبل)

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
  themes.py           40 palettes -> generated QSS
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

**Brand** — the app mark is the supplied artwork, cut into three states:
`logo_idle.png` (white tile, blue mark) at rest, `logo_busy.png` (blue tile with
the progress ring) while a download runs, and the framed tile as `logo.png` +
a multi-size `logo.ico` for the window, tray and EXE icon.

**Language** — a language picker in Settings flips the whole interface between
فارسی and English without a restart: labels, buttons, combo entries,
placeholders, window titles, dialog titles and the tray menu, plus a
right-to-left layout for Persian. Persian is the default.

**UI** — sidebar shell, rounded cards, gradient progress bars, animated
toggles, hover states, filterable download list, real empty states. The window
reflows down to 820×600: below 1040px the sidebar becomes an icon rail and the
stat cards turn into a 2×2 grid, so nothing is clipped outside fullscreen. The
backdrop can drift as aurora, waves, grid, orbits, stars, rain, ripples,
nebula, snow, bokeh, petals, silk, constellation or haze, and dialogs are
painted by the same stylesheet, so
**دانلود جدید** wears the current theme too. The star sky breathes slowly and
throws the odd shooting star; buttons settle softly on release and every page
fades in. The taskbar/tray artwork is the purple tile at rest and the blue
progress tile while a download is running. The UI font ships as **Segoe UI**
(dark-UI faces, monospace and Persian faces are all in the list).

**Downloads page** — search (title, link, site, queue), a type filter (video,
audio, files, playlists), a status chip row and an order picker (smart, newest,
oldest, largest, name). The unfiltered list is split into *Downloading*,
*Waiting in line*, *Paused*, *Failed* and *Finished* sections with counts, so a
long list no longer reads as one soup. Each card carries a quality chip
(`1080p` / `Audio` / `File`), host, queue, kind and — once finished — the size,
folder and completion time.

**Themes** — forty palettes, Persian names, applied live with the logo, tray icon
and every page repainted instantly. The picker shows five at a time behind a
**نمایش همه‌ی تم‌ها** button:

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
| `sapphire` | یاقوت کبود |
| `anaar` | شب انار |
| `pistachio` | پستهٔ خندان |
| `copper` | مسِ کهنه |
| `orchid` | ارکیدهٔ نقره‌ای |
| `ember` | اخگر کوره |
| `jade` | یشمِ آرام |
| `obsidian` | سنگِ شب |
| `rose` | گلِ محمدی |
| `mint` | نعنای خنک |

3.0 adds twenty more: `yalda` شبِ یلدا, `siavash` خونِ سیاوش, `gonbad` گنبدِ
فیروزه, `shiraz` شرابِ شیراز, `herat` نیلیِ هرات, `chai` چایِ شمال, `khezr`
دریای خزر, `hormoz` غروبِ هرمز, `damavand` یخِ دماوند, `sistan` بادِ سیستان,
`arghavan` ارغوان, `neyshabur` فیروزهٔ نیشابور, `kavir` مهتابِ کویر, `zagh`
شبِ زاغ, `nowruz` سبزهٔ نوروز, `kashan` ابریشمِ کاشان, `alborz` برفِ البرز,
`choopan` دودِ چوپان, `tavous` پرِ طاووس and `ouraman` شبِ اورامان.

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

**Missing quality** — a request for 480p on a video that only offers 560p and
1080p does not silently jump to the best stream. **تنظیمات → دانلودها** offers
*closest quality* (lands on 560p) or *ask first* (the task parks itself and a
dialog lists every height the site actually has). An exact height is always
honoured over a “better” one. Sites that describe their streams without
codec fields (Pornhub, and any HLS page whose playlist cannot be read) still
count as video: their heights are used, so a 360p request lands on 240p
(`61 MB` for a ten-minute clip) instead of falling through to the 1080p
master (`600 MB`).

**Whole file over stitched playlist** — many sites publish the same height twice: a
plain `https` MP4 and an `m3u8` playlist. The playlist variant used to win on
nominal bitrate, and when a fragment or the playlist itself broke, yt-dlp stitched
an incomplete file with no `moov` atom — ffprobe then answered *“Invalid data
found when processing input”* and the task failed after the whole download. The
direct stream now wins the tie at every shared height, so the file arrives whole,
reports its exact size, and can be resumed. If a segmented stream is the only one
on offer and it still breaks, the error now says so in one sentence instead of
dumping ffprobe's output.

**No more `.part` litter** — fragments (`.part`, `.part-Frag7.part`, `.ytdl`)
are written to a scratch folder (`%TEMP%\cbnLoad-parts`, or **Settings → پوشه‌ها
→ temp folder** when set) instead of next to the finished videos, so the download
folder only ever holds complete files. Resume still works: the partial data is
still on disk, just out of the way.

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
**Auto-detect** scans every Firefox-family profile — Firefox, **Zen**,
LibreWolf, Waterfox, Floorp — picks the one with a live YouTube session and
writes a temporary `cookies.txt` for the engine; **Find cookies** runs the same
scan on demand and **Sign in…** opens YouTube so a fresh session can be made.
Sites that refuse a media request without the page's own context (Pornhub and
friends) get the matching `Referer`/`Origin` headers on the media fetch.
Cookies never leave the machine, and the exported file is trimmed to the ~25
cookies YouTube actually reads: a whole browser profile is ~240 KB of Google
cookies, and sent on the `youtubei` POST it comes back as `413 Request Entity
Too Large` (or `curl: (55)`) instead of the video.

**Blocked DNS** — a censoring resolver answers blocked names with a blackhole
(`www.youtube.com` → `10.10.34.35`), so nothing connects while the link itself
is fine. `cbnload.dnsfix` spots those answers (private, loopback, link-local,
or an IPv4 blackhole tucked inside an IPv6 address), re-asks a DNS-over-HTTPS
resolver that answers on a raw IP (Cloudflare `1.1.1.1`, then Google), caches
the real addresses and serves them to `socket.getaddrinfo` for the whole
process — yt-dlp, requests and the shell all follow. Fake-IP ranges a TUN-mode
proxy hands out (`198.18.0.0/15`) are left alone, and any failure falls back to
the system answer.

If curl-cffi's impersonation is what a proxy or firewall kills (`curl: (55)
Failed sending data to the peer`, *Unable to download API page*), the request
is repeated once without impersonation before the download is reported as
failed, and the error text says so.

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
python -m unittest discover -s tests -v     # 44 tests
python tools/smoke_ui.py                    # headless window/theme/page check
python tools/make_logo.py                   # redraw the mark (png/ico)
python tools/build_brand.py                 # mark + chime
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
- YouTube asks for a cookies check on far more videos than it used to (its
  bot/PO-token checks), which is why a browser that used to work now needs a
  signed-in session.
- Chromium cookies (Chrome/Edge/Brave 127+) are sealed with App-Bound
  Encryption, which blocks every outside reader on purpose — those profiles
  report `Failed to decrypt with DPAPI` and the app says to use the Firefox
  family (Firefox, Zen, LibreWolf, Waterfox, Floorp) or a `cookies.txt` export
  instead.
- The DoH guard needs a resolver reachable by raw IP. Where even `1.1.1.1` is
  filtered, turn the proxy on: proxied requests resolve at the far end.
- The single-file build ships without the asset folder, so it draws the
  fallback mark and beeps instead of playing the bundled chime. Build the EXE
  for the full branding.
- Tray behaviour requires a system tray (standard on Windows).
