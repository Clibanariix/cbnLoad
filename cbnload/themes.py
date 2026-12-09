"""Theme manager: forty curated palettes compiled into one stylesheet.

Changing the theme re-generates the QSS and re-polishes every widget, so the
whole window (dialogs included, the logo and progress gradients) switches live
with no restart.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    subtitle: str
    light: bool
    bg: str
    sidebar: str
    surface: str
    surface_alt: str
    border: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_text: str
    success: str
    warning: str
    danger: str
    sidebar_text: str = ""

    @property
    def muted_sidebar(self) -> str:
        return self.sidebar_text or self.muted

    def swatches(self) -> List[str]:
        return [self.bg, self.surface, self.accent, self.accent_hover, self.text]


THEMES: Dict[str, Theme] = {
    # 1 ── the brand purple, pulled from the logo
    "mocha": Theme(
        key="mocha", name="بنفش چسی", subtitle="بنفش برند · Catppuccin بنفش قلقلی",
        light=False,
        bg="#16121d", sidebar="#110d17", surface="#1f1a2b", surface_alt="#2a2339",
        border="#3a3048", text="#ece6f6", muted="#a69bb8",
        accent="#a855f7", accent_hover="#c084fc", accent_text="#140a20",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#a99cc0",
    ),
    # 2 ── free as wings, white on air
    "sky": Theme(
        key="sky", name="سفید مثل بال‌های آزادی",
        subtitle="آزاد مثل بال · Light",
        light=True,
        bg="#fdfcff", sidebar="#f5f2fb", surface="#fbf9ff", surface_alt="#f0ebfa",
        border="#e4dcf2", text="#12101a", muted="#6c6180",
        accent="#8b5cf6", accent_hover="#a78bfa", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#4a405c",
    ),
    # 3 ── crimson spring
    "crimson": Theme(
        key="crimson", name="قرمز بهاران خون",
        subtitle="قرمز بهاری · Dark",
        light=False,
        bg="#100407", sidebar="#150508", surface="#20090f", surface_alt="#2d0d16",
        border="#40141f", text="#ffe9ee", muted="#c9a1ad",
        accent="#f43f5e", accent_hover="#fb7185", accent_text="#1a0509",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
    ),
    # 4 ── void black, redesigned: true black with a violet breath
    "amoled": Theme(
        key="amoled", name="مشکی مشکی", subtitle="سیاه مطلق · Void",
        light=False,
        bg="#000000", sidebar="#000000", surface="#08070c", surface_alt="#12111a",
        border="#211f2d", text="#f7f4ff", muted="#8b8799",
        accent="#8b5cf6", accent_hover="#a78bfa", accent_text="#07030f",
        success="#4ade80", warning="#facc15", danger="#fb7185",
        sidebar_text="#898593",
    ),
    # 5 ── the liberty emerald
    "liberty": Theme(
        key="liberty", name="زمرّد رها", subtitle="سبز آزادی · Dark",
        light=False,
        bg="#05120f", sidebar="#040d0b", surface="#0c1f1a", surface_alt="#122b24",
        border="#1d3a30", text="#e9f7f1", muted="#8fb3a6",
        accent="#2dd4bf", accent_hover="#f5c76a", accent_text="#04140f",
        success="#4ade80", warning="#f5c76a", danger="#fb7185",
        sidebar_text="#7fa79a",
    ),
    # 6 ── desert gold
    "gold": Theme(
        key="gold", name="طلای کویر", subtitle="طلای گرم · Dark",
        light=False,
        bg="#16120a", sidebar="#100d07", surface="#221b10", surface_alt="#2e2416",
        border="#413320", text="#fbf3e4", muted="#bfae91",
        accent="#f5b942", accent_hover="#fcd34d", accent_text="#1a1206",
        success="#86efac", warning="#fcd34d", danger="#fb7185",
        sidebar_text="#b5a488",
    ),
    # 7 ── lotus pink
    "lotus": Theme(
        key="lotus", name="نیلوفری", subtitle="گل نیلوفر · Dark",
        light=False,
        bg="#150f22", sidebar="#100b1a", surface="#20182f", surface_alt="#2b203f",
        border="#3b2b53", text="#f6ecff", muted="#b2a0cb",
        accent="#ec4899", accent_hover="#f472b6", accent_text="#1b0713",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#a795c1",
    ),
    # 8 ── northern moonlight
    "moonlight": Theme(
        key="moonlight", name="مهتاب شمال", subtitle="ماه آبی · Dark",
        light=False,
        bg="#0b1116", sidebar="#070c10", surface="#131c24", surface_alt="#1b2731",
        border="#28374a", text="#e8f2fa", muted="#8fa6b8",
        accent="#7dd3fc", accent_hover="#bae6fd", accent_text="#040d14",
        success="#4ade80", warning="#fcd34d", danger="#fb7185",
        sidebar_text="#8ba2b4",
    ),
    # 9 ── saffron smoke
    "saffron": Theme(
        key="saffron", name="زعفران و دود", subtitle="زعفران دودی · Dark",
        light=False,
        bg="#17120d", sidebar="#120e09", surface="#241c14", surface_alt="#31261b",
        border="#463624", text="#fbf2e6", muted="#c0aa8f",
        accent="#f59e0b", accent_hover="#fbbf24", accent_text="#1a1004",
        success="#86efac", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#b8a186",
    ),
    # 10 ── persian gulf
    "gulf": Theme(
        key="gulf", name="اقیانوس پارس", subtitle="آبی خلیج · Dark",
        light=False,
        bg="#04121a", sidebar="#030d14", surface="#071f2c", surface_alt="#0b2b3a",
        border="#123a4d", text="#e4f6ff", muted="#87b3c4",
        accent="#22d3ee", accent_hover="#38bdf8", accent_text="#031219",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#84aec0",
    ),
    # 11 ── sapphire
    "sapphire": Theme(
        key="sapphire", name="یاقوت کبود", subtitle="آبی نیمه‌شب · Dark",
        light=False,
        bg="#060c18", sidebar="#040913", surface="#0c1626", surface_alt="#132238",
        border="#1e3450", text="#e6f0ff", muted="#8ba3c4",
        accent="#3b82f6", accent_hover="#60a5fa", accent_text="#04101f",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#89a1c0",
    ),
    # 12 ── pomegranate night
    "anaar": Theme(
        key="anaar", name="شب انار", subtitle="انارِ سرخ · Dark",
        light=False,
        bg="#14060f", sidebar="#100409", surface="#1f0a17", surface_alt="#2b0e1f",
        border="#40152c", text="#ffe6f2", muted="#c79ab3",
        accent="#e11d74", accent_hover="#f43f8e", accent_text="#1a0310",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#c398ae",
    ),
    # 13 ── laughing pistachio
    "pistachio": Theme(
        key="pistachio", name="پستهٔ خندان", subtitle="سبزِ روشن · Light",
        light=True,
        bg="#fbfdf6", sidebar="#f2f7e8", surface="#f9fcf2", surface_alt="#eaf2dc",
        border="#d7e3c4", text="#17200f", muted="#66755a",
        accent="#65a30d", accent_hover="#84cc16", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#566549",
    ),
    # 14 ── old copper
    "copper": Theme(
        key="copper", name="مسِ کهنه", subtitle="مسی گرم · Dark",
        light=False,
        bg="#150d08", sidebar="#110a06", surface="#21140c", surface_alt="#2e1c10",
        border="#452a18", text="#fdece0", muted="#c0a08a",
        accent="#d97706", accent_hover="#f59e0b", accent_text="#170a03",
        success="#86efac", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#b99a84",
    ),
    # 15 ── silver orchid
    "orchid": Theme(
        key="orchid", name="ارکیدهٔ نقره‌ای", subtitle="بنفش روشن · Light",
        light=True,
        bg="#fbf8ff", sidebar="#f4eefb", surface="#f9f4ff", surface_alt="#eee4fa",
        border="#ddd0ef", text="#1a1226", muted="#6f6285",
        accent="#a855f7", accent_hover="#8b5cf6", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#5f5276",
    ),
    # 16 ── forge ember
    "ember": Theme(
        key="ember", name="اخگر کوره", subtitle="نارنجی زغال · Dark",
        light=False,
        bg="#140a06", sidebar="#100704", surface="#20110a", surface_alt="#2d1810",
        border="#452415", text="#ffefe4", muted="#c49a86",
        accent="#f97316", accent_hover="#fb923c", accent_text="#170802",
        success="#4ade80", warning="#fcd34d", danger="#fb7185",
        sidebar_text="#bd9380",
    ),
    # 17 ── calm jade
    "jade": Theme(
        key="jade", name="یشمِ آرام", subtitle="یشم روشن · Light",
        light=True,
        bg="#f6fbf8", sidebar="#eaf5ef", surface="#f3faf6", surface_alt="#e2f1e9",
        border="#c9e2d5", text="#0e1f18", muted="#5b7a6c",
        accent="#10b981", accent_hover="#34d399", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#4f6b5e",
    ),
    # 18 ── night stone
    "obsidian": Theme(
        key="obsidian", name="سنگِ شب", subtitle="ابسیدین · Dark",
        light=False,
        bg="#070a0c", sidebar="#050708", surface="#0e1418", surface_alt="#162025",
        border="#223237", text="#e7f1f3", muted="#8aa0a6",
        accent="#67e8f9", accent_hover="#22d3ee", accent_text="#04141a",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#879ca2",
    ),
    # 19 ── damask rose
    "rose": Theme(
        key="rose", name="گلِ محمدی", subtitle="صورتی خاکی · Light",
        light=True,
        bg="#fff9fa", sidebar="#fdeff2", surface="#fff5f7", surface_alt="#fbe4ea",
        border="#f2ccd6", text="#21121a", muted="#7d6470",
        accent="#f43f5e", accent_hover="#fb7185", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#6d5560",
    ),
    # 20 ── cool mint
    "mint": Theme(
        key="mint", name="نعنای خنک", subtitle="فیروزه‌ای روشن · Light",
        light=True,
        bg="#f7fdfb", sidebar="#ebf9f4", surface="#f2fcf8", surface_alt="#dff5ec",
        border="#c6e9db", text="#0d1f19", muted="#587a6d",
        accent="#14b8a6", accent_hover="#2dd4bf", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#4c6b5f",
    ),
    # 21 ── the longest night
    "yalda": Theme(
        key="yalda", name="شبِ یلدا", subtitle="نیلیِ انار · Dark",
        light=False,
        bg="#0b0718", sidebar="#080413", surface="#141024", surface_alt="#1e1833",
        border="#2e2547", text="#f2ecff", muted="#a49ac0",
        accent="#ef4444", accent_hover="#fb7185", accent_text="#1a0508",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#a79dbf",
    ),
    # 22 ── the mourning of a legend
    "siavash": Theme(
        key="siavash", name="خونِ سیاوش", subtitle="سرخِ سوگ · Dark",
        light=False,
        bg="#120305", sidebar="#0d0203", surface="#1e0709", surface_alt="#2b0b0e",
        border="#42141a", text="#ffe8e8", muted="#c69b9f",
        accent="#dc2626", accent_hover="#f87171", accent_text="#170304",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#c0969a",
    ),
    # 23 ── Isfahan's turquoise dome
    "gonbad": Theme(
        key="gonbad", name="گنبدِ فیروزه", subtitle="فیروزه‌ی اصفهان · Dark",
        light=False,
        bg="#03151a", sidebar="#020f13", surface="#07242b", surface_alt="#0a3038",
        border="#124450", text="#e2fbfc", muted="#8bb6bc",
        accent="#2dd4bf", accent_hover="#67e8f9", accent_text="#02181c",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#86b1b7",
    ),
    # 24 ── a glass of Shiraz
    "shiraz": Theme(
        key="shiraz", name="شرابِ شیراز", subtitle="بوردوی کهنه · Dark",
        light=False,
        bg="#150510", sidebar="#10030c", surface="#220a1b", surface_alt="#300f26",
        border="#48163a", text="#ffeaf3", muted="#c39ab2",
        accent="#be123c", accent_hover="#fb7185", accent_text="#1a0410",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#bd94ac",
    ),
    # 25 ── Herat indigo
    "herat": Theme(
        key="herat", name="نیلیِ هرات", subtitle="نیلیِ کهن · Dark",
        light=False,
        bg="#070b1c", sidebar="#050815", surface="#0d1428", surface_alt="#141d36",
        border="#202c4d", text="#e8eaff", muted="#98a0c2",
        accent="#6366f1", accent_hover="#818cf8", accent_text="#050715",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#959dbf",
    ),
    # 26 ── northern tea house
    "chai": Theme(
        key="chai", name="چایِ شمال", subtitle="کرمِ گرم · Light",
        light=True,
        bg="#fdf8f1", sidebar="#f7efe3", surface="#fdfaf5", surface_alt="#f2e6d5",
        border="#e2d0b8", text="#211709", muted="#7a6a55",
        accent="#b45309", accent_hover="#d97706", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#6d5e4a",
    ),
    # 27 ── the Caspian shore
    "khezr": Theme(
        key="khezr", name="دریای خزر", subtitle="آبیِ ساحلی · Light",
        light=True,
        bg="#f5fbff", sidebar="#e8f4fc", surface="#f9fdff", surface_alt="#dcedf9",
        border="#c3dced", text="#0a1b28", muted="#557084",
        accent="#0284c7", accent_hover="#0ea5e9", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#4d6779",
    ),
    # 28 ── Hormuz at sunset
    "hormoz": Theme(
        key="hormoz", name="غروبِ هرمز", subtitle="مرجان و بنفش · Dark",
        light=False,
        bg="#170a12", sidebar="#12070e", surface="#24101d", surface_alt="#331628",
        border="#4d2038", text="#ffe9f0", muted="#c39aab",
        accent="#fb7185", accent_hover="#fdba74", accent_text="#1a060c",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#bd96a7",
    ),
    # 29 ── Damavand ice
    "damavand": Theme(
        key="damavand", name="یخِ دماوند", subtitle="سفیدِ سرد · Light",
        light=True,
        bg="#f6fafd", sidebar="#e9f2f9", surface="#fbfdff", surface_alt="#e2eef7",
        border="#c8dbe9", text="#0d1a24", muted="#58707f",
        accent="#0891b2", accent_hover="#06b6d4", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#506876",
    ),
    # 30 ── the Sistan wind
    "sistan": Theme(
        key="sistan", name="بادِ سیستان", subtitle="خاکستریِ آبی · Dark",
        light=False,
        bg="#0a0f14", sidebar="#070b0f", surface="#111920", surface_alt="#18242e",
        border="#26353f", text="#e6eff5", muted="#8ba0ad",
        accent="#38bdf8", accent_hover="#7dd3fc", accent_text="#04121a",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#879ca9",
    ),
    # 31 ── Judas tree blossom
    "arghavan": Theme(
        key="arghavan", name="ارغوان", subtitle="بنفشِ بهاری · Light",
        light=True,
        bg="#fdf7fc", sidebar="#f8ecf7", surface="#fdf9fd", surface_alt="#f5e5f4",
        border="#e6cde4", text="#20101e", muted="#7c6379",
        accent="#c026d3", accent_hover="#e879f9", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#6f576c",
    ),
    # 32 ── Neyshabur turquoise
    "neyshabur": Theme(
        key="neyshabur", name="فیروزهٔ نیشابور", subtitle="فیروزه‌ای روشن · Light",
        light=True,
        bg="#f4fcfb", sidebar="#e6f7f5", surface="#f8fdfd", surface_alt="#dcf3f0",
        border="#bfe4df", text="#0a1f1d", muted="#537874",
        accent="#0d9488", accent_hover="#14b8a6", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#4b6e6a",
    ),
    # 33 ── desert moonlight
    "kavir": Theme(
        key="kavir", name="مهتابِ کویر", subtitle="نقره بر شن · Dark",
        light=False,
        bg="#15120d", sidebar="#100e0a", surface="#211c15", surface_alt="#2e271d",
        border="#453b2c", text="#f6f0e4", muted="#b8ab94",
        accent="#cbd5e1", accent_hover="#f8fafc", accent_text="#1a1712",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#b3a68f",
    ),
    # 34 ── lime over charcoal
    "zagh": Theme(
        key="zagh", name="شبِ زاغ", subtitle="خاکستری و لیمو · Dark",
        light=False,
        bg="#0c0d0a", sidebar="#090a07", surface="#14160f", surface_alt="#1d2016",
        border="#2d3223", text="#f1f5e6", muted="#a3ac90",
        accent="#a3e635", accent_hover="#bef264", accent_text="#0d1206",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#9ea78b",
    ),
    # 35 ── spring green
    "nowruz": Theme(
        key="nowruz", name="سبزهٔ نوروز", subtitle="سبزِ بهاری · Light",
        light=True,
        bg="#f7fdf2", sidebar="#ecf8e3", surface="#fafef6", surface_alt="#e4f4d7",
        border="#cbe5b5", text="#13200b", muted="#5f7650",
        accent="#16a34a", accent_hover="#22c55e", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#55704a",
    ),
    # 36 ── Kashan silk
    "kashan": Theme(
        key="kashan", name="ابریشمِ کاشان", subtitle="تراکوتای گرم · Light",
        light=True,
        bg="#fdf8f4", sidebar="#f9eee6", surface="#fdfaf7", surface_alt="#f6e6da",
        border="#e8d0c0", text="#241508", muted="#7d6552",
        accent="#c2410c", accent_hover="#ea580c", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#6f5a49",
    ),
    # 37 ── Alborz snow
    "alborz": Theme(
        key="alborz", name="برفِ البرز", subtitle="بنفشِ سرد · Light",
        light=True,
        bg="#f8f9ff", sidebar="#eef0fb", surface="#fbfbff", surface_alt="#e7e9f8",
        border="#d4d7ee", text="#131628", muted="#646a89",
        accent="#4f46e5", accent_hover="#6366f1", accent_text="#ffffff",
        success="#15803d", warning="#b45309", danger="#be123c",
        sidebar_text="#585e7c",
    ),
    # 38 ── shepherd's smoke
    "choopan": Theme(
        key="choopan", name="دودِ چوپان", subtitle="خزه و دود · Dark",
        light=False,
        bg="#0d110e", sidebar="#0a0d0b", surface="#151b16", surface_alt="#1e261f",
        border="#303b30", text="#eef5ea", muted="#9aab98",
        accent="#65a30d", accent_hover="#a3e635", accent_text="#0b1205",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#95a693",
    ),
    # 39 ── peacock feather
    "tavous": Theme(
        key="tavous", name="پرِ طاووس", subtitle="نیلی و ارغوان · Dark",
        light=False,
        bg="#080a1a", sidebar="#060813", surface="#111428", surface_alt="#191d36",
        border="#282e52", text="#eceaff", muted="#9d9fc4",
        accent="#a78bfa", accent_hover="#c4b5fd", accent_text="#0b0618",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#989ac0",
    ),
    # 40 ── Awraman forest night
    "ouraman": Theme(
        key="ouraman", name="شبِ اورامان", subtitle="جنگل و زر · Dark",
        light=False,
        bg="#08120c", sidebar="#060e09", surface="#0e1d14", surface_alt="#14281c",
        border="#1f3a28", text="#edf7ee", muted="#8fb39b",
        accent="#fbbf24", accent_hover="#fcd34d", accent_text="#0f1305",
        success="#4ade80", warning="#fbbf24", danger="#fb7185",
        sidebar_text="#8aae96",
    ),
}

# Grouped, not shuffled: every light palette first, every dark one after, so
# the gallery reads as two shelves instead of a mixed pile.
THEME_ORDER = [
    # ── light
    "sky", "damavand", "khezr", "neyshabur", "mint", "jade", "nowruz",
    "pistachio", "alborz", "orchid", "arghavan", "rose", "chai", "kashan",
    # ── dark
    "mocha", "crimson", "anaar", "shiraz", "lotus", "hormoz", "yalda",
    "siavash", "gold", "saffron", "copper", "ember", "liberty", "gonbad",
    "gulf", "obsidian", "ouraman", "choopan", "zagh", "moonlight", "sistan",
    "sapphire", "herat", "tavous", "kavir", "amoled",
]

# Fonts offered in Settings. First entry is the shipped default: a normal
# desktop UI face, not a monospace one. Code-ish faces stay available.
FONTS = [
    "Segoe UI", "Segoe UI Variable Text", "Inter", "Noto Sans", "Tahoma",
    "Cascadia Code", "JetBrains Mono", "Fira Code", "Consolas",
    "Vazirmatn", "Vazir", "Sahel", "Estedad", "Noto Naskh Arabic",
]
DEFAULT_FONT = "Segoe UI"

# Families tried after the chosen one, so CJK and Persian glyphs still resolve.
FONT_FALLBACK = ["Vazirmatn", "Segoe UI", "Tahoma", "Noto Sans", "Inter"]


def font_stack(family: str = "") -> str:
    chosen = (family or DEFAULT_FONT).strip() or DEFAULT_FONT
    ordered = [chosen] + [f for f in FONT_FALLBACK if f.lower() != chosen.lower()]
    return ", ".join(f'"{name}"' for name in ordered) + ", sans-serif"


def get_theme(key: str) -> Theme:
    return THEMES.get(key) or THEMES["mocha"]


def build_qss(t: Theme, font_family: str = "") -> str:
    soft_accent = QColor(t.accent)
    soft_accent.setAlpha(46)
    softer_accent = QColor(t.accent)
    softer_accent.setAlpha(22)
    track = QColor(t.text)
    track.setAlpha(18)
    return f"""
* {{
    font-family: {font_stack(font_family)};
    outline: none;
}}
QWidget {{
    color: {t.text};
    background: transparent;
}}
QMainWindow, QWidget#Root {{
    background: {t.bg};
}}
QDialog, QMessageBox, QFileDialog, QInputDialog {{
    background: {t.bg};
    color: {t.text};
}}
QDialog QWidget {{
    background: transparent;
}}
QWidget#Sidebar {{
    background: {t.sidebar};
    border-right: 1px solid {t.border};
}}
QLabel {{
    background: transparent;
}}
QLabel[role="h1"] {{ font-size: 26px; font-weight: 780; letter-spacing: -0.4px; }}
QLabel[role="h2"] {{ font-size: 17px; font-weight: 650; }}
QLabel[role="card-title"] {{ font-size: 15px; font-weight: 640; }}
QLabel[role="muted"] {{ color: {t.muted}; font-size: 12px; }}
QLabel[role="small"] {{ color: {t.muted}; font-size: 11px; }}
QLabel[role="brand"] {{ font-size: 19px; font-weight: 760; letter-spacing: -0.3px; }}
QLabel[role="stat"] {{ font-size: 22px; font-weight: 720; }}
QLabel[role="chip"] {{
    background: {softer_accent.name(QColor.HexArgb)};
    color: {t.accent};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel[role="error"] {{ color: {t.danger}; font-size: 11px; }}
QLabel[role="success"] {{ color: {t.success}; font-size: 11px; }}

QFrame#Card, QWidget#Card {{
    background: {t.surface};
    border: 1px solid {t.border};
    border-radius: 16px;
}}
QFrame#Card:hover {{ border: 1px solid {QColor(t.accent).name()}; }}
QFrame#CardFlat {{
    background: {t.surface};
    border: 1px solid {t.border};
    border-radius: 14px;
}}
QFrame#Divider {{ background: {t.border}; max-height: 1px; border: none; }}
QFrame#SidebarSep {{ background: {t.border}; max-height: 1px; border: none; }}

QPushButton {{
    background: {t.surface_alt};
    color: {t.text};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {t.accent}; color: {t.text}; }}
QPushButton:pressed {{ background: {softer_accent.name(QColor.HexArgb)}; }}
QPushButton:disabled {{ color: {t.muted}; border-color: {t.border}; background: transparent; }}
QPushButton[variant="accent"] {{
    background: {t.accent};
    color: {t.accent_text};
    border: none;
    padding: 9px 18px;
}}
QPushButton[variant="accent"]:hover {{ background: {t.accent_hover}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {t.muted}; }}
QPushButton[variant="ghost"]:hover {{ background: {t.surface_alt}; color: {t.text}; border-color: {t.border}; }}
QPushButton[variant="danger"] {{ background: transparent; color: {t.danger}; border: 1px solid {t.border}; }}
QPushButton[variant="danger"]:hover {{ border-color: {t.danger}; background: {QColor(t.danger).name()}22; }}
QPushButton[variant="chip"] {{
    background: {t.surface_alt}; border: 1px solid {t.border};
    border-radius: 9px; padding: 5px 10px; font-size: 11px;
}}
QPushButton[variant="chip"]:checked {{
    background: {t.accent}; color: {t.accent_text}; border-color: {t.accent};
}}

QPushButton#NavButton {{
    text-align: left;
    padding: 11px 14px;
    border-radius: 11px;
    border: 1px solid transparent;
    background: transparent;
    color: {t.muted_sidebar};
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#NavButton:hover {{ background: {t.surface_alt}; color: {t.text}; }}
QPushButton#NavButton:checked {{
    background: {soft_accent.name(QColor.HexArgb)};
    color: {t.accent};
    border: 1px solid {soft_accent.name(QColor.HexArgb)};
}}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateTimeEdit {{
    background: {t.bg if t.light else t.surface_alt};
    color: {t.text};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 9px 12px;
    selection-background-color: {t.accent};
    selection-color: {t.accent_text};
    font-size: 13px;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QDateTimeEdit:focus {{
    border: 1px solid {t.accent};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {t.muted}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{
    background: {t.surface};
    color: {t.text};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 6px;
    selection-background-color: {soft_accent.name(QColor.HexArgb)};
    selection-color: {t.text};
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{
    width: 16px; border: none; background: transparent;
}}

QCheckBox, QRadioButton {{ spacing: 9px; color: {t.text}; font-size: 13px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 18px; height: 18px; border-radius: 6px;
    border: 1px solid {t.muted}; background: transparent;
}}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:checked {{
    background: {t.accent}; border-color: {t.accent};
    image: none;
}}
QCheckBox::indicator:hover {{ border-color: {t.accent}; }}

QProgressBar {{
    background: {track.name(QColor.HexArgb)};
    border: none;
    border-radius: 5px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 5px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 {t.accent}, stop:1 {t.accent_hover});
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t.border}; border-radius: 5px; min-width: 30px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {t.muted};
    padding: 8px 14px; border-radius: 9px; margin-right: 4px;
    font-size: 12px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {t.surface_alt}; color: {t.text}; }}

QToolTip {{
    background: {t.surface}; color: {t.text};
    border: 1px solid {t.border}; border-radius: 8px; padding: 6px 9px;
}}

QMenu {{
    background: {t.surface}; border: 1px solid {t.border};
    border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 7px; font-size: 12px; }}
QMenu::item:selected {{ background: {soft_accent.name(QColor.HexArgb)}; color: {t.accent}; }}

QTableWidget, QTableView {{
    background: transparent; border: none; gridline-color: {t.border};
    selection-background-color: {soft_accent.name(QColor.HexArgb)};
    selection-color: {t.text};
}}
QHeaderView::section {{
    background: transparent; color: {t.muted}; border: none;
    border-bottom: 1px solid {t.border}; padding: 8px; font-size: 11px;
    font-weight: 700;
}}

QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ border-radius: 9px; padding: 6px; }}
QListWidget::item:selected {{ background: {soft_accent.name(QColor.HexArgb)}; color: {t.text}; }}

QSplitter::handle {{ background: {t.border}; }}

QWidget#Toast {{
    background: {t.surface};
    border: 1px solid {t.accent};
    border-radius: 12px;
}}
QWidget#EmptyIcon {{
    background: {softer_accent.name(QColor.HexArgb)};
    border-radius: 34px;
}}
QFrame#StatCard {{
    background: {t.surface};
    border: 1px solid {t.border};
    border-radius: 14px;
}}
QFrame#QueueBadge {{
    background: {softer_accent.name(QColor.HexArgb)};
    border-radius: 8px;
}}
"""


def apply_theme(app: QApplication, key: str, font_family: str = "") -> Theme:
    theme = get_theme(key)
    app.setStyleSheet(build_qss(theme, font_family))
    if font_family:
        base = app.font()
        base.setFamily(font_family)
        app.setFont(base)
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(theme.bg))
    palette.setColor(QPalette.WindowText, QColor(theme.text))
    palette.setColor(QPalette.Base, QColor(theme.surface))
    palette.setColor(QPalette.AlternateBase, QColor(theme.surface_alt))
    palette.setColor(QPalette.Text, QColor(theme.text))
    palette.setColor(QPalette.Button, QColor(theme.surface_alt))
    palette.setColor(QPalette.ButtonText, QColor(theme.text))
    palette.setColor(QPalette.Highlight, QColor(theme.accent))
    palette.setColor(QPalette.HighlightedText, QColor(theme.accent_text))
    palette.setColor(QPalette.ToolTipBase, QColor(theme.surface))
    palette.setColor(QPalette.ToolTipText, QColor(theme.text))
    palette.setColor(QPalette.PlaceholderText, QColor(theme.muted))
    app.setPalette(palette)
    app.setProperty("theme_key", key)
    return theme
