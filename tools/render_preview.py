"""Render the window offscreen to PNGs for a visual check.

Run: python tools/render_preview.py   (writes build/preview/*.png)
Uses a throwaway data directory so real settings are never touched.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["CBNLOAD_DATA_DIR"] = tempfile.mkdtemp(prefix="cbnload-preview-")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cbnload.models import Task  # noqa: E402
from cbnload.settings import SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402
from cbnload.themes import apply_theme  # noqa: E402
from cbnload.ui.main_window import MainWindow  # noqa: E402

SAMPLES = [
    dict(url="https://example.com/interstellar-trailer.mp4", title="Interstellar — Official Trailer 4K",
         kind="video", engine="media", status="Running", progress=64.0,
         downloaded=58 * 1024 * 1024, total=92 * 1024 * 1024, speed=6.4 * 1024 * 1024,
         eta=5, queue_id="default", folder="D:/Downloads/cbnLoad/Video"),
    dict(url="https://example.com/nasa-archive.zip", title="nasa-archive-2026.zip",
         kind="file", engine="direct", status="Done", progress=100.0,
         downloaded=412 * 1024 * 1024, total=412 * 1024 * 1024,
         queue_id="priority", folder="D:/Downloads/cbnLoad/Files",
         output="D:/Downloads/cbnLoad/Files/nasa-archive-2026.zip"),
    dict(url="https://example.com/ambient-mix", title="Late Night Ambient Mix — 2 hours",
         kind="audio", engine="media", status="Paused", progress=31.0,
         downloaded=12 * 1024 * 1024, total=38 * 1024 * 1024, queue_id="night",
         folder="D:/Downloads/cbnLoad/Audio"),
    dict(url="https://example.com/missing-clip", title="Documentary: Deep Sea (1080p)",
         kind="video", engine="media", status="Failed", progress=0.0,
         error="HTTP Error 403: Forbidden — the site refused this request.",
         queue_id="default", folder="D:/Downloads/cbnLoad/Video"),
]


def main() -> int:
    out = ROOT / "build" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyle("Fusion")

    settings = SettingsStore()
    settings.settings.close_to_tray = False
    settings.settings.download_dir = "D:/Downloads/cbnLoad"
    settings.save_now()

    store = StateStore()
    for index, sample in enumerate(SAMPLES):
        task = Task.from_dict(sample)
        task.created = time.time() - index * 60
        task.started = time.time() - 30
        store.tasks.append(task)
    store.save(force=True)

    apply_theme(app, "mocha")
    window = MainWindow(store, settings)
    window.resize(1240, 820)
    window.show()
    app.processEvents()

    shots = [("home-mocha", 0, "mocha"), ("settings-sky", 4, "sky"),
             ("home-liberty", 0, "liberty"), ("queues-crimson", 1, "crimson"),
             ("settings-amoled", 4, "amoled"), ("scheduler-mocha", 2, "mocha")]
    for name, page, theme in shots:
        window.set_theme(theme)
        window._navigate(page)
        for _ in range(6):
            app.processEvents()
            time.sleep(0.08)
        window.layout().activate()
        window.stack.currentWidget().layout().activate()
        app.processEvents()
        time.sleep(0.12)
        app.processEvents()
        path = out / f"{name}.png"
        window.grab().save(str(path), "PNG")
        print("wrote", path)
    window._quitting = True
    window._shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
