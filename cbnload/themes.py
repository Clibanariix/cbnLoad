"""Theme manager: ten curated palettes compiled into one stylesheet.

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
}

THEME_ORDER = ["mocha", "sky", "crimson", "amoled", "liberty",
               "gold", "lotus", "moonlight", "saffron", "gulf"]


def get_theme(key: str) -> Theme:
    return THEMES.get(key) or THEMES["mocha"]


def build_qss(t: Theme) -> str:
    soft_accent = QColor(t.accent)
    soft_accent.setAlpha(46)
    softer_accent = QColor(t.accent)
    softer_accent.setAlpha(22)
    track = QColor(t.text)
    track.setAlpha(18)
    return f"""
* {{
    font-family: "Vazirmatn", "Segoe UI Variable Text", "Segoe UI", "Tahoma", "Inter", sans-serif;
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


def apply_theme(app: QApplication, key: str) -> Theme:
    theme = get_theme(key)
    app.setStyleSheet(build_qss(theme))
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
