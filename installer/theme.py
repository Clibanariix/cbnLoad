"""The installer's look: one dark palette and the stylesheet built from it."""
from __future__ import annotations

BG_TOP = "#0d1326"
BG_BOTTOM = "#05070e"
CARD = "#0b0f1c"
TEXT = "#eef2ff"
MUTED = "#8f9cba"
DIM = "#5d6a86"
ACCENT = "#7c5cff"
ACCENT_HOVER = "#927bff"
ACCENT_DEEP = "#5b3ce0"
CYAN = "#22d3ee"
PINK = "#ff5c8a"
LINE = "rgba(255, 255, 255, 0.09)"
FIELD = "rgba(255, 255, 255, 0.05)"

PRODUCT = "cbnLoad"
FONT_STACK = '"Segoe UI", "Tahoma", "Vazirmatn", "IRANSans"'

# Persian copy lives here so a language switch is one dictionary later.
STRINGS = {
    "setup_title": "نصب cbnLoad",
    "welcome_title": "به cbnLoad خوش آمدید",
    "welcome_sub": "دانلودر مدرن برای ویندوز — سریع، تمیز و فارسی.",
    "welcome_body": (
        "این برنامه ویدیو و فایل را از هر سایتی که yt-dlp پشتیبانی می‌کند "
        "می‌گیرد، با چند اتصال هم‌زمان دانلود می‌کند و در صورت قطع شدن از "
        "همان‌جا ادامه می‌دهد."
    ),
    "bullet_1": "چند اتصال هم‌زمان و ادامه‌ی دانلود نیمه‌کاره",
    "bullet_2": "چهل تم، رابط فارسی و انگلیسی",
    "bullet_3": "بدون تبلیغ، بدون حساب کاربری، بدون ارسال داده",
    "license_title": "شرایط استفاده",
    "location_title": "پوشه‌ی نصب",
    "location_sub": "هر جایی که دوست داری نصبش کن؛ پیشنهاد ما همین مسیر است.",
    "options_title": "میانبرها",
    "options_sub": "هرکدام را خواستی روشن بگذار.",
    "opt_desktop": "میانبر روی دسکتاپ",
    "opt_desktop_sub": "یک آیکن کنار بقیه‌ی برنامه‌ها",
    "opt_start": "میانبر در منوی استارت",
    "opt_launch": "بعد از نصب اجرا شود",
    "opt_ffmpeg": "FFmpeg را هم نصب کن",
    "opt_ffmpeg_sub": "برای ویدیو، صدا و بررسی صحت لازم است. حدود ۱۵۰ مگابایت فضای بیشتر.",
    "ffmpeg_skip": "برای دانلود فایل‌های معمولی لازم نیست. اگر بعداً خواستی، در تنظیمات → ابزارها مسیرش را بده.",
    "ffmpeg_working": "در حال نصب FFmpeg…",
    "ffmpeg_done": "FFmpeg نصب شد. ویدیو و صدا از اول کار می‌کنند.",
    "ffmpeg_failed": "FFmpeg نصب نشد. بعداً در تنظیمات → ابزارها مسیرش را بده.",
    "installing_title": "در حال نصب…",
    "installing_sub": "چند لحظه صبر کن، همه‌چیز آماده می‌شود.",
    "step_prepare": "آماده‌سازی پوشه‌ها",
    "step_files": "نوشتن فایل‌های برنامه",
    "step_shortcuts": "ساختن میانبرها",
    "step_register": "ثبت در لیست برنامه‌ها",
    "finish_title": "cbnLoad نصب شد",
    "finish_sub": "حالا می‌توانی دانلود را شروع کنی.",
    "back": "قبلی",
    "next": "ادامه",
    "install": "نصب کن",
    "finish": "پایان",
    "cancel": "انصراف",
    "browse": "انتخاب پوشه…",
    "space": "فضای آزاد",
    "already": "قبلاً در این مسیر نصب شده و به‌روز می‌شود.",
    "bad_path": "این مسیر قابل نوشتن نیست. مسیر دیگری انتخاب کن.",
    "running": "cbnLoad در حال اجراست. برای نصب، اول ببندش.",
    "failed": "نصب ناتمام ماند",
    "close": "بستن",
    "minimise": "کوچک کردن",
}


def stylesheet() -> str:
    return f"""
    QWidget {{
        color: {TEXT};
        font-family: {FONT_STACK};
        font-size: 13px;
    }}
    /* Qt ignores line-height in QSS, so the paragraph copy carries its leading
       as rich text instead (see pages._label) — these rules only set size. */
    QLabel#title {{ font-size: 26px; font-weight: 700; color: {TEXT}; }}
    QLabel#subtitle {{ font-size: 13px; color: {MUTED}; padding-top: 2px; }}
    QLabel#body {{ font-size: 13px; color: {MUTED}; }}
    QLabel#bullet {{ font-size: 13px; color: {TEXT}; }}
    QLabel#small {{ font-size: 11px; color: {DIM}; padding-top: 2px; }}
    QLabel#brand {{ font-size: 15px; font-weight: 700; letter-spacing: 0.5px; }}
    QLabel#tag {{ font-size: 10px; color: {MUTED}; }}
    QLabel#step {{ font-size: 12px; color: {MUTED}; }}

    QLineEdit {{
        background: {FIELD};
        border: 1px solid {LINE};
        border-radius: 11px;
        padding: 11px 13px;
        font-size: 13px;
        selection-background-color: {ACCENT};
    }}
    QLineEdit:focus {{ border: 1px solid {ACCENT}; background: rgba(124, 92, 255, 0.10); }}

    QTextBrowser {{
        background: rgba(255, 255, 255, 0.035);
        border: 1px solid {LINE};
        border-radius: 13px;
        padding: 16px 20px;
        font-size: 12px;
        color: {MUTED};
    }}
    QScrollBar:vertical {{
        background: transparent; width: 8px; margin: 4px 0 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.16); border-radius: 4px; min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{ background: rgba(255, 255, 255, 0.28); }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

    QPushButton#primary {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {ACCENT}, stop:1 {ACCENT_DEEP});
        border: none; border-radius: 12px; padding: 12px 30px;
        font-size: 13px; font-weight: 700; color: #ffffff;
    }}
    QPushButton#primary:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {ACCENT_HOVER}, stop:1 {ACCENT});
    }}
    QPushButton#primary:pressed {{ background: {ACCENT_DEEP}; }}
    QPushButton#primary:disabled {{
        background: rgba(124, 92, 255, 0.22); color: rgba(255, 255, 255, 0.45);
    }}

    QPushButton#ghost {{
        background: transparent; border: 1px solid {LINE}; border-radius: 12px;
        padding: 11px 24px; font-size: 13px; color: {MUTED};
    }}
    QPushButton#ghost:hover {{
        background: rgba(255, 255, 255, 0.05); color: {TEXT};
        border: 1px solid rgba(255, 255, 255, 0.18);
    }}
    QPushButton#ghost:disabled {{ color: {DIM}; border: 1px solid rgba(255,255,255,0.05); }}

    QPushButton#window {{
        background: transparent; border: none; border-radius: 8px;
        font-size: 15px; color: {MUTED};
    }}
    QPushButton#window:hover {{ background: rgba(255, 255, 255, 0.08); color: {TEXT}; }}
    QPushButton#windowClose {{
        background: transparent; border: none; border-radius: 8px;
        font-size: 15px; color: {MUTED};
    }}
    QPushButton#windowClose:hover {{ background: rgba(255, 92, 138, 0.85); color: #ffffff; }}

    QPushButton#link {{
        background: transparent; border: none; padding: 0;
        font-size: 11px; color: {MUTED}; text-align: right;
    }}
    QPushButton#link:hover {{ color: {ACCENT_HOVER}; }}

    QFrame#card {{
        background: rgba(255, 255, 255, 0.035);
        border: 1px solid {LINE};
        border-radius: 15px;
    }}
    QFrame#divider {{ background: {LINE}; max-height: 1px; border: none; }}
    QToolTip {{
        background: {CARD}; color: {TEXT}; border: 1px solid {LINE};
        border-radius: 8px; padding: 6px 9px;
    }}
    """
