"""The setup window: frameless, animated, and the whole install flow.

    python -m installer.app              # normal wizard
    python -m installer.app --silent --dir "D:\\Apps\\cbnLoad"
"""
from __future__ import annotations

import os
import sys
import threading

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPropertyAnimation, QThread, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from installer import SETUP_VERSION, base_dir, theme
from installer.ffmpeg_step import install_ffmpeg
from installer.install_logic import (
    APP_NAME, InstallError, Plan, default_dir, install, launch,
)
from installer.pages import (
    FinishPage, LicensePage, LocationPage, OptionsPage, ProgressPage, WelcomePage,
)
from installer.widgets import (
    Aurora, GhostButton, LogoBadge, PrimaryButton, WindowButton, font,
)

WELCOME, LICENSE, LOCATION, OPTIONS, PROGRESS, FINISH = range(6)


class InstallWorker(QThread):
    progressed = Signal(float, str)
    stepped = Signal(int)
    finished_ok = Signal(bool, str)

    def __init__(self, plan: Plan) -> None:
        super().__init__()
        self._plan = plan

    def run(self) -> None:  # noqa: D401 (Qt entry point)
        try:
            install(self._plan,
                    progress=lambda value, name: self.progressed.emit(value, name),
                    step=lambda index: self.stepped.emit(index))
        except InstallError as exc:
            self.finished_ok.emit(False, str(exc))
        except Exception as exc:  # a locked file, a permission wall, a full disk
            self.finished_ok.emit(False, f"{exc.__class__.__name__}: {exc}")
        else:
            self.finished_ok.emit(True, "")


class FfmpegWorker(QThread):
    """Runs only when the user ticked the box on the finish page."""

    progressed = Signal(float, str)
    finished_ok = Signal(bool, str)

    def __init__(self, target) -> None:
        super().__init__()
        self._target = target

    def run(self) -> None:  # noqa: D401 (Qt entry point)
        try:
            ok, reason = install_ffmpeg(
                self._target,
                progress=lambda value, text: self.progressed.emit(value, text))
        except Exception:  # a blocked download must not kill the window
            self.finished_ok.emit(False, "download")
        else:
            self.finished_ok.emit(ok, reason)


class TitleBar(QWidget):
    """Drag strip with the brand line and the window buttons."""

    def __init__(self, window: "InstallerWindow") -> None:
        super().__init__()
        self._window = window
        self._drag: QPoint | None = None
        self.setFixedHeight(38)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 0)
        row.setSpacing(8)

        mark = QLabel(APP_NAME)
        mark.setObjectName("brand")
        tag = QLabel(f"v{SETUP_VERSION} · setup")
        tag.setObjectName("tag")
        tag.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        row.addWidget(mark)
        row.addWidget(tag)
        row.addStretch(1)

        self.minimise = WindowButton("\u2013")
        self.minimise.setToolTip(theme.STRINGS["minimise"])
        self.close = WindowButton("\u00d7", close=True)
        self.close.setToolTip(theme.STRINGS["close"])
        self.minimise.clicked.connect(window.showMinimized)
        self.close.clicked.connect(window.close)
        row.addWidget(self.minimise)
        row.addWidget(self.close)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag = None


class InstallerWindow(QWidget):
    def __init__(self, start_dir: str = "", shortcuts: bool = True,
                 launch_after: bool = True) -> None:
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle(theme.STRINGS["setup_title"])
        icon_path = os.path.join(base_dir(), "assets", "logo.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setFixedSize(900, 616)

        self._worker: InstallWorker | None = None
        self._ffmpeg_worker: FfmpegWorker | None = None
        self._ffmpeg_tried = False
        self._installed = False
        self._target = default_dir()
        self._install_after = launch_after

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        self.card = Aurora(radius=22)
        outer.addWidget(self.card)

        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(34, 12, 34, 24)
        inner.setSpacing(0)

        self.titlebar = TitleBar(self)
        inner.addWidget(self.titlebar)
        inner.addSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(16)
        self.logo = LogoBadge(70)
        head.addWidget(self.logo, 0, Qt.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        self.title = QLabel("")
        self.title.setObjectName("title")
        self.title.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("subtitle")
        self.subtitle.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle.setWordWrap(True)
        titles.addStretch(1)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        titles.addStretch(1)
        head.addLayout(titles, 1)
        inner.addLayout(head)
        inner.addSpacing(18)

        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        inner.addWidget(self.stack, 1)

        self.pages: list[QWidget] = []
        self.welcome = WelcomePage()
        self.license = LicensePage()
        self.location = LocationPage(default_dir())
        self.options = OptionsPage()
        self.options.desktop.switch.setChecked(shortcuts)
        self.options.start_menu.switch.setChecked(shortcuts)
        self.options.launch.switch.setChecked(launch_after)
        self.progress = ProgressPage()
        self.finish = FinishPage()
        for page in (self.welcome, self.license, self.location, self.options,
                     self.progress, self.finish):
            effect = QGraphicsOpacityEffect(page)
            effect.setOpacity(1.0)
            page.setGraphicsEffect(effect)
            self.pages.append(page)
            self.stack.addWidget(page)

        if start_dir:
            self.location.field.setText(start_dir)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.setContentsMargins(0, 16, 0, 0)
        self.primary = PrimaryButton(theme.STRINGS["next"])
        self.back = GhostButton(theme.STRINGS["back"])
        self.primary.clicked.connect(self._forward)
        self.back.clicked.connect(self._back)
        footer.addWidget(self.primary)
        footer.addWidget(self.back)
        footer.addStretch(1)
        self.error = QLabel("")
        self.error.setObjectName("small")
        self.error.setStyleSheet(f"color: {theme.PINK}; font-size: 11px;")
        self.error.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        footer.addWidget(self.error, 1)
        inner.addLayout(footer)

        self._index = -1
        self._goto(WELCOME, animate=False)
        self._fade_in()

    # -- motion ---------------------------------------------------------
    def _fade_in(self) -> None:
        self.setWindowOpacity(0.0)
        self._opacity = QPropertyAnimation(self, b"windowOpacity", self)
        self._opacity.setDuration(320)
        self._opacity.setStartValue(0.0)
        self._opacity.setEndValue(1.0)
        self._opacity.setEasingCurve(QEasingCurve.OutCubic)
        self._opacity.start()

    def _animate_page(self, page: QWidget) -> None:
        effect = page.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            return
        effect.setOpacity(0.0)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(260)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start(QPropertyAnimation.DeleteWhenStopped)

    # -- navigation -----------------------------------------------------
    def _goto(self, index: int, animate: bool = True) -> None:
        page = self.pages[index]
        self.stack.setCurrentIndex(index)
        self._index = index
        self.error.setText("")
        title = getattr(page, "title", "")
        subtitle = getattr(page, "subtitle", "")
        self.title.setText(title)
        self.subtitle.setText(subtitle)

        if index in (WELCOME, LICENSE, LOCATION, OPTIONS):
            self.back.setVisible(index != WELCOME)
            self.primary.setVisible(True)
            self.primary.setEnabled(True)
            self.primary.setText(theme.STRINGS["install"] if index == OPTIONS
                                 else theme.STRINGS["next"])
        elif index == PROGRESS:
            self.back.setVisible(False)
            self.primary.setVisible(False)
        else:
            self.back.setVisible(False)
            self.primary.setVisible(True)
            self.primary.setText(theme.STRINGS["finish"])

        if hasattr(page, "enter"):
            page.enter()
        if animate:
            self._animate_page(page)

    def _back(self) -> None:
        if self._index > 0:
            self._goto(self._index - 1)

    def _forward(self) -> None:
        if self._index in (WELCOME, LICENSE, LOCATION, OPTIONS):
            ok, message = self.pages[self._index].can_advance()
            if not ok:
                self.error.setText(message)
                self._shake()
                return
            if self._index == OPTIONS:
                self._start_install()
            else:
                self._goto(self._index + 1)
        elif self._index == FINISH:
            self._finish_pressed()

    def _shake(self) -> None:
        origin = self.pos()
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(240)
        anim.setStartValue(origin)
        steps = [(8, 0), (-6, 0), (4, 0), (0, 0)]
        for i, (dx, dy) in enumerate(steps, start=1):
            anim.setKeyValueAt(i / len(steps), origin + QPoint(dx, dy))
        anim.setEasingCurve(QEasingCurve.OutQuad)
        anim.start(QPropertyAnimation.DeleteWhenStopped)

    # -- install --------------------------------------------------------
    def _start_install(self) -> None:
        page: LocationPage = self.location
        self._target = page.target()
        options: OptionsPage = self.options
        self._install_after = options.launch.isChecked()
        plan = Plan(
            target=self._target,
            version=SETUP_VERSION,
            desktop_shortcut=options.desktop.isChecked(),
            start_menu_shortcut=options.start_menu.isChecked(),
            launch_after=self._install_after,
        )
        self._goto(PROGRESS)
        self._worker = InstallWorker(plan)
        self._worker.progressed.connect(self.progress.set_progress)
        self._worker.stepped.connect(self.progress.set_step)
        self._worker.finished_ok.connect(self._install_done)
        self._worker.start()

    def _install_done(self, ok: bool, message: str) -> None:
        if ok:
            self._installed = True
            self.progress.finish()
            QTimer.singleShot(900, self._show_finish)
        else:
            self.progress.finish(message or theme.STRINGS["failed"])
            self.primary.setVisible(True)
            self.primary.setText(theme.STRINGS["back"])
            try:
                self.primary.clicked.disconnect()
            except RuntimeError:
                pass
            self.primary.clicked.connect(lambda: self._goto(OPTIONS))
            self.back.setVisible(False)

    def _show_finish(self) -> None:
        self.finish.set_target(self._target)
        self._goto(FINISH)
        self._chime()

    def _chime(self) -> None:
        path = os.path.join(base_dir(), "assets", "complete.wav")
        if not os.path.exists(path):
            return

        def play() -> None:
            try:
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            except Exception:
                pass

        threading.Thread(target=play, daemon=True).start()

    def _finish_pressed(self) -> None:
        """The button asks first, then closes — never installs without the tick."""
        if not self._installed or self._ffmpeg_tried or not self.finish.wants_ffmpeg():
            self._close_and_maybe_launch()
            return
        self._start_ffmpeg()

    def _start_ffmpeg(self) -> None:
        self._ffmpeg_tried = True
        self.finish.set_ffmpeg_busy(True)
        self.finish.set_ffmpeg_status(theme.STRINGS["ffmpeg_working"], "")
        self.primary.setEnabled(False)
        self.primary.setText(theme.STRINGS["ffmpeg_working"])
        self.back.setEnabled(False)
        self._ffmpeg_worker = FfmpegWorker(self._target)
        self._ffmpeg_worker.progressed.connect(self._ffmpeg_progress)
        self._ffmpeg_worker.finished_ok.connect(self._ffmpeg_done)
        self._ffmpeg_worker.start()

    def _ffmpeg_progress(self, fraction: float, text: str) -> None:
        percent = int(max(0.0, min(1.0, fraction)) * 100)
        self.finish.set_ffmpeg_status(f"{text} {percent}%".strip(), "")

    def _ffmpeg_done(self, ok: bool, reason: str) -> None:
        self.finish.set_ffmpeg_busy(False)
        self.primary.setEnabled(True)
        self.back.setEnabled(True)
        self.primary.setText(theme.STRINGS["finish"])
        if ok:
            self.finish.set_ffmpeg_status(theme.STRINGS["ffmpeg_done"], "ok")
            QTimer.singleShot(900, self._close_and_maybe_launch)
        else:
            self.finish.set_ffmpeg_status(theme.STRINGS["ffmpeg_failed"], "error")

    def _close_and_maybe_launch(self) -> None:
        if self._installed and self._install_after:
            launch(self._target)
        self.close()

    # -- window chrome ---------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape and self._index != PROGRESS:
            self.close()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.primary.isVisible():
            self.primary.click()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            event.ignore()
            return
        if self._ffmpeg_worker is not None and self._ffmpeg_worker.isRunning():
            event.ignore()
            return
        super().closeEvent(event)


def _arg(argv: list[str], name: str) -> str | None:
    for index, value in enumerate(argv):
        if value == name and index + 1 < len(argv):
            return argv[index + 1]
        if value.startswith(name + "="):
            return value.split("=", 1)[1]
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)

    from pathlib import Path

    if "--silent" in argv:
        target = Path(_arg(argv, "--dir") or default_dir())
        plan = Plan(
            target=target,
            version=SETUP_VERSION,
            desktop_shortcut="--no-shortcuts" not in argv,
            start_menu_shortcut="--no-shortcuts" not in argv,
            launch_after=False,
        )
        try:
            install(plan, progress=lambda v, n: None, step=lambda i: None)
        except Exception as exc:
            print(f"install failed: {exc}", file=sys.stderr)
            return 1
        print(f"installed to {target}")
        return 0

    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName(f"{APP_NAME} Setup")
    app.setApplicationVersion(SETUP_VERSION)
    app.setStyle("Fusion")
    app.setFont(font(13))
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(theme.stylesheet())

    window = InstallerWindow(
        start_dir=_arg(argv, "--dir") or "",
        shortcuts="--no-shortcuts" not in argv,
    )
    window.show()
    screen = app.primaryScreen()
    if screen is not None:
        geo = screen.availableGeometry()
        window.move(geo.center() - window.rect().center())
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
