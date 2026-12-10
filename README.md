# cbnLoad 4.2

A media downloader for Windows. It downloads any file over several connections,
and it uses yt-dlp for videos and audio. It has real queues, a scheduler that
keeps working in the tray, a Persian and English interface, and 40 themes that
change live.

---

## Download

Go to the [Releases page](https://github.com/Clibanariix/cbnLoad/releases/latest)
and take this file:

```
cbnLoad-Setup-4.2.1.exe
```

It is one file, about 87 MB. You do not need a Python install and you do not
need admin rights.

## Install

1. Double-click `cbnLoad-Setup-4.2.1.exe`.
2. Choose the folder. The default is `%LOCALAPPDATA%\Programs\cbnLoad`.
3. Press **Install**.
4. If FFmpeg is not on the computer, the last page offers to install it and
   waits for your tick. With the tick on, the setup tries `winget` first and
   downloads the official build from gyan.dev when that fails. Clear the tick
   to skip it: direct file downloads work without FFmpeg.

Windows then lists cbnLoad in **Settings → Apps**. To remove the app, use that
list or run `uninstall.exe` in the install folder.

You can also install without the window. This is useful for a script or a test:

```
cbnLoad-Setup-4.2.1.exe --silent --dir "D:\Apps\cbnLoad"
"D:\Apps\cbnLoad\uninstall.exe" /S
```

## What it does

**Downloads.** The direct engine splits a file into up to 32 byte ranges and
writes them in parallel. It saves the range table to `<name>.cbnload.state`. If
the app closes or the link pauses, the next run fetches only the missing parts.
The finished file appears only when its size matches the size the server
announced.

**Video and audio.** The media engine is yt-dlp. You pick a quality, or take
audio only. Video and audio streams are merged to MP4 when the codecs fit,
otherwise to MKV. Subtitles, playlists, descriptions and metadata files are
options.

**Spotify.** Paste a Spotify link and the app reads its song list: one track,
an album, a playlist or an artist page. Spotify sound is sealed with DRM, so
the app does not touch the stream. It takes the name, artists, length and cover
of each song, finds the same song on YouTube, and downloads the audio from
there. **New download** queues the whole link; **Pick from playlist** shows
every song so you can pick the ones you want. A playlist longer than 100 songs
comes back whole: the app reads the rest from Spotify's own playlist feed.

**SoundCloud.** A track, an artist page or a set works directly through the
media engine. A music link always takes the audio route, because these sites
carry no video.

**Quality you asked for.** If you ask for 480p and the site has 560p and 1080p,
the app does not jump to the best stream. Set **closest quality** to land on
560p, or **ask first** to see every height the site has.

**Queues.** Make any number of named queues. Each queue has its own limit and
priority. A global limit sits on top of them. Everything is saved, so a restart
does not lose the list.

**One-tap control.** A **Stop all** button on the Downloads page stops every
download at once; press it again (**Continue all**) and the files carry on
from the part already on disk. A speaker button next to it mutes or unmutes
the finish sound. The app plays a short chime for each finished file, and a
longer, different chime when the whole queue is done.

**Scheduler.** Run once, every day, or on chosen weekdays. It fires from a
background thread, so it works with the window hidden.

**Interface.** The window reflows down to 820×600. Below 1040 px the sidebar
becomes a small icon rail. The background can be aurora, waves, grid, orbits,
stars, rain, ripples, nebula, snow, bokeh, petals, silk, constellation or haze.
Every page fades in.

**Language.** One control in Settings flips the whole app between فارسی and
English, with no restart. Persian is the default and sets the layout
right-to-left.

**Themes.** Forty palettes with Persian names. The picker shows five at a time;
**نمایش همه‌ی تم‌ها** opens the full list, sorted into a light shelf and a dark
shelf.

**Network.** HTTP and SOCKS5 proxy, a speed limit, retries with backoff, and a
live proxy test that shows the exit IP.

**Blocked sites.** Some networks answer a blocked name with a fake address
(`www.youtube.com` → `10.10.34.35`). The app spots that answer, asks a
DNS-over-HTTPS resolver on a raw IP for the real address, and uses it for the
whole process. Any failure falls back to the system answer.

## Run from source

```
python -m pip install -r requirements.txt
python run.py
```

Python 3.11 or newer. FFmpeg is found automatically in WinGet, Program Files
and `PATH`. If it is not found, set the folder in **Settings → Tools**.

## Build

```
python tools/build_app.py          # dist/v4/app/cbnLoad/   the app folder
python tools/build_installer.py    # dist/v4/cbnLoad-Setup-4.2.1.exe
python tools/render_installer.py   # build/preview/*.png    offline preview
```

`build_installer.py` makes the app folder with PyInstaller, makes the
uninstaller, packs both into `payload.zip` with LZMA, and freezes the installer
around that file. The installer source is in `installer/`.

The app is a folder, not one self-extracting file. An older design unpacked
about 100 MB into `%TEMP%` on every start and opened the window seconds later.
Now the installer writes the files once and the app starts from its own folder.
Unused modules are removed as well, so the folder is about 109 MB and the
compressed payload about 52 MB.

## Project layout

```
cbnload/
  app.py              start-up: app id, theme, language, window, tray
  manager.py          queue coordinator, worker threads, engine choice
  scheduler.py        wall-clock scheduler, safe in the tray
  store.py            atomic state save and load
  settings.py         typed settings, saved when they change
  themes.py           40 palettes, turned into QSS
  i18n.py             English strings, Persian translation, applied live
  cookies.py          browser cookie import for protected sites
  dnsfix.py           DNS-over-HTTPS fallback for blocked names
  engines/
    direct.py         multi-part download with resume
    ytdlp_engine.py   format pick, playlists, sidecar files
  ui/                 sidebar, pages, cards, dialogs, logo
installer/            the setup window and the uninstaller
tests/                core, manager end-to-end, media pipeline, settings UI
tools/                build scripts, logo script, offline preview
```

## Tests

```
python -m unittest discover -s tests -v     # 66 tests
```

The suite starts local HTTP servers. It proves that a multi-part file arrives
byte for byte, that cancel and resume work, that a server without range support
still downloads, that the queue limit holds, and that a real MP4 comes out of
yt-dlp and passes ffprobe.

## Limits

- No DRM removal. No bypass of a paid wall. The app uses your own browser
  session when you turn cookies on, and it shows the site's own error when a
  link is not supported. This is why a Spotify link downloads the YouTube match
  and not the Spotify stream.
- Spotify refuses the page that holds a playlist's songs from some networks
  ("not available in your country"). Turn on the proxy in Settings → Network
  when a playlist comes back empty. A single track still works, but its artist
  name is then missing from the search.
- Chrome, Edge and Brave seal their cookies with App-Bound Encryption. Outside
  readers cannot open them. Use a Firefox-family browser (Firefox, Zen,
  LibreWolf, Waterfox, Floorp) or a `cookies.txt` export.
- The speed limit is per task. Several media tasks at the same time can add up
  above it.
- SOCKS5 needs PySocks. It is in `requirements.txt`.
- The DNS fix needs a resolver that answers on a raw IP. Where `1.1.1.1` is
  blocked too, turn the proxy on.

---

<div dir="rtl" align="right">

# cbnLoad ۴.۰ — راهنمای فارسی

یک برنامهٔ دانلود برای ویندوز. فایل‌های معمولی را با چند اتصال هم‌زمان
می‌گیرد و برای ویدیو و صدا از yt-dlp استفاده می‌کند. صف واقعی دارد،
زمان‌بند دارد که در سینی هم کار می‌کند، رابط فارسی و انگلیسی دارد، و
۴۰ تم دارد که بدون بستن برنامه عوض می‌شوند.

## دانلود

به [صفحهٔ انتشارها](https://github.com/Clibanariix/cbnLoad/releases/latest)
بروید و این فایل را بردارید:

```
cbnLoad-Setup-4.2.1.exe
```

یک فایل است، حدود ۸۷ مگابایت. نه پایتون لازم دارید و نه دسترسی ادمین.

## نصب

۱. روی `cbnLoad-Setup-4.2.1.exe` دو بار کلیک کنید.
۲. مسیر نصب را انتخاب کنید. مسیر پیش‌فرض
`%LOCALAPPDATA%\Programs\cbnLoad` است.
۳. دکمهٔ **نصب** را بزنید.
۴. اگر FFmpeg روی کامپیوتر نباشد، صفحهٔ آخر نصبش را پیشنهاد می‌دهد و اول
می‌پرسد. با تیک روشن، اول `winget` امتحان می‌شود و اگر نشد نسخهٔ رسمی از
gyan.dev دانلود می‌شود. برای رد کردن، تیک را بردارید؛ دانلود فایل‌های معمولی
بدون FFmpeg هم کار می‌کند.

بعد از نصب، ویندوز برنامه را در **Settings → Apps** نشان می‌دهد. برای حذف،
از همان فهرست استفاده کنید یا `uninstall.exe` را داخل پوشهٔ نصب اجرا کنید.

نصب بدون پنجره هم ممکن است. این برای اسکریپت و تست خوب است:

```
cbnLoad-Setup-4.2.1.exe --silent --dir "D:\Apps\cbnLoad"
"D:\Apps\cbnLoad\uninstall.exe" /S
```

## چه کاری می‌کند

**دانلود.** فایل را به حداکثر ۳۲ بخش می‌شکند و بخش‌ها را با هم می‌گیرد.
جدول بخش‌ها را در فایل `<name>.cbnload.state` نگه می‌دارد. اگر برنامه بسته
شود یا لینک قطع شود، بار بعد فقط بخش‌های جامانده را می‌گیرد. فایل نهایی
زمانی ظاهر می‌شود که حجمش با حجمی که سرور گفته یکی باشد.

**اسپاتیفای.** لینک اسپاتیفای را بچسبانید تا فهرست آهنگ‌هایش خوانده شود: یک
آهنگ، یک آلبوم، یک پلی‌لیست یا صفحهٔ یک خواننده. صدای اسپاتیفای با DRM قفل
است، پس برنامه به خود استریم دست نمی‌زند. نام، خواننده، مدت و کاور هر آهنگ را
می‌خواند، همان آهنگ را در یوتیوب پیدا می‌کند و صدا را از آنجا می‌گیرد. دکمهٔ
**دانلود جدید** کل لینک را به صف می‌گذارد و دکمهٔ **انتخاب از پلی‌لیست** همهٔ
آهنگ‌ها را نشان می‌دهد تا خودتان انتخاب کنید. پلی‌لیستی که بیشتر از ۱۰۰ آهنگ
دارد هم کامل خوانده می‌شود؛ بقیهٔ آهنگ‌ها از فهرست خود اسپاتیفای می‌آید.

**ساندکلاد.** آهنگ، صفحهٔ خواننده و ست مستقیماً با موتور رسانه کار می‌کنند.
لینک موسیقی همیشه مسیر صدا را می‌رود، چون این سایت‌ها ویدیو ندارند.

**ویدیو و صدا.** موتور رسانه yt-dlp است. کیفیت را خودتان انتخاب می‌کنید یا
فقط صدا می‌گیرید. ویدیو و صدا وقتی کدک‌ها جور باشند در MP4 و در غیر این صورت
در MKV یکی می‌شوند. زیرنویس، پلی‌لیست، توضیحات و فایل اطلاعات هم گزینه دارند.

**همان کیفیتی که خواستید.** اگر ۴۸۰p بخواهید و سایت فقط ۵۶۰p و ۱۰۸۰p داشته
باشد، برنامه بی‌صدا به بهترین کیفیت نمی‌پرد. گزینهٔ «نزدیک‌ترین کیفیت» روی
۵۶۰p می‌نشیند، و گزینهٔ «اول بپرس» همهٔ کیفیت‌های موجود را نشان می‌دهد.

**صف‌ها.** هر تعداد صف با نام دلخواه بسازید. هر صف سقف و اولویت خودش را دارد
و یک سقف کلی روی همهٔ آن‌هاست. همه چیز ذخیره می‌شود، پس با بستن برنامه از
دست نمی‌رود.

**کنترل یک‌ضربه‌ای.** دکمهٔ **توقف همه** در صفحهٔ دانلودها همهٔ دانلودها را
یک‌جا متوقف می‌کند؛ دوباره که بزنید (**ادامه‌ی همه**) فایل‌ها از همان بخشی که
روی دیسک است ادامه می‌دهند. دکمهٔ بلندگو کنارش صدای پایان دانلود را خاموش یا
روشن می‌کند. برنامه برای هر فایل تمام‌شده یک صدای کوتاه، و برای تمام‌شدن کل
صف یک صدای بلندتر و متفاوت پخش می‌کند.

**زمان‌بند.** یک بار، هر روز، یا در روزهای انتخابی هفته. در پس‌زمینه کار
می‌کند، پس با پنجرهٔ بسته هم اجرا می‌شود.

**رابط.** پنجره تا ۸۲۰×۶۰۰ کوچک می‌شود. زیر ۱۰۴۰ پیکسل، نوار کنار به
آیکون‌های کوچک تبدیل می‌شود. پس‌زمینه می‌تواند شفق، موج، شبکه، مدار، ستاره،
باران، حلقه، سحابی، برف، حباب، گلبرگ، ابریشم، صورت فلکی یا غبار باشد.

**زبان.** یک کلید در تنظیمات کل برنامه را بین فارسی و انگلیسی عوض می‌کند،
بدون بستن برنامه. فارسی پیش‌فرض است و چیدمان را راست‌به‌چپ می‌کند.

**تم‌ها.** چهل پالت با نام فارسی. پنج تم اول نشان داده می‌شود و دکمهٔ
**نمایش همه‌ی تم‌ها** فهرست کامل را باز می‌کند، مرتب‌شده در دو قفسهٔ روشن و
تیره.

**شبکه.** پراکسی HTTP و SOCKS5، محدودیت سرعت، تلاش دوباره با فاصلهٔ بیشتر،
و تست پراکسی که IP خروجی را نشان می‌دهد.

**سایت‌های بسته.** بعضی شبکه‌ها به نام بسته یک آدرس قلابی جواب می‌دهند
(`www.youtube.com` → `10.10.34.35`). برنامه این جواب را می‌شناسد، آدرس واقعی
را از یک سرور DNS-over-HTTPS روی IP خام می‌پرسد و برای کل برنامه استفاده
می‌کند. اگر نشد، به جواب سیستم برمی‌گردد.

## اجرا از سورس

```
python -m pip install -r requirements.txt
python run.py
```

پایتون ۳٫۱۱ یا بالاتر. FFmpeg خودکار در WinGet، Program Files و `PATH` جست‌وجو
می‌شود. اگر پیدا نشد، پوشه‌اش را در **تنظیمات → ابزارها** بگذارید.

## ساخت

```
python tools/build_app.py          # پوشهٔ برنامه در dist/v4/app/cbnLoad/
python tools/build_installer.py    # فایل dist/v4/cbnLoad-Setup-4.2.1.exe
python tools/render_installer.py   # پیش‌نمایش بی‌صفحه در build/preview/
```

`build_installer.py` اول پوشهٔ برنامه را با PyInstaller می‌سازد، بعد
حذف‌کننده را می‌سازد، بعد هر دو را با فشرده‌سازی LZMA در `payload.zip`
می‌گذارد و نصب‌کننده را دور آن می‌بندد. سورس نصب‌کننده در پوشهٔ `installer/`
است.

برنامه یک پوشه است، نه یک فایل خودبازشو. طرح قدیمی هر بار حدود ۱۰۰ مگابایت
را در `%TEMP%` باز می‌کرد و پنجره چند ثانیه دیر می‌آمد. حالا نصب‌کننده یک بار
فایل‌ها را می‌نویسد و برنامه از پوشهٔ خودش اجرا می‌شود. ماژول‌های بی‌استفاده هم
حذف شده‌اند: پوشه حدود ۱۰۹ مگابایت و payload حدود ۵۲ مگابایت است.

## تست

```
python -m unittest discover -s tests -v     # ۶۶ تست
```

تست‌ها سرور HTTP محلی بالا می‌آورند. ثابت می‌کنند فایل چندبخشی بایت‌به‌بایت
درست می‌رسد، توقف و ادامه کار می‌کند، سروری که range ندارد هم دانلود می‌شود،
سقف صف رعایت می‌شود، و یک MP4 واقعی از yt-dlp می‌آید و از ffprobe می‌گذرد.

## محدودیت‌ها

- رمزگشایی DRM انجام نمی‌شود و از دیوار پرداخت رد نمی‌شود. وقتی کوکی را روشن
  کنید، برنامه از نشست مرورگر خودتان استفاده می‌کند؛ اگر لینکی پشتیبانی نشود،
  خطای خود سایت را نشان می‌دهد. به همین دلیل لینک اسپاتیفای نسخهٔ یوتیوب را
  می‌گیرد، نه استریم اسپاتیفای را.
- اسپاتیفای صفحه‌ای که فهرست آهنگ‌های پلی‌لیست را دارد از بعضی شبکه‌ها نمی‌دهد
  (پیام «در کشور شما موجود نیست»). اگر پلی‌لیست خالی برگشت، پراکسی را در
  تنظیمات → شبکه روشن کنید. آهنگ تکی کار می‌کند، ولی نام خواننده در جست‌وجو
  نمی‌آید.
- کروم، اج و بریو کوکی‌هایشان را با App-Bound Encryption می‌بندند و هیچ
  برنامهٔ بیرونی نمی‌تواند آن‌ها را بخواند. از خانوادهٔ فایرفاکس (Firefox، Zen،
  LibreWolf، Waterfox، Floorp) یا فایل `cookies.txt` استفاده کنید.
- محدودیت سرعت برای هر دانلود است. چند دانلود رسانه‌ای هم‌زمان می‌توانند روی
  هم بیشتر شوند.
- SOCKS5 به PySocks نیاز دارد. در `requirements.txt` هست.
- رفع مشکل DNS به سروری نیاز دارد که روی IP خام جواب بدهد. اگر `1.1.1.1` هم
  بسته باشد، پراکسی را روشن کنید.

</div>
