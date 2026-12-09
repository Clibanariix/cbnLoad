"""Render the setup pages offscreen for a visual check.

    python tools/render_installer.py      # build/preview/setup-*.png
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtWidgets import QApplication  # noqa: E402

from installer import theme  # noqa: E402
from installer.app import InstallerWindow  # noqa: E402
from installer.widgets import font  # noqa: E402


def main() -> int:
    out = ROOT / "build" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle("Fusion")
    app.setFont(font(13))
    app.setLayoutDirection(app.layoutDirection())
    from PySide6.QtCore import Qt
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(theme.stylesheet())

    window = InstallerWindow()
    window.setWindowOpacity(1.0)
    window.show()
    app.processEvents()

    for name, page in (("welcome", 0), ("license", 1), ("location", 2),
                       ("options", 3), ("progress", 4), ("finish", 5)):
        window._goto(page, animate=False)
        if page == 4:
            window.progress.set_step(1)
            window.progress.set_progress(0.62, "cbnload/ui/widgets.py")
        if page == 5:
            window.finish.set_target(pathlib.Path("C:/Users/kia/AppData/Local/Programs/cbnLoad"))
        for _ in range(10):
            app.processEvents()
            time.sleep(0.03)
        path = out / f"setup-{name}.png"
        window.grab().save(str(path), "PNG")
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
