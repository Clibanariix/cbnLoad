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
from .ui.logo import badge_icon, logo_icon, state_icon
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
    # Before anything opens a socket: a censoring DNS otherwise reports a
    # blackhole address for YouTube and the app looks broken on a healthy link.
    from .dnsfix import install as install_dns_guard
    install_dns_guard()

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName(ORG)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    settings_store = SettingsStore()
    # Apply the saved language *before* any widget exists; i18n.set_language
    # also sets the application layout direction, so an English profile never
    # starts up mirrored like a Persian one.
    from .i18n import is_persian, set_language
    set_language(settings_store.settings.language or "fa")
    app.setLayoutDirection(Qt.RightToLeft if is_persian() else Qt.LeftToRight)
    theme = apply_theme(app, settings_store.settings.theme,
                        settings_store.settings.font_family or "")

    # Taskbar artwork: the purple tile while idle, the blue one while a
    # download is running (the window swaps it live — see MainWindow).
    app.setWindowIcon(state_icon(theme))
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
