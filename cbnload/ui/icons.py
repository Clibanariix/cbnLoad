"""Crisp vector icons drawn from inline SVG paths.

Each icon is a 24x24 stroke glyph; callers pass the colour so icons always
match the active theme.
"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVG = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-6h5v6"/>',
    "download": '<path d="M12 3v11"/><path d="m7.5 10 4.5 4.5L16.5 10"/><path d="M4 17.5V20h16v-2.5"/>',
    "queue": '<path d="M4 6h10"/><path d="M4 12h7"/><path d="M4 18h5"/><circle cx="18" cy="16" r="4"/><path d="m16.4 16 1.3 1.3 2.4-2.6"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.5l3.5 2"/>',
    "history": '<path d="M4 12a8 8 0 1 0 2.6-5.9"/><path d="M4 4.5V9h4.5"/><path d="M12 8v4.5l3 1.8"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.2M12 18.3v2.2M4.7 4.7l1.6 1.6M17.7 17.7l1.6 1.6M3.5 12h2.2M18.3 12h2.2M4.7 19.3l1.6-1.6M17.7 6.3l1.6-1.6"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5"/><circle cx="12" cy="8" r=".9" fill="currentColor"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "play": '<path d="M7 4.8 19 12 7 19.2z"/>',
    "pause": '<path d="M8 5h3v14H8zM13 5h3v14h-3z"/>',
    "stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="2.5"/>',
    "trash": '<path d="M4.5 7h15"/><path d="M9.5 7V4.8h5V7"/><path d="M6.5 7l.9 12.2h9.2L17.5 7"/>',
    "folder": '<path d="M3.5 7.5A1.5 1.5 0 0 1 5 6h4l2 2.4h8A1.5 1.5 0 0 1 20.5 10v7.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/>',
    "link": '<path d="M10.5 13.5a3.6 3.6 0 0 0 5.1 0l2.6-2.6a3.6 3.6 0 0 0-5.1-5.1L11.7 7.2"/><path d="M13.5 10.5a3.6 3.6 0 0 0-5.1 0l-2.6 2.6a3.6 3.6 0 0 0 5.1 5.1l1.4-1.4"/>',
    "check": '<path d="m4.5 12.5 5 5 10-11"/>',
    "x": '<path d="m6 6 12 12M18 6 6 18"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4.5V10h-5.5"/>',
    "wifi": '<path d="M4 9.5a12 12 0 0 1 16 0"/><path d="M7 13a8 8 0 0 1 10 0"/><path d="M10 16.3a3.6 3.6 0 0 1 4 0"/><circle cx="12" cy="19" r=".9" fill="currentColor"/>',
    "palette": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.4 0 2-1 2-1.9 0-2 2-1.6 3.4-1.6 1.8 0 3.1-1.2 3.1-3.5A8.4 8.4 0 0 0 12 3.5z"/><circle cx="8.2" cy="10" r="1"/><circle cx="12" cy="7.6" r="1"/><circle cx="15.8" cy="10" r="1"/>',
    "speed": '<path d="M4.5 17a8 8 0 1 1 15 0"/><path d="m12 13 4-4"/><circle cx="12" cy="14" r="1.4"/>',
    "shield": '<path d="M12 3.5 19 6v6c0 4-3.2 7.2-7 8.5-3.8-1.3-7-4.5-7-8.5V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    "audio": '<path d="M9 18V6l10-2v12"/><circle cx="6.8" cy="18" r="2.4"/><circle cx="16.8" cy="16" r="2.4"/>',
    "video": '<rect x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path d="m10.5 9.5 4.5 2.5-4.5 2.5z"/>',
    "chevron-down": '<path d="m6 9.5 6 6 6-6"/>',
    "external": '<path d="M14 4.5h5.5V10"/><path d="m19.5 4.5-8 8"/><path d="M17 14v5.5H4.5V7H10"/>',
    "bolt": '<path d="M13.5 3 5.5 13.5H11l-1 7.5 8.5-11H13z"/>',
    "server": '<rect x="3.5" y="4.5" width="17" height="6" rx="2"/><rect x="3.5" y="13.5" width="17" height="6" rx="2"/><circle cx="7.5" cy="7.5" r=".8" fill="currentColor"/><circle cx="7.5" cy="16.5" r=".8" fill="currentColor"/>',
    "list": '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><circle cx="4.8" cy="6.5" r="1.1" fill="currentColor"/><circle cx="4.8" cy="12" r="1.1" fill="currentColor"/><circle cx="4.8" cy="17.5" r="1.1" fill="currentColor"/>',
    "volume": '<path d="M4 9.5h3.5L12.5 5v14L7.5 14.5H4z"/><path d="M16 9a4.2 4.2 0 0 1 0 6"/><path d="M18.5 6.5a8 8 0 0 1 0 11"/>',
    "volume-off": '<path d="M4 9.5h3.5L12.5 5v14L7.5 14.5H4z"/><path d="m16.5 9.5 5 5"/><path d="m21.5 9.5-5 5"/>',
}


def svg_markup(name: str, color: str, stroke: float = 1.8) -> str:
    body = _SVG.get(name, _SVG["info"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


@lru_cache(maxsize=256)
def render_pixmap(name: str, color: str, size: int = 20, ratio: float = 2.0) -> QPixmap:
    markup = svg_markup(name, color)
    renderer = QSvgRenderer(QByteArray(markup.encode("utf-8")))
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name: str, color: str, size: int = 20) -> QIcon:
    return QIcon(render_pixmap(name, color, size))
