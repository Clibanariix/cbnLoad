"""Render the cbnLoad mark into assets/logo.png and assets/logo.ico.

Run with:  python tools/build_assets.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from cbnload.paths import ASSETS_DIR  # noqa: E402
from cbnload.themes import get_theme  # noqa: E402
from cbnload.ui.logo import write_brand_files  # noqa: E402


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    png = str(ASSETS_DIR / "logo.png")
    ico = str(ASSETS_DIR / "logo.ico")
    write_brand_files(get_theme("mocha"), png, ico)
    print("wrote", png)
    print("wrote", ico, os.path.getsize(ico), "bytes")
    svg = ASSETS_DIR / "logo.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#cba6f7"/><stop offset="1" stop-color="#b4befe"/>'
        '</linearGradient></defs>'
        '<rect width="512" height="512" rx="143" fill="url(#g)"/>'
        '<path d="M256 123v180" stroke="#1e1e2e" stroke-width="44" stroke-linecap="round"/>'
        '<path d="M174 230l82 82 82-82" fill="none" stroke="#1e1e2e" stroke-width="44" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M150 404h212" stroke="#1e1e2e" stroke-width="38" stroke-linecap="round"/>'
        '</svg>',
        encoding="utf-8",
    )
    print("wrote", svg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
