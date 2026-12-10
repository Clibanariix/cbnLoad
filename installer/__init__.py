"""cbnLoad installer: the animated Windows setup and its uninstaller."""

import os
import sys

SETUP_VERSION = "4.2.1"
__version__ = SETUP_VERSION


def base_dir() -> str:
    """Folder holding bundled data at runtime (PyInstaller temp dir when frozen)."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
