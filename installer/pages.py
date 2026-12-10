"""The five setup pages. Layout only — the window owns motion and buttons."""
from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
    QTextBrowser, QVBoxLayout, QWidget,
)

from . import theme
from .ffmpeg_step import find_ffmpeg
from .widgets import OptionRow, StepRing, StepRow, font


def _label(text: str, name: str, wrap: bool = True) -> QLabel:
    """Persian copy needs leading, and QSS cannot set it — rich text can."""
    label = QLabel(f'<div dir="rtl" style="line-height:175%;">{escape(text)}</div>'
                   if text else "")
    label.setTextFormat(Qt.RichText)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    label.setAlignment(Qt.AlignRight | Qt.AlignTop)
    return label


class Page(QWidget):
    """Base page: a vertical body plus the two strings the window shows above it."""

    title = ""
    subtitle = ""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(18)

    def enter(self) -> None:
        """Called every time the page becomes visible."""

    def can_advance(self) -> tuple[bool, str]:
        return True, ""


class Bullet(QWidget):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self.setFixedHeight(30)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        y = self.height() / 2
        x = self.width() - 8
        painter.setPen(QPen(QColor(theme.CYAN), 1.9, Qt.SolidLine, Qt.RoundCap,
                            Qt.RoundJoin))
        painter.drawLine(int(x - 5), int(y), int(x - 1), int(y + 4))
        painter.drawLine(int(x - 1), int(y + 4), int(x + 6), int(y - 4))
        painter.setPen(QColor(theme.TEXT))
        painter.setFont(font(13))  # one size only: mixing sizes crowded the list
        painter.drawText(0, 0, self.width() - 22, self.height(),
                         int(Qt.AlignRight | Qt.AlignVCenter), self._text)


class WelcomePage(Page):
    title = theme.STRINGS["welcome_title"]
    subtitle = theme.STRINGS["welcome_sub"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body.addSpacing(2)
        self.body.addWidget(_label(theme.STRINGS["welcome_body"], "body"))
        self.body.addSpacing(14)
        for key in ("bullet_1", "bullet_2", "bullet_3"):
            self.body.addWidget(Bullet(theme.STRINGS[key]))
        self.body.addStretch(1)
        self.body.addSpacing(4)
        note = _label("نسخه‌ی ۴ · ویندوز ۱۰ و بالاتر · حدود ۱۱۰ مگابایت فضا", "small",
                      wrap=False)
        self.body.addWidget(note)


EULA = """
<div dir="rtl" style="line-height:185%">
<b>cbnLoad — شرایط استفاده</b><br><br>
این برنامه برای دانلود محتوایی است که اجازه‌ی دانلودش را داری. مسئولیت رعایت
قوانین و شرایط هر سایت با خودت است. برنامه هیچ محافظت دیجیتالی (DRM) را دور
نمی‌زند و هیچ داده‌ای از تو جمع‌آوری یا ارسال نمی‌کند — همه‌چیز روی همین
کامپیوتر می‌ماند.<br><br>
cbnLoad از yt-dlp و FFmpeg استفاده می‌کند؛ هر دو نرم‌افزار آزاد هستند و مجوز
خودشان را دارند. متن کامل مجوزها همراه برنامه نصب می‌شود.<br><br>
این نرم‌افزار «همان‌طور که هست» ارائه می‌شود، بدون هیچ ضمانتی. اگر با آن
مشکلی پیش آمد، از طریق صفحه‌ی پروژه اطلاع بده تا درستش کنیم.<br><br>
با زدن «ادامه» این شرایط را می‌پذیری.
</div>
"""


class LicensePage(Page):
    title = theme.STRINGS["license_title"]
    subtitle = "خلاصه‌ی کوتاه، بدون بندهای پیچیده."

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setHtml(EULA)
        view.setMinimumHeight(230)
        self.body.addWidget(view, 1)


class LocationPage(Page):
    title = theme.STRINGS["location_title"]
    subtitle = theme.STRINGS["location_sub"]

    def __init__(self, default_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body.addSpacing(4)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.field = QLineEdit(str(default_path))
        self.field.setMinimumHeight(46)
        self.field.setLayoutDirection(Qt.LeftToRight)
        row.addWidget(self.field, 1)

        browse = QPushButton(theme.STRINGS["browse"])
        browse.setObjectName("ghost")
        browse.setCursor(Qt.PointingHandCursor)
        browse.setMinimumHeight(46)
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        self.body.addLayout(row)

        self.hint = _label("", "small")
        self.hint.setMinimumHeight(38)
        self.body.addWidget(self.hint)

        # A quiet card so the free-space line does not float in the void.
        card = QFrame()
        card.setObjectName("card")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        self.space = _label("", "small", wrap=False)
        self.space.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        card_layout.addWidget(self.space)
        self.body.addWidget(card)
        self.body.addStretch(1)

        self.field.textChanged.connect(self._refresh_space)
        self._refresh_space()

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, theme.STRINGS["location_title"], self.path_text())
        if chosen:
            self.field.setText(str(Path(chosen) / "cbnLoad"))

    def path_text(self) -> str:
        return self.field.text().strip().strip('"')

    def target(self) -> Path:
        return Path(self.path_text())

    def _refresh_space(self) -> None:
        path = self.path_text()
        drive = Path(path).anchor or "C:\\"
        try:
            import shutil
            usage = shutil.disk_usage(drive)
            free = usage.free / (1024 ** 3)
            total = usage.total / (1024 ** 3)
            self.space.setText(
                f"فضای آزاد در {drive} — {free:.1f} گیگابایت از {total:.1f} گیگابایت")
        except Exception:
            self.space.setText("")
        if path and (Path(path) / "cbnLoad.exe").exists():
            self.hint.setText(theme.STRINGS["already"])
            self.hint.setStyleSheet(f"color: {theme.CYAN}; font-size: 11px;")
        else:
            self.hint.setText("")

    def can_advance(self) -> tuple[bool, str]:
        path = self.path_text()
        if not path:
            return False, theme.STRINGS["bad_path"]
        try:
            target = Path(path)
            probe = target
            while not probe.exists() and probe.parent != probe:
                probe = probe.parent
            if not probe.exists():
                return False, theme.STRINGS["bad_path"]
            test = probe if probe.is_dir() else probe.parent
            import os
            if not os.access(test, os.W_OK):
                return False, theme.STRINGS["bad_path"]
        except Exception:
            return False, theme.STRINGS["bad_path"]
        if (Path(path) / "cbnLoad.exe").exists():
            from .install_logic import app_running
            if app_running(Path(path)):
                return False, theme.STRINGS["running"]
        return True, ""


class OptionsPage(Page):
    title = theme.STRINGS["options_title"]
    subtitle = theme.STRINGS["options_sub"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body.addSpacing(4)
        self.desktop = OptionRow(theme.STRINGS["opt_desktop"],
                                theme.STRINGS["opt_desktop_sub"], True)
        self.start_menu = OptionRow(theme.STRINGS["opt_start"],
                                   "در پوشه‌ی cbnLoad داخل منوی استارت", True)
        self.launch = OptionRow(theme.STRINGS["opt_launch"],
                                "بعد از پایان نصب باز شود", True)
        for row in (self.desktop, self.start_menu, self.launch):
            frame = QFrame()
            frame.setObjectName("card")
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(row)
            self.body.addWidget(frame)
        self.body.addStretch(1)


class ProgressPage(Page):
    title = theme.STRINGS["installing_title"]
    subtitle = theme.STRINGS["installing_sub"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body.addStretch(1)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 10, 0)
        top.setSpacing(26)
        self.ring = StepRing()
        top.addWidget(self.ring, 0, Qt.AlignTop)

        right = QVBoxLayout()
        right.setSpacing(9)
        self.steps = [
            StepRow(theme.STRINGS["step_prepare"]),
            StepRow(theme.STRINGS["step_files"]),
            StepRow(theme.STRINGS["step_shortcuts"]),
            StepRow(theme.STRINGS["step_register"]),
        ]
        for row in self.steps:
            right.addWidget(row)
        right.addStretch(1)
        top.addLayout(right, 1)
        self.body.addLayout(top)

        self.detail = _label("", "small", wrap=False)
        self.detail.setAlignment(Qt.AlignLeft)
        self.body.addSpacing(6)
        self.body.addWidget(self.detail)
        self.body.addStretch(1)
        self.done = False

    def enter(self) -> None:
        for index, row in enumerate(self.steps):
            row.set_state(StepRow.ACTIVE if index == 0 else StepRow.IDLE)
        self.ring.set_progress(0.0)
        self.ring.set_done(False)
        self.detail.setText("")
        self.done = False

    def set_step(self, index: int) -> None:
        for i, row in enumerate(self.steps):
            if i < index:
                row.set_state(StepRow.DONE)
            elif i == index:
                row.set_state(StepRow.ACTIVE)
            else:
                row.set_state(StepRow.IDLE)

    def set_progress(self, fraction: float, detail: str = "") -> None:
        self.ring.set_progress(fraction)
        if detail and detail != "done":
            self.detail.setText(detail.rsplit("/", 1)[-1][:64])

    def finish(self, error: str = "") -> None:
        self.done = True
        if error:
            self.ring.set_progress(1.0)
            self.ring.set_done(False)
            self.detail.setText(error)
            for row in self.steps:
                if row.state() != StepRow.DONE:
                    row.set_state(StepRow.IDLE)
        else:
            for row in self.steps:
                row.set_state(StepRow.DONE)
            self.ring.set_progress(1.0)
            self.ring.set_done(True)
            self.detail.setText("")


class FinishPage(Page):
    title = theme.STRINGS["finish_title"]
    subtitle = theme.STRINGS["finish_sub"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body.addSpacing(6)
        self.path_label = _label("", "body")
        self.body.addWidget(self.path_label)
        self.body.addSpacing(4)
        self.tips = QVBoxLayout()
        self.tips.setSpacing(2)
        for text in ("از دکمه‌ی «دانلود جدید» لینک را بچسبان.",
                     "کیفیت دلخواه را انتخاب کن؛ پارت‌ها پوشه‌ات را کثیف نمی‌کنند.",
                     "برای یوتیوب، کوکی مرورگر را در تنظیمات روشن کن."):
            self.tips.addWidget(Bullet(text))
        self.body.addLayout(self.tips)
        self.body.addStretch(1)

        # FFmpeg is a separate program. Ask here, once, and never install it
        # without the tick. The card stays hidden when the computer has it.
        self.ffmpeg_card = QFrame()
        self.ffmpeg_card.setObjectName("card")
        card = QVBoxLayout(self.ffmpeg_card)
        card.setContentsMargins(0, 0, 0, 0)
        card.setSpacing(0)
        self.ffmpeg_row = OptionRow(theme.STRINGS["opt_ffmpeg"],
                                    theme.STRINGS["opt_ffmpeg_sub"], True)
        card.addWidget(self.ffmpeg_row)
        self.ffmpeg_status = _label("", "small")
        self.ffmpeg_status.setContentsMargins(20, 0, 20, 12)
        card.addWidget(self.ffmpeg_status)
        self.ffmpeg_card.setVisible(False)
        self.body.addWidget(self.ffmpeg_card)
        self._ffmpeg_offered = False

    def set_target(self, path: Path) -> None:
        self.path_label.setText(f"مسیر نصب: {path}")
        self._refresh_ffmpeg(path)

    def _refresh_ffmpeg(self, path: Path) -> None:
        self._ffmpeg_offered = find_ffmpeg(path) is None
        self.ffmpeg_row.switch.setChecked(True)
        self.ffmpeg_card.setVisible(self._ffmpeg_offered)
        self.set_ffmpeg_status(theme.STRINGS["ffmpeg_skip"] if self._ffmpeg_offered else "",
                               "")

    def wants_ffmpeg(self) -> bool:
        return self._ffmpeg_offered and self.ffmpeg_row.isChecked()

    def set_ffmpeg_status(self, text: str, kind: str = "") -> None:
        self.ffmpeg_status.setText(
            f'<div dir="rtl" style="line-height:160%">{escape(text)}</div>' if text else "")
        colour = theme.PINK if kind == "error" else theme.CYAN if kind == "ok" else theme.DIM
        self.ffmpeg_status.setStyleSheet(f"color: {colour}; font-size: 11px;")

    def set_ffmpeg_busy(self, busy: bool) -> None:
        self.ffmpeg_row.setEnabled(not busy)
        self.ffmpeg_row.switch.setEnabled(not busy)
