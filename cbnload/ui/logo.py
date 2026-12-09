"""The cbnLoad mark: a rounded tile, a chunky download arrow, a play notch.

Drawn with QPainter so it stays razor sharp in the sidebar, the title bar,
the tray and the generated .ico — and recolours with every theme.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)

from ..themes import Theme

_ASSET_CACHE: dict[int, "QPixmap"] = {}


def draw_logo(painter: QPainter, rect: QRectF, theme: Theme) -> None:
    painter.setRenderHint(QPainter.Antialiasing, True)
    side = min(rect.width(), rect.height())
    rect = QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2, side, side)

    tile = QPainterPath()
    tile.addRoundedRect(rect, side * 0.28, side * 0.28)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(theme.accent))
    gradient.setColorAt(1.0, QColor(theme.accent_hover))
    painter.fillPath(tile, gradient)

    # Soft inner highlight for depth on light and dark tiles alike.
    gloss = QColor(255, 255, 255, 38)
    inner = QRectF(rect.left() + side * 0.06, rect.top() + side * 0.06,
                   side * 0.88, side * 0.44)
    path = QPainterPath()
    path.addRoundedRect(inner, side * 0.22, side * 0.22)
    painter.fillPath(path, gloss)

    ink = QColor(theme.accent_text)
    stroke = max(1.6, side * 0.085)
    pen = QPen(ink, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    cx = rect.center().x()
    top = rect.top() + side * 0.24
    bottom = rect.top() + side * 0.70
    painter.drawLine(QPointF(cx, top), QPointF(cx, bottom - stroke * 0.6))

    head = QPainterPath()
    head.moveTo(QPointF(cx - side * 0.16, bottom - side * 0.16))
    head.lineTo(QPointF(cx, bottom))
    head.lineTo(QPointF(cx + side * 0.16, bottom - side * 0.16))
    painter.drawPath(head)

    tray = QPainterPath()
    tray.moveTo(QPointF(cx - side * 0.21, rect.top() + side * 0.79))
    tray.lineTo(QPointF(cx + side * 0.21, rect.top() + side * 0.79))
    painter.setPen(QPen(ink, stroke * 0.85, Qt.SolidLine, Qt.RoundCap))
    painter.drawPath(tray)


def logo_pixmap(size: int = 64, theme: Theme | None = None) -> QPixmap:
    """The shipped mark when available, the drawn fallback otherwise."""
    from ..paths import asset
    from ..themes import get_theme
    key = int(size)
    cached = _ASSET_CACHE.get(key)
    if cached is not None:
        return cached
    path = asset("logo.png")
    if path:
        source = QPixmap(path)
        if not source.isNull():
            ratio = 2.0
            scaled = source.scaled(int(size * ratio), int(size * ratio),
                                   Qt.KeepAspectRatio, Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            _ASSET_CACHE[key] = scaled
            return scaled
    local = theme or get_theme("mocha")
    ratio = 2.0
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    draw_logo(painter, QRectF(0, 0, size * ratio, size * ratio), local)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def badge_pixmap(size: int = 64, theme: Theme | None = None,
                 circle: bool = True) -> QPixmap:
    """The mark on a filled tile — the taskbar/tray variant.

    The shipped logo is white-on-transparent, which disappears against a light
    taskbar. This pins it to a themed plate: a circle by default, so it reads as
    a proper badge next to the other tray icons.
    """
    from ..themes import get_theme
    local = theme or get_theme("mocha")
    ratio = 2.0
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    full = QRectF(0, 0, size * ratio, size * ratio)

    plate = QPainterPath()
    if circle:
        plate.addEllipse(full)
    else:
        plate.addRoundedRect(full, size * ratio * 0.26, size * ratio * 0.26)
    gradient = QLinearGradient(full.topLeft(), full.bottomRight())
    gradient.setColorAt(0.0, QColor(local.accent))
    gradient.setColorAt(1.0, QColor(local.accent_hover))
    painter.fillPath(plate, gradient)

    # A hairline keeps the circle from melting into a dark taskbar.
    ring = QColor(255, 255, 255, 46)
    painter.setPen(QPen(ring, max(1.0, size * ratio * 0.03)))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(plate)

    inner = size * ratio * 0.66
    mark = logo_pixmap(int(inner / ratio), local)
    if not mark.isNull():
        source = mark.toImage().scaled(
            int(inner), int(inner), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawImage(
            QRectF((full.width() - inner) / 2, (full.height() - inner) / 2, inner, inner),
            source,
        )
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


_STATE_CACHE: dict[tuple[str, int], "QPixmap"] = {}


def state_pixmap(size: int = 64, busy: bool = False) -> "QPixmap | None":
    """The shipped artwork: purple tile when idle, blue progress tile when busy."""
    from ..paths import asset
    key = ("busy" if busy else "idle", int(size))
    cached = _STATE_CACHE.get(key)
    if cached is not None and not cached.isNull():
        return cached
    path = asset("logo_busy.png" if busy else "logo_idle.png")
    if not path:
        return None
    source = QPixmap(path)
    if source.isNull():
        return None
    ratio = 2.0
    scaled = source.scaled(int(size * ratio), int(size * ratio),
                           Qt.KeepAspectRatio, Qt.SmoothTransformation)
    scaled.setDevicePixelRatio(ratio)
    _STATE_CACHE[key] = scaled
    return scaled


def state_icon(theme: Theme, busy: bool = False) -> QIcon:
    """Window/taskbar/tray icon that swaps while downloads are running."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pixmap = state_pixmap(size, busy)
        if pixmap is not None and not pixmap.isNull():
            icon.addPixmap(pixmap)
    if not icon.availableSizes():
        return badge_icon(theme)
    return icon


def badge_icon(theme: Theme) -> QIcon:
    """Multi-resolution badge icon for the window and the tray."""
    icon = QIcon()
    for s in (16, 20, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(badge_pixmap(s, theme))
    return icon


def logo_icon(theme: Theme, size: int = 64) -> QIcon:
    from ..paths import asset
    path = asset("logo.ico") or asset("logo.png")
    if path:
        source = QPixmap(path)
        if not source.isNull():
            return QIcon(source)
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(s, theme))
    return icon


def write_brand_files(theme: Theme, png_path: str, ico_path: str) -> None:
    """Render the mark to disk (used by tools/build_assets.py)."""
    from PySide6.QtGui import QImage
    image = QImage(512, 512, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    draw_logo(painter, QRectF(0, 0, 512, 512), theme)
    painter.end()
    image.save(png_path, "PNG")

    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = []
    for s in sizes:
        frames.append(logo_pixmap(s, theme).toImage())
    if frames:
        frames[-1].save(ico_path, "ICO")
