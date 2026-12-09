"""Bilingual UI strings: English source of truth, Persian at runtime.

The UI is written in English in the source. ``apply_tree()`` walks a widget
tree and swaps every known string for its Persian twin, so switching the
language is instant and costs no restart. Dynamic strings (statuses, counters)
go through ``tr()`` where they are built.
"""
from __future__ import annotations

from typing import Dict, Iterable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QGroupBox, QLabel, QLineEdit,
    QPushButton, QRadioButton, QTabWidget, QWidget,
)

from .logger import log

LANGUAGES = [("English", "en"), ("فارسی", "fa")]
_DEFAULT = "fa"

_STATE = {"lang": _DEFAULT}

# English source  ->  Persian
TR: Dict[str, str] = {
    # ---------------------------------------------------------------- shell
    "download manager": "مدیا دانلودر",
    "Media Downloader": "مدیا دانلودر",
    "Here comes the media": "رسانه در راه است",
    "New download": "دانلود جدید",
    "Downloads": "دانلودها",
    "Queues": "صف‌ها",
    "Scheduler": "زمان‌بند",
    "History": "تاریخچه",
    "Settings": "تنظیمات",
    "About": "درباره",
    "Idle": "بی‌کار",
    "total": "کل",
    "Pause all": "توقف همه",
    "Resume all": "ادامه‌ی همه",
    "Stop all": "توقف همه",
    "Continue all": "ادامه‌ی همه",
    "Stop every download; press again to continue":
        "همه‌ی دانلودها را متوقف کن؛ دوباره بزن تا ادامه پیدا کند",
    "Continue the downloads stopped by this button":
        "دانلودهایی را که این دکمه متوقف کرد ادامه بده",
    "Download sound on": "صدای دانلود روشن",
    "Download sound off": "صدای دانلود خاموش",
    "Download sound on — click to mute":
        "صدای دانلود روشن است — برای خاموش کردن بزن",
    "Download sound off — click to turn it back on":
        "صدای دانلود خاموش است — برای روشن کردن بزن",
    "Show window": "نمایش پنجره",
    "Quit": "خروج",
    "Still running in the tray — queues and schedules keep going.":
        "در سینی سیستم اجرا می‌شود — صف‌ها و زمان‌بندها ادامه دارند.",
    "Running minimised. Open it from the tray.":
        "کوچک‌شده اجرا می‌شود. از سینی سیستم بازش کن.",
    "Download complete": "دانلود کامل شد",
    "Download failed": "دانلود ناموفق بود",

    # ----------------------------------------------------------- home page
    "Everything cbnLoad is fetching, in one place.":
        "همه چیزی که cbnLoad می‌گیرد، یک‌جا.",
    "Active now": "فعال الان",
    "In queue": "در صف",
    "Completed": "تکمیل‌شده",
    "Total speed": "سرعت کل",
    "All": "همه",
    "Active": "فعال",
    "Queued": "در انتظار",
    "Failed": "ناموفق",
    "Clear finished": "پاک‌کردن تمام‌شده‌ها",
    "Nothing downloading yet": "هنوز دانلودی نیست",
    "Hit “New download”, drop a link and cbnLoad picks the right engine for it.":
        "«دانلود جدید» را بزن، یک لینک بگذار و cbnLoad موتور درست را برایش انتخاب می‌کند.",
    "Remove": "حذف",
    "Pause": "توقف",
    "Resume": "ادامه",
    "Open folder": "بازکردن پوشه",

    # --------------------------------------------------------------- queues
    "Separate lanes with their own concurrency and priority.":
        "هر صف، مسیر خودش را با هم‌زمانی و اولویت جدا دارد.",
    "New queue": "صف جدید",
    "Simultaneous": "هم‌زمان",
    "Priority": "اولویت",
    "Start queue": "شروع صف",
    "Edit": "ویرایش",
    "Delete": "حذف",
    "Paused": "متوقف",
    "Running": "در حال اجرا",
    "waiting": "در انتظار",
    "done": "تمام",
    "failed": "ناموفق",
    "Edit queue": "ویرایش صف",
    "Name": "نام",
    "e.g. YouTube Queue": "مثلاً صف یوتیوب",
    "Simultaneous downloads": "دانلودهای هم‌زمان",
    "Priority (10 = first)": "اولویت (۱۰ = اول)",
    "Save queue": "ذخیره‌ی صف",
    "Cancel": "انصراف",

    # ------------------------------------------------------------- scheduler
    "Start downloads at a set time, even while the window is in the tray.":
        "دانلودها را در ساعت مشخص شروع کن، حتی وقتی پنجره در سینی است.",
    "New schedule": "زمان‌بند جدید",
    "No schedules yet": "هنوز زمان‌بندی نیست",
    "Queue a link and pick “Schedule” to run it later.":
        "یک لینک را صف کن و «زمان‌بندی» را بزن تا بعداً اجرا شود.",
    "Disabled": "غیرفعال",
    "due now": "همین حالا",
    "once": "یک بار",
    "every day": "هر روز",
    "weekdays": "روزهای کاری",
    "in": "تا",
    "Edit schedule": "ویرایش زمان‌بندی",
    "Schedule a download": "زمان‌بندی یک دانلود",
    "Night batch": "دسته‌ی شبانه",
    "URL": "نشانی",
    "Start at": "شروع در",
    "Repeat": "تکرار",
    "Queue": "صف",
    "Save schedule": "ذخیره‌ی زمان‌بندی",
    "Scheduled": "زمان‌بندی‌شده",

    # --------------------------------------------------------------- history
    "Completed and failed downloads from this bench.":
        "دانلودهای کامل‌شده و ناموفق این برنامه.",
    "Clear history": "پاک‌کردن تاریخچه",
    "No history yet": "هنوز تاریخچه‌ای نیست",
    "Finished downloads will land here.":
        "دانلودهای تمام‌شده این‌جا می‌آیند.",
    "Remove finished entries from the list? Files stay on disk.":
        "آیتم‌های تمام‌شده از فهرست حذف شوند؟ فایل‌ها روی دیسک می‌مانند.",

    # ----------------------------------------------------------------- about
    "cbnLoad — a desktop download manager built to last.":
        "cbnLoad — یک مدیا دانلودر دسکتاپ که برای ماندن ساخته شده.",
    "Version": "نسخه",
    "modern rebuild": "بازسازی مدرن",
    "Multi-threaded direct downloads with resume, yt-dlp media extraction, per-queue concurrency, scheduling and a live theme engine.":
        "دانلود مستقیم چندرشته‌ای با ادامه‌ی دانلود، استخراج رسانه با yt-dlp، هم‌زمانی هر صف، زمان‌بندی و موتور تم زنده.",
    "Direct engine": "موتور مستقیم",
    "HTTP range splitting, per-segment resume, size checks.":
        "تقسیم بازه‌ی HTTP، ادامه‌ی هر بخش، بررسی اندازه.",
    "Media engine": "موتور رسانه",
    "yt-dlp with format selection, playlists and subtitles.":
        "yt-dlp با انتخاب کیفیت، پلی‌لیست و زیرنویس.",
    "Concurrency, priority, pause/resume, persisted across restarts.":
        "هم‌زمانی، اولویت، توقف/ادامه و ذخیره بین اجراها.",
    "One-off, daily and weekday runs that survive a hidden window.":
        "اجرای یک‌باره، روزانه و روزهای کاری که با پنجره‌ی مخفی هم می‌مانند.",
    "Themes": "تم‌ها",
    "Show all themes": "نمایش همه‌ی تم‌ها",
    "Show fewer themes": "نمایش تم‌های کمتر",
    "Twenty palettes applied live, saved automatically.":
        "بیست پالت زنده اعمال و خودکار ذخیره می‌شوند.",
    "Integrity": "صحت فایل",
    "ffprobe container checks and optional full decode.":
        "بررسی کانتینر با ffprobe و رمزگشایی کامل اختیاری.",

    # -------------------------------------------------------------- settings
    "Every knob is saved the moment you flip it.":
        "هر تنظیم همان لحظه‌ای که تغییرش بدهی ذخیره می‌شود.",
    "Appearance": "ظاهر",
    "Themes apply instantly — no restart, saved automatically.":
        "تم‌ها فوری اعمال می‌شوند — بدون ری‌استارت، خودکار ذخیره می‌شوند.",
    "Language": "زبان",
    "The whole interface flips the moment you pick it.":
        "کل رابط همان لحظه‌ای که انتخاب کنی عوض می‌شود.",
    "Font": "قلم",
    "Applies everywhere at once. JetBrains Mono is the default; Persian faces are listed too.":
        "به‌یک‌باره همه‌جا اعمال می‌شود. پیش‌فرض JetBrains Mono است و قلم‌های فارسی هم در فهرست هستند.",
    "Background": "پس‌زمینه",
    "Pick the animation behind your pages — or turn it off for speed.":
        "انیمیشن پشت صفحه‌ها را انتخاب کن — یا برای سرعت خاموشش کن.",
    "Aurora (soft colour fields)": "شفق (لکه‌های رنگ نرم)",
    "Waves (drifting bands)": "موج (نوارهای شناور)",
    "Grid (moving lattice)": "شبکه (توری متحرک)",
    "Orbits (rotating rings)": "مدار (حلقه‌های گردان)",
    "Stars (twinkling dust)": "ستاره (غبار چشمک‌زن)",
    "Rain (diagonal drizzle)": "باران (نم‌نم مورب)",
    "Ripples (expanding rings)": "موج دایره‌ای (حلقه‌های بازشونده)",
    "Off (flat background)": "خاموش (پس‌زمینه‌ی ساده)",
    "Click animations": "انیمیشن کلیک",
    "Buttons dip while pressed. Turn off for a plain, instant feel.":
        "دکمه‌ها هنگام فشردن کم‌رنگ می‌شوند. برای حس ساده و بی‌درنگ خاموشش کن.",
    "Audio track": "ترک صدا",
    "Original keeps the language the video was recorded in; picking another one downloads that dub when the site offers it.":
        "«اصلی» زبان ضبط ویدیو را نگه می‌دارد؛ انتخاب زبان دیگر، در صورت وجود دوبله، همان را دانلود می‌کند.",
    "Audio language": "زبان صدا",
    "“Original” downloads the captions in the video's own language.":
        "«اصلی» زیرنویس را به زبان خود ویدیو دانلود می‌کند.",
    "Original audio language": "زبان اصلی ویدیو",
    "Arabic": "عربی",
    "Turkish": "ترکی",
    "Spanish": "اسپانیایی",
    "French": "فرانسوی",
    "German": "آلمانی",
    "Italian": "ایتالیایی",
    "Portuguese": "پرتغالی",
    "Russian": "روسی",
    "Chinese": "چینی",
    "Japanese": "ژاپنی",
    "Korean": "کره‌ای",
    "Hindi": "هندی",
    "Dutch": "هلندی",
    "Ukrainian": "اوکراینی",
    "All available": "همه‌ی زبان‌های موجود",
    "System proxy (VPN / Windows)": "پروکسی سیستم (وی‌پی‌ان / ویندوز)",
    "“System proxy” reuses the address Windows, Telegram or your VPN client already reference — nothing to retype.":
        "«پروکسی سیستم» همان نشانی‌ای را به کار می‌برد که ویندوز، تلگرام یا کلاینت وی‌پی‌ان تنظیم کرده‌اند — نیازی به تایپ دوباره نیست.",
    "HTTP, SOCKS5, or whatever the system already uses.":
        "HTTP، SOCKS5، یا همان چیزی که سیستم از قبل استفاده می‌کند.",
    "Where files land and how media is chosen.":
        "فایل‌ها کجا بروند و رسانه چطور انتخاب شود.",
    "Download folder": "پوشه‌ی دانلود",
    "Browse": "انتخاب",
    "Default quality": "کیفیت پیش‌فرض",
    "Subtitles": "زیرنویس",
    "Off": "خاموش",
    "English": "انگلیسی",
    "Persian": "فارسی",
    "Writes a .description.txt next to every video.":
        "یک فایل .description.txt کنار هر ویدیو می‌نویسد.",
    "Writes title, date, tags and source as .metadata.json.":
        "عنوان، تاریخ، برچسب‌ها و منبع را در .metadata.json می‌نویسد.",
    "Audio only": "فقط صدا",
    "Extract audio for new downloads by default.":
        "برای دانلودهای جدید به‌طور پیش‌فرض صدا استخراج می‌شود.",
    "Verify downloaded files": "بررسی فایل‌های دانلودشده",
    "ffprobe container and stream checks after each download.":
        "بررسی کانتینر و استریم با ffprobe بعد از هر دانلود.",
    "Deep verify (decode whole file)": "بررسی عمیق (رمزگشایی کل فایل)",
    "Slower, but catches damaged streams.":
        "کندتر، ولی استریم‌های خراب را می‌گیرد.",
    "Save video description": "ذخیره‌ی توضیح ویدیو",
    "Save metadata": "ذخیره‌ی متادیتا",
    "YouTube & media sites": "یوتیوب و سایت‌های رسانه",
    "Sign-in cookies and the JavaScript runtime the extractor needs.":
        "کوکی ورود و محیط اجرای JavaScript که استخراج‌کننده لازم دارد.",
    "Cookies from browser": "کوکی از مرورگر",
    "Pick the browser you are logged into YouTube with. Cookies are read locally and never uploaded.":
        "مرورگری را انتخاب کن که با آن وارد یوتیوب شده‌ای. کوکی‌ها محلی خوانده می‌شوند و هرگز آپلود نمی‌شوند.",
    "Cookies file": "فایل کوکی",
    "Optional cookies.txt": "cookies.txt اختیاری",
    "A Netscape cookies.txt export; used instead of the browser when set.":
        "فایل cookies.txt به قالب Netscape؛ כשקردیده در صورت تنظیم، جایگزین مرورگر می‌شود.",
    "Browser impersonation": "جعل هویت مرورگر",
    "Impersonates a real browser (curl-cffi). Helps sites that block plain requests.":
        "خود را جای مرورگر واقعی جا می‌زند (curl-cffi). برای سایت‌هایی که درخواست ساده را بلاک می‌کنند کمک می‌کند.",
    "JavaScript runtime": "محیط اجرای JavaScript",
    "Deno or Node lets yt-dlp unlock every YouTube format.":
        "Deno یا Node به yt-dlp اجازه می‌دهد همه‌ی فرمت‌های یوتیوب را باز کند.",
    "Re-check": "بررسی دوباره",
    "Speed & connections": "سرعت و اتصال‌ها",
    "Cap bandwidth and choose how hard the engine pushes.":
        "پهنای باند را محدود کن و شدت فشار موتور را انتخاب کن.",
    "Speed limit": "محدودیت سرعت",
    "0 means unlimited; the cap is shared across parts.":
        "۰ یعنی بی‌نهایت؛ سقف بین همه‌ی بخش‌ها مشترک است.",
    "Simultaneous downloads (global)": "دانلودهای هم‌زمان (کلی)",
    "Multi-part downloads": "دانلود چندبخشی",
    "Split ranged files across connections, resume per segment.":
        "فایل‌های بازه‌ای را بین چند اتصال تقسیم کن، هر بخش جدا ادامه یابد.",
    "Connections per file": "اتصال‌ها برای هر فایل",
    "Proxy": "پروکسی",
    "HTTP or SOCKS5, applied to the engine and to proxy tests.":
        "HTTP یا SOCKS5، روی موتور و تست پروکسی اعمال می‌شود.",
    "Use proxy": "استفاده از پروکسی",
    "Routes downloads through the proxy.":
        "دانلودها را از پروکسی عبور می‌دهد.",
    "Type": "نوع",
    "Host and port": "هاست و پورت",
    "Authentication": "احراز هویت",
    "username (optional)": "نام کاربری (اختیاری)",
    "password (optional)": "گذرواژه (اختیاری)",
    "Not tested": "تست نشده",
    "Test connection": "تست اتصال",
    "Testing proxy…": "در حال تست پروکسی…",
    "Reliability": "پایداری",
    "What happens when the network blinks.":
        "وقتی شبکه قطع و وصل می‌شود چه می‌شود.",
    "Retry attempts": "تعداد تلاش مجدد",
    "Retry delay": "تأخیر تلاش مجدد",
    "Multiplied by the attempt number.": "در شماره‌ی تلاش ضرب می‌شود.",
    "Auto resume": "ادامه‌ی خودکار",
    "Continue partial files instead of restarting them.":
        "فایل‌های نیمه‌کاره را ادامه بده، نه از صفر.",
    "Retry failed downloads on launch": "تلاش مجدد دانلودهای ناموفق هنگام اجرا",
    "Behaviour": "رفتار",
    "How the app behaves around the desktop.":
        "برنامه روی دسکتاپ چطور رفتار می‌کند.",
    "Start minimized": "شروع کوچک‌شده",
    "Close to tray": "بستن به سینی سیستم",
    "Keep queues and schedules running after the window closes.":
        "صف‌ها و زمان‌بندی‌ها بعد از بستن پنجره ادامه یابند.",
    "Desktop notifications": "اعلان‌های دسکتاپ",
    "History entries to keep": "تعداد تاریخچه‌ی نگه‌داشته‌شده",
    "Play a sound when a download finishes": "وقتی دانلود تمام شد صدا پخش کن",
    "Naming & folders": "نام‌گذاری و پوشه‌ها",
    "How files are named and where playlists land.":
        "فایل‌ها چطور نام‌گذاری شوند و پلی‌لیست‌ها کجا بروند.",
    "File name": "نام فایل",
    "Plain title": "عنوان ساده",
    "Title [quality]": "عنوان [کیفیت]",
    "Uploader - title": "آپلودکننده - عنوان",
    "Merge container": "کانتینر ادغام",
    "Automatic": "خودکار",
    "Playlist into its own folder": "پلی‌لیست در پوشه‌ی خودش",
    "Every playlist gets a folder named after it.":
        "هر پلی‌لیست یک پوشه به نام خودش می‌گیرد.",
    "Playlist items to load": "آیتم‌های پلی‌لیست برای بارگذاری",
    "Tools": "ابزارها",
    "FFmpeg powers merging, audio extraction and integrity checks.":
        "FFmpeg ادغام، استخراج صدا و بررسی صحت را ممکن می‌کند.",
    "FFmpeg folder": "پوشه‌ی FFmpeg",
    "Auto-detect": "تشخیص خودکار",
    "Locate": "انتخاب",

    # ---------------------------------------------------------------- dialogs
    "What are we grabbing?": "چه چیزی می‌گیریم؟",
    "Paste a video, playlist or direct file link. cbnLoad picks the right engine.":
        "لینک ویدیو، پلی‌لیست یا فایل مستقیم را بچسبان. cbnLoad موتور درست را انتخاب می‌کند.",
    "https://…": "https://…",
    "Auto": "خودکار",
    "Video": "ویدیو",
    "File": "فایل",
    "Preview info": "پیش‌نمایش",
    "No preview yet": "هنوز پیش‌نمایشی نیست",
    "Preview shows the real title, quality and size before you commit.":
        "پیش‌نمایش عنوان واقعی، کیفیت و اندازه را قبل از شروع نشان می‌دهد.",
    "Max quality": "بالاترین کیفیت",
    "Save to": "ذخیره در",
    "Save video description (.txt)": "ذخیره‌ی توضیح ویدیو (.txt)",
    "Save metadata (.json)": "ذخیره‌ی متادیتا (.json)",
    "Download now": "همین حالا دانلود کن",
    "Add to queue": "افزودن به صف",
    "Schedule": "زمان‌بندی",
    "Pick from playlist…": "انتخاب از پلی‌لیست…",
    "Start download": "شروع دانلود",
    "Save schedule": "ذخیره‌ی زمان‌بندی",
    "Paste a link first.": "اول یک لینک بچسبان.",
    "Reading the page…": "در حال خواندن صفحه…",
    "Talking to the site extractor.": "در حال گفتگو با استخراج‌کننده‌ی سایت.",
    "Enter a valid http(s) link.": "یک لینک http(s) معتبر وارد کن.",
    "Pick a time in the future.": "زمانی در آینده انتخاب کن.",
    "Choose videos": "ویدیوها را انتخاب کن",
    "Playlist or channel URL": "نشانی پلی‌لیست یا کانال",
    "Load playlist": "بارگذاری پلی‌لیست",
    "Nothing loaded yet.": "هنوز چیزی بارگذاری نشده.",
    "Reading the collection…": "در حال خواندن مجموعه…",
    "Select all": "انتخاب همه",
    "Add selected": "افزودن انتخاب‌شده‌ها",
    "Select at least one video.": "حداقل یک ویدیو انتخاب کن.",
    "Playlist picker": "انتخابگر پلی‌لیست",
    "No downloadable videos were found in this collection.":
        "هیچ ویدیوی قابل‌دانلودی در این مجموعه پیدا نشد.",
    "Could not read the collection:": "خواندن مجموعه ممکن نشد:",

    # --------------------------------------------------------------- statuses
    "Done": "تکمیل",
    "Cancelled": "لغوشده",
    "Analyzing": "در حال بررسی",
    "Merging and finalizing…": "در حال ادغام و نهایی‌سازی…",
    "Downloading": "در حال دانلود",
    "saved to": "ذخیره در",
    "ETA": "زمان مانده",
    "Proxy refused": "پروکسی اتصال را رد کرد",
    "Failed — retry from the card menu":
        "ناموفق — از منوی کارت دوباره تلاش کن",
    "Waiting for a slot": "در انتظار یک جای خالی",
    "Added to the bench": "به میز کار اضافه شد",
    "Schedule fired": "زمان‌بندی اجرا شد",
    "Added": "افزوده شد",
    "FFmpeg ready": "FFmpeg آماده است",
    "FFmpeg found, ffprobe missing — integrity checks disabled.":
        "FFmpeg پیدا شد، ffprobe نیست — بررسی صحت خاموش است.",
    "FFmpeg not found — merging and verification unavailable.":
        "FFmpeg پیدا نشد — ادغام و بررسی صحت در دسترس نیست.",
    "No JavaScript runtime found — install Deno or Node for full YouTube support (some formats need it).":
        "محیط اجرای JavaScript پیدا نشد — برای پشتیبانی کامل یوتیوب Deno یا Node نصب کن (بعضی فرمت‌ها به آن نیاز دارند).",

    # ----------------------------------------------------- quality + cookies
    "When the chosen quality is missing": "وقتی کیفیت انتخاب‌شده موجود نیست",
    "Download the closest quality": "نزدیک‌ترین کیفیت را دانلود کن",
    "Ask me — list the available qualities": "از من بپرس — کیفیت‌های موجود را نشان بده",
    "A 480p request on a video that only has 560p either lands on 560p, or asks you first.":
        "درخواست ۴۸۰p روی ویدیویی که فقط ۵۶۰p دارد، یا ۵۶۰p دانلود می‌شود یا اول از تو می‌پرسد.",
    "Download": "دانلود",
    "Pick a quality": "انتخاب کیفیت",
    "That quality is not available": "آن کیفیت موجود نیست",
    "Available quality": "کیفیت‌های موجود",
    "You can change the default in Settings → Downloads: always take the closest quality, or always ask.":
        "می‌توانی پیش‌فرض را در تنظیمات → دانلودها عوض کنی: همیشه نزدیک‌ترین کیفیت، یا همیشه پرسیدن.",
    "Auto-detect (recommended)": "تشخیص خودکار (پیشنهادی)",
    "Find cookies": "پیدا کردن کوکی",
    "Sign in…": "ورود…",
    "Opens YouTube in your browser so you can sign in; then press “Find cookies”.":
        "یوتیوب را در مرورگر باز می‌کند تا وارد شوی؛ بعد «پیدا کردن کوکی» را بزن.",
    "Found": "پیدا شد",
    "No Firefox-family profile found on this machine.":
        "هیچ پروفایل فایرفاکسی روی این سیستم پیدا نشد.",
    "Pick the browser you are logged into YouTube with — Zen is supported too. Auto reads the profile with a live YouTube session. Cookies are read locally and never uploaded.":
        "مرورگری را انتخاب کن که با آن وارد یوتیوب شده‌ای — Zen هم پشتیبانی می‌شود. حالت خودکار پروفایلی را می‌خواند که ورود یوتیوب زنده دارد. کوکی‌ها محلی خوانده می‌شوند و هرگز آپلود نمی‌شوند.",
    "Segoe UI is the default; monospace and Persian faces are listed too.":
        "پیش‌فرض Segoe UI است؛ قلم‌های مونو و فارسی هم در فهرست هستند.",
    "Stars (breathing sky, shooting stars)": "ستاره (آسمان نفس‌کش، شهاب‌های گاه‌به‌گاه)",
    "Nebula (drifting clouds)": "سحابی (ابرهای شناور)",
    "Snow (slow falling flakes)": "برف (دانه‌های آرام)",
    "Bokeh (floating lights)": "بوکه (نورهای شناور)",
    "Smooth animations": "انیمیشن‌های نرم",
    "Buttons settle softly and pages fade in. Turn off for a plain, instant feel.":
        "دکمه‌ها آرام برمی‌گردند و صفحه‌ها نرم محو می‌شوند. برای حس ساده و بی‌درنگ خاموشش کن.",
    "Petals (drifting blossoms)": "گلبرگ (شکوفه‌های شناور)",
    "Silk (flowing ribbons)": "ابریشم (روبان‌های روان)",
    "Constellation (linked stars)": "صورت فلکی (ستاره‌های پیوسته)",
    "Haze (rolling fog)": "مه (غبارِ غلتان)",

    # ------------------------------------------------- filter toolbar / cards
    "Search title, link or site…": "جست‌وجوی عنوان، لینک یا سایت…",
    "All types": "همه‌ی نوع‌ها",
    "Video": "ویدیو",
    "Audio": "صدا",
    "File": "فایل",
    "Files": "فایل‌ها",
    "Playlists": "پلی‌لیست",
    "Playlist": "پلی‌لیست",
    "Media": "رسانه",
    "Smart order": "ترتیب هوشمند",
    "Newest first": "جدیدترین اول",
    "Oldest first": "قدیمی‌ترین اول",
    "Largest first": "بزرگ‌ترین اول",
    "Name A–Z": "نام (الف–ی)",
    "No matches": "چیزی پیدا نشد",
    "Nothing here matches the current filters. Clear the search or pick another category.":
        "هیچ‌چیز با فیلترهای فعلی جور نیست. جست‌وجو را پاک کن یا دسته‌ی دیگری انتخاب کن.",
    "Downloading": "در حال دانلود",
    "Waiting in line": "در نوبت",
    "Finished": "تمام‌شده",
}

_REVERSE: Dict[str, str] = {v: k for k, v in TR.items() if k != v}


def current_language() -> str:
    return _STATE["lang"]


def set_language(code: str) -> str:
    _STATE["lang"] = code if code in dict(LANGUAGES).values() else _DEFAULT
    # Mirroring is part of the language, not something the caller remembers to
    # do. Setting it here means the very first window is laid out in the saved
    # direction instead of inheriting Persian RTL and only fixing itself after
    # the user picks English again.
    app = QApplication.instance()
    if app is not None:
        app.setLayoutDirection(
            Qt.RightToLeft if _STATE["lang"] == "fa" else Qt.LeftToRight
        )
    return _STATE["lang"]


def is_persian() -> bool:
    return _STATE["lang"] == "fa"


def tr(text: str) -> str:
    """Translate one string, both directions, ignoring surrounding spaces."""
    if not text:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    body = text.strip()
    if is_persian():
        return lead + TR.get(body, body) + trail
    return lead + _REVERSE.get(body, body) + trail


def fmt(template: str, **kwargs) -> str:
    return tr(template).format(**kwargs)


# ---------------------------------------------------------------- tree walk
_TEXT_WIDGETS = (QLabel, QPushButton, QCheckBox, QRadioButton, QGroupBox)


def _translate_combo(combo: QComboBox) -> None:
    for index in range(combo.count()):
        text = combo.itemText(index)
        if not text:
            continue
        translated = tr(text)
        if translated != text:
            combo.setItemText(index, translated)


def apply_tree(root: Optional[QWidget]) -> None:
    """Swap every known string inside ``root`` for the current language."""
    if root is None:
        return
    try:
        widgets: Iterable[QWidget] = [root] + root.findChildren(QWidget)
    except RuntimeError:
        return
    for widget in widgets:
        try:
            if isinstance(widget, _TEXT_WIDGETS):
                text = widget.text()
                if text:
                    translated = tr(text)
                    if translated != text:
                        widget.setText(translated)
                tip = widget.toolTip()
                if tip:
                    widget.setToolTip(tr(tip))
            if isinstance(widget, QLineEdit):
                placeholder = widget.placeholderText()
                if placeholder:
                    widget.setPlaceholderText(tr(placeholder))
                tip = widget.toolTip()
                if tip:
                    widget.setToolTip(tr(tip))
            if isinstance(widget, QComboBox):
                _translate_combo(widget)
                tip = widget.toolTip()
                if tip:
                    widget.setToolTip(tr(tip))
            if isinstance(widget, QTabWidget):
                for index in range(widget.count()):
                    widget.setTabText(index, tr(widget.tabText(index)))
        except RuntimeError:
            continue

    title = root.windowTitle()
    if title:
        root.setWindowTitle(tr(title))
    log.debug("language applied: %s", _STATE["lang"])
