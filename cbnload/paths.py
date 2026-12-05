"""Filesystem locations used by the application.

Everything mutable lives in %APPDATA%/cbnLoad (or ~/.config/cbnLoad on
non-Windows hosts) so an installed build never writes next to its code.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_NAME


def _roaming_dir() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


DATA_DIR = Path(os.environ.get("CBNLOAD_DATA_DIR") or _roaming_dir())
LOG_DIR = DATA_DIR / "logs"
CACHE_DIR = DATA_DIR / "cache"
STATE_FILE = DATA_DIR / "state.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

PACKAGE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PACKAGE_DIR / "assets"


def ensure_dirs() -> None:
    # Assets ship with the app; never create the folder (a single-file build
    # has no assets directory and should not litter one next to the script).
    for path in (DATA_DIR, LOG_DIR, CACHE_DIR):
        path.mkdir(parents=True, exist_ok=True)


def default_download_dir() -> Path:
    target = Path.home() / "Downloads" / APP_NAME
    return target


def asset(name: str) -> str:
    """Absolute path of a bundled asset, or '' when it is missing."""
    path = ASSETS_DIR / name
    return str(path) if path.exists() else ""


ensure_dirs()
