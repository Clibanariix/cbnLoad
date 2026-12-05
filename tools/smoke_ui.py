"""Headless boot check: builds the full window offscreen and closes it.

Run:  python tools/smoke_ui.py
Exit code 0 means every page, theme and signal wired up without raising.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cbnload.settings import SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402
from cbnload.themes import THEME_ORDER, apply_theme  # noqa: E402
from cbnload.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication([])
    app.setStyle("Fusion")
    settings = SettingsStore()
    settings.settings.close_to_tray = False
    store = StateStore()
    window = MainWindow(store, settings)
    window.show()

    for key in THEME_ORDER:
        apply_theme(app, key)
        window.set_theme(key)
        app.processEvents()

    for index in range(window.stack.count()):
        window._navigate(index)
        app.processEvents()
        assert window.stack.currentWidget() is window.pages[index]

    window.settings_page._test_proxy()
    for _ in range(6):
        app.processEvents()
        QTimer.singleShot(50, lambda: None)
        app.thread().msleep(120)

    print("pages:", window.stack.count())
    print("themes:", ", ".join(THEME_ORDER))
    print("queues:", len(store.queues), "tasks:", len(store.tasks))
    window._quitting = True
    window._shutdown()
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
