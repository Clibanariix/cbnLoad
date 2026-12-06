"""Reusable UI atoms: cards, stats, toggles, gradient progress, toasts."""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import (
    Property, QEasingCurve, QObject, QPoint, QPropertyAnimation, QRectF, QSize,
    Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..themes import Theme, get_theme
from .icons import icon, render_pixmap


class Card(QFrame):
    """Rounded surface used for every grouped block."""

    def __init__(self, parent: Optional[QWidget] = None, padding: int = 16,
                 hover: bool = False, object_name: str = "Card") -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(10)
        if hover:
            self.setAttribute(Qt.WA_Hover, True)


class StatCard(QFrame):
    def __init__(self, label: str, value: str = "0", icon_name: str = "download",
                 accent: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setMinimumHeight(84)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(36, 36)
        self.icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)

        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "stat")
        self.caption = QLabel(label)
        self.caption.setProperty("role", "muted")
        text_col.addWidget(self.value_label)
        text_col.addWidget(self.caption)
        layout.addLayout(text_col, 1)
        self._icon_name = icon_name
        self._accent = accent

    def refresh(self, theme: Theme) -> None:
        accent = self._accent or theme.accent
        self.icon_label.setPixmap(render_pixmap(self._icon_name, accent, 18))
        self.value_label.setStyleSheet(f"color: {theme.text};")

    def set_value(self, text: str) -> None:
        if self.value_label.text() != text:
            self.value_label.setText(text)


class ToggleSwitch(QWidget):
    """Animated iOS-style switch that reads better than a checkbox."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._theme = get_theme("mocha")

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def get_knob(self) -> float:
        return self._pos

    def set_knob(self, value: float) -> None:
        self._pos = float(value)
        self.update()

    # A real Qt property: QPropertyAnimation only drives properties that exist
    # in the meta-object, so a plain Python ``property`` never moves the knob.
    knob = Property(float, get_knob, set_knob)

    def isChecked(self) -> bool:  # noqa: N802 - Qt naming
        return self._checked

    def setChecked(self, checked: bool, animate: bool = True) -> None:  # noqa: N802
        if self._checked == checked:
            if not animate:
                self.set_knob(1.0 if checked else 0.0)
            return
        self._checked = checked
        target = 1.0 if checked else 0.0
        if not animate or not self.isVisible():
            self._anim.stop()
            self.set_knob(target)
            return
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.setChecked(not self._checked)
            self.toggled.emit(self._checked)
        super().mousePressEvent(event)

    def _live_theme(self) -> Theme:
        """Always paint with the theme the app is currently wearing."""
        app = QApplication.instance()
        key = app.property("theme_key") if app is not None else None
        return get_theme(key) if key else self._theme

    def paintEvent(self, event) -> None:  # noqa: N802
        self._theme = self._live_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        track_off = QColor(self._theme.surface_alt)
        track_on = QColor(self._theme.accent)
        mixed = QColor(
            int(track_off.red() + (track_on.red() - track_off.red()) * self._pos),
            int(track_off.green() + (track_on.green() - track_off.green()) * self._pos),
            int(track_off.blue() + (track_on.blue() - track_off.blue()) * self._pos),
        )
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, 13, 13)
        painter.fillPath(path, mixed)
        painter.setPen(QPen(QColor(self._theme.border), 1))
        painter.drawPath(path)

        radius = 10
        x = 3 + (self.width() - 6 - radius * 2) * self._pos
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(x, 3, radius * 2, radius * 2))
        painter.end()


class AuroraRoot(QWidget):
    """Window backdrop: a drifting scene instead of a flat fill.

    Five looks share one paint loop, picked in Settings under *Background*:
    ``aurora`` (soft colour fields), ``waves`` (sine bands), ``grid`` (a slowly
    drifting lattice), ``orbits`` (rotating rings) and ``off`` (flat fill, no
    painting cost). Animation stops whenever the window is hidden.
    """

    STYLES = ("aurora", "waves", "grid", "orbits", "off")

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None,
                 style: str = "aurora") -> None:
        super().__init__(parent)
        self.setObjectName("Root")
        self._theme = theme
        self._style = style if style in self.STYLES else "aurora"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_style(self, style: str) -> None:
        self._style = style if style in self.STYLES else "aurora"
        if self._style == "off":
            self._timer.stop()
        elif self.isVisible():
            self._timer.start()
        self.update()

    def style_name(self) -> str:
        return self._style

    def _tick(self) -> None:
        self._phase = (self._phase + 0.012) % (2 * math.pi)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._timer.isActive() and self._style != "off":
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    # ------------------------------------------------------------- painters
    def _paint_aurora(self, painter: QPainter, width: int, height: int) -> None:
        theme = self._theme
        base_alpha = (30, 22, 13) if theme.light else (52, 36, 22)
        blobs = (
            (theme.accent, 0.0, 0.36, base_alpha[0]),
            (theme.accent_hover, 2.2, 0.31, base_alpha[1]),
            (theme.success, 4.3, 0.24, base_alpha[2]),
        )
        for colour, offset, scale, alpha in blobs:
            cx = width * (0.16 + 0.66 * (0.5 + 0.5 * math.sin(self._phase + offset)))
            cy = height * (0.12 + 0.62 * (0.5 + 0.5 * math.cos(self._phase * 0.7 + offset)))
            radius = max(width, height) * scale
            inner = QColor(colour)
            inner.setAlpha(alpha)
            outer = QColor(colour)
            outer.setAlpha(0)
            gradient = QRadialGradient(cx, cy, radius)
            gradient.setColorAt(0.0, inner)
            gradient.setColorAt(0.55, QColor(inner.red(), inner.green(), inner.blue(), alpha // 3))
            gradient.setColorAt(1.0, outer)
            painter.fillRect(self.rect(), gradient)

    def _glow(self, painter: QPainter, cx: float, cy: float, radius: float,
              colour: str, alpha: int) -> None:
        inner = QColor(colour)
        inner.setAlpha(alpha)
        outer = QColor(colour)
        outer.setAlpha(0)
        gradient = QRadialGradient(cx, cy, radius)
        gradient.setColorAt(0.0, inner)
        gradient.setColorAt(0.55, QColor(inner.red(), inner.green(), inner.blue(), alpha // 3))
        gradient.setColorAt(1.0, outer)
        painter.fillRect(self.rect(), gradient)

    def _paint_waves(self, painter: QPainter, width: int, height: int) -> None:
        theme = self._theme
        self._glow(painter, width * 0.75, height * 0.18,
                   max(width, height) * 0.5, theme.accent,
                   26 if theme.light else 44)
        bands = 5
        step = max(6.0, height / 90.0)
        for index in range(bands):
            colour = QColor(theme.accent if index % 2 == 0 else theme.accent_hover)
            colour.setAlpha(16 if theme.light else 30)
            pen = QPen(colour, max(1.0, height / 900.0 * 4))
            painter.setPen(pen)
            base = height * (0.12 + 0.19 * index)
            amplitude = height * (0.045 + 0.012 * index)
            offset = self._phase + index * 0.9
            path = QPainterPath()
            x = 0.0
            first = True
            while x <= width:
                y = base + math.sin((x / max(1.0, width)) * math.pi * 3.0 + offset) * amplitude
                if first:
                    path.moveTo(x, y)
                    first = False
                else:
                    path.lineTo(x, y)
                x += step * 3
            painter.drawPath(path)

    def _paint_grid(self, painter: QPainter, width: int, height: int) -> None:
        theme = self._theme
        self._glow(painter, width * 0.3, height * 0.75,
                   max(width, height) * 0.45, theme.accent_hover,
                   22 if theme.light else 40)
        cell = 46.0
        drift = (self._phase * 18.0) % cell
        colour = QColor(theme.accent)
        colour.setAlpha(16 if theme.light else 30)
        painter.setPen(QPen(colour, 1))
        x = -cell + drift
        while x <= width:
            painter.drawLine(int(x), 0, int(x), height)
            x += cell
        y = -cell + drift
        while y <= height:
            painter.drawLine(0, int(y), width, int(y))
            y += cell
        dot = QColor(theme.accent_hover)
        dot.setAlpha(90 if theme.light else 130)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        pulse = 2.4 + 1.4 * math.sin(self._phase * 1.6)
        span = cell * 2
        gy = -span + drift
        row = 0
        while gy <= height:
            gx = -span + drift + (cell if row % 2 else 0)
            while gx <= width:
                painter.drawEllipse(QRectF(gx - pulse / 2, gy - pulse / 2, pulse, pulse))
                gx += span
            gy += span
            row += 1
        painter.setBrush(Qt.NoBrush)

    def _paint_orbits(self, painter: QPainter, width: int, height: int) -> None:
        theme = self._theme
        cx, cy = width * 0.5, height * 0.42
        self._glow(painter, cx, cy, max(width, height) * 0.55, theme.accent,
                   24 if theme.light else 42)
        for index, factor in enumerate((0.22, 0.33, 0.46)):
            colour = QColor(theme.accent_hover if index % 2 else theme.accent)
            colour.setAlpha(40 if theme.light else 62)
            painter.setPen(QPen(colour, 1.4))
            radius = min(width, height) * factor
            painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
            angle = self._phase * (1.0 + index * 0.35) + index
            px = cx + math.cos(angle) * radius
            py = cy + math.sin(angle) * radius
            body = QColor(theme.accent_hover)
            body.setAlpha(150 if theme.light else 210)
            painter.setPen(Qt.NoPen)
            painter.setBrush(body)
            painter.drawEllipse(QRectF(px - 3.2, py - 3.2, 6.4, 6.4))
            painter.setBrush(Qt.NoBrush)

    def paintEvent(self, event) -> None:  # noqa: N802
        theme = self._theme
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.bg))
        width, height = max(1, self.width()), max(1, self.height())
        painter_fn = {
            "aurora": self._paint_aurora,
            "waves": self._paint_waves,
            "grid": self._paint_grid,
            "orbits": self._paint_orbits,
        }.get(self._style)
        if painter_fn is not None:
            painter_fn(painter, width, height)
        painter.end()


class PressAnimator(QObject):
    """Short, cheap click feedback for every button in the app.

    Installed as an application-wide event filter so it costs no per-widget
    code. It only dips the button's opacity for ~110 ms; layout is untouched.
    """

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.enabled = True
        self._effects: dict = {}
        self._anims: list = []

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if not self.enabled:
            return False
        try:
            from PySide6.QtCore import QEvent
            from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect
            if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) \
                    and isinstance(obj, QAbstractButton) and obj.isVisible() \
                    and obj.isEnabled():
                effect = self._effects.get(id(obj))
                if effect is None or effect.parent() is not obj:
                    effect = QGraphicsOpacityEffect(obj)
                    effect.setOpacity(1.0)
                    obj.setGraphicsEffect(effect)
                    self._effects[id(obj)] = effect
                target = 0.62 if event.type() == QEvent.MouseButtonPress else 1.0
                anim = QPropertyAnimation(effect, b"opacity", self)
                anim.setDuration(90)
                anim.setStartValue(effect.opacity())
                anim.setEndValue(target)
                anim.setEasingCurve(QEasingCurve.OutQuad)
                anim.start()
                self._anims.append(anim)
                if len(self._anims) > 24:
                    self._anims = self._anims[-24:]
        except Exception:
            return False
        return False


class GradientProgress(QWidget):
    """Slim rounded bar with a moving highlight, painted per theme."""

    def __init__(self, height: int = 8, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._value = 0.0
        self._indeterminate = False
        self._phase = 0.0
        self._theme = get_theme("mocha")
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._advance)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_value(self, value: float) -> None:
        value = max(0.0, min(100.0, float(value or 0)))
        if abs(value - self._value) > 0.05:
            self._value = value
            self.update()

    def set_indeterminate(self, active: bool) -> None:
        if self._indeterminate == active:
            return
        self._indeterminate = active
        if active:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _advance(self) -> None:
        self._phase = (self._phase + 0.02) % 1.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        app = QApplication.instance()
        key = app.property("theme_key") if app is not None else None
        if key:
            self._theme = get_theme(key)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        track = QColor(self._theme.surface_alt)
        track_path = QPainterPath()
        track_path.addRoundedRect(rect, self.height() / 2, self.height() / 2)
        painter.fillPath(track_path, track)

        if self._indeterminate:
            segment = rect.width() * 0.32
            x = (rect.width() + segment) * self._phase - segment
            fill = QRectF(x, 0, segment, rect.height())
        else:
            fill = QRectF(0, 0, rect.width() * self._value / 100.0, rect.height())
        if fill.width() <= 0.5:
            painter.end()
            return
        gradient = QLinearGradient(fill.left(), 0, fill.right(), 0)
        gradient.setColorAt(0, QColor(self._theme.accent))
        gradient.setColorAt(1, QColor(self._theme.accent_hover))
        fill_path = QPainterPath()
        fill_path.addRoundedRect(fill, self.height() / 2, self.height() / 2)
        painter.fillPath(fill_path, gradient)
        painter.end()


class IconAction(QPushButton):
    """Small square icon button used on cards and headers."""

    def __init__(self, icon_name: str, tooltip: str = "", theme: Optional[Theme] = None,
                 variant: str = "ghost", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._theme = theme or get_theme("mocha")
        self.setProperty("variant", variant)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(30, 30)
        self.setIconSize(QSize(15, 15))
        self.setToolTip(tooltip)
        self.refresh(self._theme)

    def refresh(self, theme: Theme) -> None:
        self._theme = theme
        colour = theme.muted if self.property("variant") == "ghost" else theme.text
        self.setIcon(icon(self._icon_name, colour, 16))

    def set_icon_name(self, name: str) -> None:
        self._icon_name = name
        self.refresh(self._theme)


class EmptyState(QWidget):
    def __init__(self, title: str, subtitle: str, icon_name: str = "download",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(10)
        self.badge = QWidget()
        self.badge.setObjectName("EmptyIcon")
        self.badge.setFixedSize(68, 68)
        badge_layout = QVBoxLayout(self.badge)
        badge_layout.setContentsMargins(0, 0, 0, 0)
        badge_layout.setAlignment(Qt.AlignCenter)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        badge_layout.addWidget(self.icon_label)
        layout.addWidget(self.badge, 0, Qt.AlignHCenter)
        self.title = QLabel(title)
        self.title.setProperty("role", "h2")
        self.title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title)
        self.subtitle = QLabel(subtitle)
        self.subtitle.setProperty("role", "muted")
        self.subtitle.setAlignment(Qt.AlignCenter)
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)
        self._icon_name = icon_name

    def refresh(self, theme: Theme) -> None:
        self.icon_label.setPixmap(render_pixmap(self._icon_name, theme.accent, 28))


class Toast(QWidget):
    """Slide-in notification anchored to the main window."""

    def __init__(self, parent: QWidget, title: str, message: str,
                 theme: Theme, accent: str = "") -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 16, 10)
        layout.setSpacing(10)
        badge = QLabel()
        badge.setPixmap(render_pixmap("check", accent or theme.accent, 16))
        layout.addWidget(badge)
        column = QVBoxLayout()
        column.setSpacing(0)
        label = QLabel(title)
        label.setStyleSheet("font-weight: 700; font-size: 12px;")
        detail = QLabel(message)
        detail.setProperty("role", "muted")
        detail.setWordWrap(False)
        column.addWidget(label)
        column.addWidget(detail)
        layout.addLayout(column)
        self.setMinimumWidth(280)
        self.setMaximumWidth(420)
        self.adjustSize()

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 120))
        self.setGraphicsEffect(shadow)
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(230)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def show_toast(self, offset: int = 0) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        end = QPoint(parent.width() - self.width() - 24, 22 + offset)
        start = QPoint(end.x(), end.y() - 24)
        self.move(start)
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.start()
        QTimer.singleShot(3600, self._dismiss)

    def _dismiss(self) -> None:
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(220)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.finished.connect(self.deleteLater)
        fade.start()
        self._fade = fade


class ToastHost:
    """Stacks toasts so several notifications never overlap."""

    def __init__(self, parent: QWidget, theme: Theme) -> None:
        self.parent = parent
        self.theme = theme
        self._active = 0

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme

    def push(self, title: str, message: str, accent: str = "") -> None:
        toast = Toast(self.parent, title, message, self.theme, accent)
        offset = self._active * 74
        toast.show_toast(offset)
        self._active += 1
        QTimer.singleShot(3800, self._dec)
        toast.destroyed.connect(lambda: None)

    def _dec(self) -> None:
        self._active = max(0, self._active - 1)


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def section_title(text: str, subtitle: str = "") -> QWidget:
    holder = QWidget()
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    title = QLabel(text)
    title.setProperty("role", "h2")
    layout.addWidget(title)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setProperty("role", "muted")
        layout.addWidget(sub)
    return holder


def label(text: str, role: str = "") -> QLabel:
    widget = QLabel(text)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(True)
    return widget
