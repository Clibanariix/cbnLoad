"""Completion chime.

Uses the bundled ``complete.wav`` through winsound on Windows (asynchronous,
so a click never blocks), and falls back to the platform beep elsewhere.
"""
from __future__ import annotations

import os
import threading

from .logger import log
from .paths import asset


def _play(path: str) -> None:
    try:
        if os.name == "nt":
            import winsound
            if path and os.path.isfile(path):
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return
    except Exception as exc:  # noqa: BLE001 - a chime must never break a download
        log.debug("winsound unavailable: %s", exc)
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.beep()
    except Exception:
        pass


def play_completion(enabled: bool = True, custom: str = "") -> None:
    """Fire the chime off the caller's thread."""
    if not enabled:
        return
    path = custom or asset("complete.wav")
    threading.Thread(target=_play, args=(path,), daemon=True, name="chime").start()


def play_all_done(enabled: bool = True) -> None:
    """A longer, different chime for “nothing is left in the queue”."""
    if not enabled:
        return
    path = asset("all_done.wav")
    threading.Thread(target=_play, args=(path,), daemon=True, name="chime-all").start()
