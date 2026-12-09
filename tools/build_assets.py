"""Render the cbnLoad mark into assets/logo.png and assets/logo.ico.

Run with:  python tools/build_assets.py

The geometry lives in ``tools/make_logo.py``; this wrapper also drops a
matching ``logo.svg`` next to the bitmaps for anything that wants vector.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ASSETS = ROOT / "cbnload" / "assets"

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1a1e42"/>
      <stop offset="1" stop-color="#562c9e"/>
    </linearGradient>
    <linearGradient id="ink" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#f7f8ff"/>
      <stop offset="1" stop-color="#d6d4ff"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="120" fill="url(#tile)"/>
  <g fill="url(#ink)">
    <rect x="229.4" y="121.9" width="53.2" height="144.3" rx="26.6"/>
    <path d="M158.7 240.6h194.6L256 323.6z"/>
    <rect x="135.7" y="344.1" width="240.6" height="45" rx="22.5"/>
  </g>
</svg>
"""


def main() -> int:
    import make_logo

    if make_logo.main() != 0:
        return 1
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "logo.svg").write_text(SVG, encoding="utf-8")
    print("wrote", ASSETS / "logo.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
