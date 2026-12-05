"""Rotating file logger plus an in-memory buffer the UI can tail."""
from __future__ import annotations

import collections
import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Deque, List, Tuple

from .paths import LOG_DIR


class MemoryLogHandler(logging.Handler):
    """Keeps the last N formatted records for the activity panel."""

    def __init__(self, capacity: int = 500) -> None:
        super().__init__()
        self.records: Deque[Tuple[int, str]] = collections.deque(maxlen=capacity)
        self._lock = threading.RLock()
        self._seq = 0

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401
        try:
            message = self.format(record)
        except Exception:
            return
        with self._lock:
            self._seq += 1
            self.records.append((self._seq, message))

    def snapshot(self, after: int = 0) -> List[Tuple[int, str]]:
        with self._lock:
            return [(seq, msg) for seq, msg in self.records if seq > after]


memory_handler = MemoryLogHandler()
_configured = False


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    global _configured
    logger = logging.getLogger("cbnload")
    if _configured:
        return logger
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    try:
        file_handler = RotatingFileHandler(
            LOG_DIR / "cbnload.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        pass
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.setLevel(logging.WARNING)
    logger.addHandler(console)
    memory_handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
    logger.addHandler(memory_handler)
    logger.propagate = False
    _configured = True
    return logger


log = setup_logging()


def tail_memory(after: int = 0) -> List[Tuple[int, str]]:
    return memory_handler.snapshot(after)


def log_file_path() -> Path:
    return LOG_DIR / "cbnload.log"
