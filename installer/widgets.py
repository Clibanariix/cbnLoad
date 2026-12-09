"""Hand-painted widgets that carry the installer's motion.

Everything here is drawn with QPainter on top of one animated background, so the
setup stays a single small window with no image assets besides the brand mark.
"""
from __future__ import annotations

import math

from PySide6.QtCore import (
    Property, QEasingCurve, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

from . import theme

# (colour, x-ratio, y-ratio, radius-ratio, speed, phase)
_ORBS = (
    (theme.ACCENT, 0.16, 0.10, 0.62, 0.28, 0.0),
    (theme.CYAN, 0.92, 0.22, 0.52, 0.21, 1.9),
    (theme.PINK, 0.78, 0.96, 0.58, 0.17, 3.4),
    ("#3b82f6", 0.34, 1.02, 0.50, 0.24, 5.1),
)

_STARS = tuple(
    (0.037 * ((i * 61) % 100), 0.051 * ((i * 37) % 100),
     0.55 + 0.45 * math.sin(i * 1.7), 0.9 + (i % 3) * 0.5)
    for i in range(46)
)


def font(size: int, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI", "Tahoma", "Vazirmatn", "IRANSans"])
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


class Aurora(QWidget):
    """The animated backdrop: drifting colour clouds, a slow ribbon, faint stars.

    It also paints the rounded card and its hairline, so the whole setup looks
    like one floating panel instead of a stack of rectangles.
    """

    def __init__(self, parent: QWidget | None = None, radius: int = 20) -> None:
        super().__init__(parent)
        self._t = 0.0
        self._radius = radius
        # No WA_TransparentForMouseEvents here: on Windows that flag is honoured
        # for the whole subtree, so every button inside this card became
        # unclickable. An empty mousePressEvent keeps the background passive
        # without poisoning the children.
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        # One animation tick for the whole window, not one timer per effect.
        self._t += 0.016
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        event.ignore()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(path)

        base = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        base.setColorAt(0.0, QColor(theme.BG_TOP))
        base.setColorAt(1.0, QColor(theme.BG_BOTTOM))
        painter.fillPath(path, base)

        span = min(rect.width(), rect.height())
        for colour, rx, ry, rr, speed, phase in _ORBS:
            cx = rect.width() * rx + math.sin(self._t * speed + phase) * rect.width() * 0.11
            cy = rect.height() * ry + math.cos(self._t * speed * 0.8 + phase) * rect.height() * 0.09
            radius = span * rr
            cloud = QRadialGradient(cx, cy, radius)
            tint = QColor(colour)
            tint.setAlpha(78)
            cloud.setColorAt(0.0, tint)
            tint.setAlpha(24)
            cloud.setColorAt(0.55, tint)
            tint.setAlpha(0)
            cloud.setColorAt(1.0, tint)
            painter.setBrush(cloud)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPoint(int(cx), int(cy)), int(radius), int(radius))

        self._paint_stars(painter, rect)
        self._paint_ribbon(painter, rect)

        # Vignette keeps the centre calm and the copy readable.
        vignette = QRadialGradient(rect.center(), span * 0.95)
        vignette.setColorAt(0.45, QColor(0, 0, 0, 0))
        vignette.setColorAt(1.0, QColor(0, 0, 0, 130))
        painter.setBrush(vignette)
        painter.drawPath(path)

    def _paint_stars(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(Qt.NoPen)
        for fx, fy, phase, size in _STARS:
            twinkle = 0.5 + 0.5 * math.sin(self._t * 1.4 + phase * 6.0)
            dot = QColor(255, 255, 255, int(12 + 46 * twinkle))
            painter.setBrush(dot)
            painter.drawEllipse(QRectF(rect.width() * fx, rect.height() * fy,
                                       size, size))

    def _paint_ribbon(self, painter: QPainter, rect: QRectF) -> None:
        wave = QPainterPath()
        wave.moveTo(0, rect.height() * 0.80)
        steps = 26
        for i in range(steps + 1):
            x = rect.width() * i / steps
            y = (rect.height() * 0.80
                 + math.sin(i * 0.42 + self._t * 0.55) * rect.height() * 0.035
                 + math.sin(i * 0.19 - self._t * 0.3) * rect.height() * 0.022)
            wave.lineTo(x, y)
        wave.lineTo(rect.width(), rect.height())
        wave.lineTo(0, rect.height())
        wave.closeSubpath()

        glow = QLinearGradient(0, rect.height() * 0.7, 0, rect.height())
        top = QColor(theme.ACCENT)
        top.setAlpha(30)
        bottom = QColor(theme.ACCENT_DEEP)
        bottom.setAlpha(0)
        glow.setColorAt(0.0, top)
        glow.setColorAt(1.0, bottom)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawPath(wave)


class LogoBadge(QWidget):
    """The brand mark with a breathing halo and a slowly sweeping arc."""

    def __init__(self, size: int = 76, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size + 34, size + 34)
        self._angle = 0.0
        self._t = 0.0
        self._pixmap = self._load_mark()
        self._timer = QTimer(self)
        self._timer.setInterval(28)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @staticmethod
    def _load_mark() -> QPixmap | None:
        import os

        from . import base_dir
        root = base_dir()
        candidates = [
            os.path.join(root, "assets", "logo.png"),
            os.path.join(root, "cbnload", "assets", "logo.png"),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "cbnload", "assets", "logo.png"),
        ]
        pixmap = QPixmap()
        for candidate in candidates:
            if os.path.exists(candidate):
                pixmap = QPixmap(candidate)
                if not pixmap.isNull():
                    break
        if pixmap.isNull():
            return None
        ratio = 2.0
        scaled = pixmap.scaled(int(96 * ratio), int(96 * ratio),
                               Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(ratio)
        return scaled

    def _tick(self) -> None:
        self._angle = (self._angle + 1.4) % 360
        self._t += 0.016
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        box = QRectF(0, 0, self.width(), self.height())
        centre = box.center()
        mark = self._size
        pulse = 0.5 + 0.5 * math.sin(self._t * 1.6)

        # Breathing glow behind the tile.
        glow = QRadialGradient(centre, mark * 0.95)
        tint = QColor(theme.ACCENT)
        tint.setAlpha(int(40 + 55 * pulse))
        glow.setColorAt(0.0, tint)
        tint.setAlpha(0)
        glow.setColorAt(1.0, tint)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(centre, mark * 0.95, mark * 0.95)

        # A comet arc that keeps travelling around the mark.
        ring = QRectF(centre.x() - mark * 0.66, centre.y() - mark * 0.66,
                      mark * 1.32, mark * 1.32)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1.4))
        painter.drawEllipse(ring)
        arc = QLinearGradient(ring.topLeft(), ring.bottomRight())
        arc.setColorAt(0.0, QColor(theme.ACCENT))
        arc.setColorAt(1.0, QColor(theme.CYAN))
        pen = QPen()
        pen.setWidthF(2.4)
        pen.setCapStyle(Qt.RoundCap)
        pen.setBrush(arc)
        painter.setPen(pen)
        painter.drawArc(ring, int(-self._angle * 16), int(78 * 16))

        target = QRectF(centre.x() - mark / 2, centre.y() - mark / 2, mark, mark)
        if self._pixmap is not None:
            painter.drawPixmap(target, self._pixmap, QRectF(self._pixmap.rect()))
        else:
            tile = QPainterPath()
            tile.addRoundedRect(target, mark * 0.26, mark * 0.26)
            painter.fillPath(tile, QColor(theme.ACCENT))


class Switch(QAbstractButton):
    """Animated pill toggle — the checkbox the app itself uses."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(44, 25)
        self._pos = 0.0          # 0 = off, 1 = on
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._slide)

    def _slide(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def get_knob(self) -> float:
        return self._pos

    def set_knob(self, value: float) -> None:
        self._pos = float(value)
        self.update()

    knob = Property(float, get_knob, set_knob)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        track = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        off = QColor(32, 39, 55)
        on = QColor(theme.ACCENT)
        blend = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.setBrush(blend)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        diameter = self.height() - 7
        travel = self.width() - diameter - 7
        # Right-to-left: off sits on the right, on slides left, matching the UI.
        x = 3.5 + (travel - travel * self._pos) if self.layoutDirection() == Qt.RightToLeft \
            else 3.5 + travel * self._pos
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 240))
        painter.drawEllipse(QRectF(x, 3.5, diameter, diameter))


class OptionRow(QWidget):
    """A titled switch row with a soft hover wash."""

    def __init__(self, title: str, subtitle: str, checked: bool = True,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, False)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 14, 14, 14)
        row.setSpacing(14)

        text = QVBoxLayout()
        text.setSpacing(3)
        name = QLabel(title)
        name.setObjectName("bullet")
        hint = QLabel(subtitle)
        hint.setObjectName("small")
        for label in (name, hint):
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        text.addWidget(name)
        text.addWidget(hint)
        row.addLayout(text, 1)

        self.switch = Switch()
        self.switch.setChecked(checked)
        row.addWidget(self.switch, 0, Qt.AlignVCenter)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.switch.toggle()
        super().mouseReleaseEvent(event)

    def isChecked(self) -> bool:  # noqa: N802
        return self.switch.isChecked()


class StepRow(QWidget):
    """One line of the install checklist: dot, label, tick when done."""

    IDLE, ACTIVE, DONE = 0, 1, 2

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._state = self.IDLE
        self._reveal = 0.0
        self.setFixedHeight(32)
        self._anim = QPropertyAnimation(self, b"reveal", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def state(self) -> int:
        return self._state

    def set_state(self, state: int) -> None:
        if state == self._state:
            return
        self._state = state
        if state == self.DONE:
            self._anim.stop()
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        self.update()

    def get_reveal(self) -> float:
        return self._reveal

    def set_reveal(self, value: float) -> None:
        self._reveal = float(value)
        self.update()

    reveal = Property(float, get_reveal, set_reveal)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        y = self.height() / 2
        cx = self.width() - 12

        if self._state == self.DONE:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.ACCENT))
            painter.drawEllipse(QPoint(int(cx), int(y)), 9, 9)
            pen = QPen(QColor(255, 255, 255), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(cx - 4.2, y)
            path.lineTo(cx - 1.0, y + 3.0)
            path.lineTo(cx + 4.4, y - 3.4)
            painter.drawPath(path)
            colour = QColor(theme.TEXT)
        elif self._state == self.ACTIVE:
            pulse = 0.5 + 0.5 * math.sin(self._reveal * math.pi)
            ring = QColor(theme.CYAN)
            ring.setAlpha(150)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ring, 1.6))
            painter.drawEllipse(QPoint(int(cx), int(y)), 8, 8)
            painter.setPen(Qt.NoPen)
            dot = QColor(theme.CYAN)
            dot.setAlpha(int(120 + 100 * pulse))
            painter.setBrush(dot)
            painter.drawEllipse(QPoint(int(cx), int(y)), 3, 3)
            colour = QColor(theme.TEXT)
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 40), 1.4))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPoint(int(cx), int(y)), 4, 4)
            colour = QColor(theme.DIM)

        painter.setPen(colour)
        painter.setFont(font(12, QFont.Medium))
        painter.drawText(QRectF(0, 0, self.width() - 34, self.height()),
                         int(Qt.AlignRight | Qt.AlignVCenter), self._text)


class StepRing(QWidget):
    """Big circular progress: gradient sweep, glowing head, count in the middle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(116, 116)
        self._value = 0.0
        self._shown = 0.0
        self._spin = 0.0
        self._done = False
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._timer = QTimer(self)
        self._timer.setInterval(28)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        eased = self._shown + (self._value - self._shown) * 0.18
        if abs(eased - self._shown) > 0.01:
            self._shown = eased
        self._shown = min(1.0, max(0.0, self._shown))
        self._spin = (self._spin + 2.2) % 360
        self.update()

    def get_value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, float(value)))
        self.update()

    value = Property(float, get_value, set_value)

    def set_progress(self, fraction: float) -> None:
        self._value = max(0.0, min(1.0, fraction))

    def set_done(self, done: bool) -> None:
        self._done = done
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        side = min(self.width(), self.height())
        box = QRectF((self.width() - side) / 2 + 9, (self.height() - side) / 2 + 9,
                     side - 18, side - 18)

        painter.setPen(Qt.NoPen)
        glow = QRadialGradient(box.center(), side * 0.55)
        tint = QColor(theme.ACCENT)
        tint.setAlpha(46 if not self._done else 70)
        glow.setColorAt(0.0, tint)
        tint.setAlpha(0)
        glow.setColorAt(1.0, tint)
        painter.setBrush(glow)
        painter.drawEllipse(box)

        track = QPen(QColor(255, 255, 255, 26), 7, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(track)
        painter.drawArc(box, 0, 360 * 16)

        if self._shown > 0.002:
            arc = QLinearGradient(box.topLeft(), box.bottomRight())
            arc.setColorAt(0.0, QColor(theme.ACCENT))
            arc.setColorAt(0.6, QColor(theme.CYAN))
            arc.setColorAt(1.0, QColor(theme.PINK))
            pen = QPen()
            pen.setWidthF(7)
            pen.setCapStyle(Qt.RoundCap)
            pen.setBrush(arc)
            painter.setPen(pen)
            start = 90 * 16
            painter.drawArc(box, start, int(-360 * 16 * self._shown))

            # A bright head riding the end of the sweep.
            glow_dot = QColor(255, 255, 255, 190)
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow_dot)
            angle = math.radians(90 - 360 * self._shown)
            radius = box.width() / 2
            hx = box.center().x() + math.cos(angle) * radius
            hy = box.center().y() - math.sin(angle) * radius
            painter.drawEllipse(QPoint(int(hx), int(hy)), 3, 3)

        if self._done:
            pen = QPen(QColor(255, 255, 255), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            c = box.center()
            path = QPainterPath()
            path.moveTo(c.x() - 15, c.y() + 1)
            path.lineTo(c.x() - 4, c.y() + 12)
            path.lineTo(c.x() + 17, c.y() - 13)
            painter.drawPath(path)
        else:
            painter.setPen(QColor(theme.TEXT))
            painter.setFont(font(21, QFont.DemiBold))
            painter.drawText(box, int(Qt.AlignCenter), f"{int(self._shown * 100)}%")


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("primary")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(44)
        self.setDefault(True)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(87, 55, 214, 160))
        self.setGraphicsEffect(shadow)


class GhostButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("ghost")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(44)


class WindowButton(QPushButton):
    def __init__(self, glyph: str, close: bool = False,
                 parent: QWidget | None = None) -> None:
        super().__init__(glyph, parent)
        self.setObjectName("windowClose" if close else "window")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(32, 30)


class Avatar(QLabel):
    """Tiny helper for the tag line under the brand name."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setFixedSize(QSize(150, 18))
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
