"""Application bootstrap."""
from __future__ import annotations

import ctypes
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import APP_ID, APP_NAME, ORG, VERSION
from .logger import log
from .paths import ASSETS_DIR
from .settings import SettingsStore
from .store import StateStore
from .themes import apply_theme
from .ui.logo import badge_icon, logo_icon
from .ui.main_window import MainWindow

_WINDOW: MainWindow | None = None


def _set_windows_app_id() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # type: ignore[attr-defined]
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    _set_windows_app_id()

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName(ORG)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    settings_store = SettingsStore()
    from .i18n import is_persian
    app.setLayoutDirection(Qt.RightToLeft if is_persian() else Qt.LeftToRight)
    theme = apply_theme(app, settings_store.settings.theme,
                        settings_store.settings.font_family or "")

    # The taskbar icon gets a filled plate: a transparent white mark vanishes
    # against a light taskbar, while the sidebar keeps the bare logo.
    app.setWindowIcon(badge_icon(theme))
    icon_file = ASSETS_DIR / "logo.ico"
    if icon_file.exists():
        app.setProperty("brand_icon", str(icon_file))

    store = StateStore()
    log.info("%s %s starting · %d queues · %d tasks",
             APP_NAME, VERSION, len(store.queues), len(store.tasks))

    window = MainWindow(store, settings_store)
    global _WINDOW
    _WINDOW = window          # keep the window alive for the whole session
    app.aboutToQuit.connect(window._shutdown)

    if settings_store.settings.start_minimized:
        window.hide()
        if settings_store.settings.notifications:
            window.tray.showMessage(
                APP_NAME, "Running minimised. Open it from the tray.",
            )
    else:
        window.show()

    return app.exec()
