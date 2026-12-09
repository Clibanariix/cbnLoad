"""A single download row: thumbnail-free, dense, informative."""
from __future__ import annotations

import os
import subprocess
from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from ..i18n import tr
from ..models import (
    CANCELLED, DONE, FAILED, PAUSED, QUEUED, RUNNING, Task, human_eta,
    human_size, human_speed,
)
from ..themes import Theme
from .icons import render_pixmap
from .widgets import GradientProgress, IconAction


STATUS_COLOURS = {
    DONE: "success", FAILED: "danger", RUNNING: "accent",
    PAUSED: "warning", QUEUED: "muted", CANCELLED: "muted",
}


def _when(timestamp: float) -> str:
    if not timestamp:
        return ""
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d  %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""


def _quality_text(task: Task) -> str:
    if task.audio_only:
        return "Audio"
    if task.engine == "direct":
        return "File"
    return f"{task.quality}p" if task.quality else "Media"


def _kind_text(task: Task) -> str:
    if task.audio_only:
        return "Audio"
    if task.kind == "playlist_item" or task.playlist:
        return "Playlist"
    if task.engine == "direct":
        return "File"
    return "Video"


class DownloadCard(QFrame):
    action_requested = Signal(str, str)   # task_id, action

    def __init__(self, task: Task, theme: Theme, queue_name: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.task_id = task.id
        self.theme = theme
        self.setMinimumHeight(96)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 13, 14, 13)
        outer.setSpacing(13)

        self.badge = QLabel()
        self.badge.setFixedSize(42, 42)
        self.badge.setAlignment(Qt.AlignCenter)
        badge_holder = QFrame()
        badge_holder.setObjectName("QueueBadge")
        badge_holder.setFixedSize(42, 42)
        holder_layout = QVBoxLayout(badge_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.addWidget(self.badge)
        outer.addWidget(badge_holder)

        column = QVBoxLayout()
        column.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.title = QLabel(task.display_title)
        self.title.setProperty("role", "card-title")
        # Ignored horizontally: a long title must never force the page (and the
        # window) wider than the user made it.
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(self.title, 1)
        self.quality = QLabel(_quality_text(task))
        self.quality.setProperty("role", "chip")
        top.addWidget(self.quality)
        self.status = QLabel(task.status)
        self.status.setProperty("role", "chip")
        top.addWidget(self.status)
        column.addLayout(top)

        self.subtitle = QLabel(self._subtitle(task, queue_name))
        self.subtitle.setProperty("role", "small")
        self.subtitle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.subtitle.setTextInteractionFlags(Qt.TextSelectableByMouse)
        column.addWidget(self.subtitle)

        self.bar = GradientProgress(7)
        column.addWidget(self.bar)

        self.meta = QLabel("")
        self.meta.setProperty("role", "small")
        self.meta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        column.addWidget(self.meta)

        self.error = QLabel("")
        self.error.setProperty("role", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        column.addWidget(self.error)

        outer.addLayout(column, 1)

        self.actions = QHBoxLayout()
        self.actions.setSpacing(4)
        self.btn_toggle = IconAction("pause", "Pause", theme)
        self.btn_remove = IconAction("x", "Remove", theme)
        self.btn_open = IconAction("folder", "Open folder", theme)
        self.btn_toggle.clicked.connect(self._toggle)
        self.btn_remove.clicked.connect(lambda: self.action_requested.emit(self.task_id, "remove"))
        self.btn_open.clicked.connect(
            lambda: self.action_requested.emit(self.task_id, "open")
        )
        self.actions.addWidget(self.btn_open)
        self.actions.addWidget(self.btn_toggle)
        self.actions.addWidget(self.btn_remove)
        action_widget = QWidget()
        action_widget.setLayout(self.actions)
        self.actions.setContentsMargins(0, 0, 0, 0)
        action_col = QVBoxLayout()
        action_col.addWidget(action_widget, 0, Qt.AlignTop)
        action_col.addStretch(1)
        outer.addLayout(action_col)

        self._task_status = task.status
        self.update_from(task, queue_name)

    # ----------------------------------------------------------------- data
    @staticmethod
    def _subtitle(task: Task, queue_name: str) -> str:
        host = ""
        try:
            from urllib.parse import urlparse
            host = urlparse(task.url).hostname or ""
        except Exception:
            host = ""
        bits = [b for b in (host, task.engine.title() if task.engine else "",
                            queue_name, _kind_text(task)) if b]
        return "  ·  ".join(bits) or task.url

    def update_from(self, task: Task, queue_name: str = "") -> None:
        self.title.setText(task.display_title)
        self.quality.setText(tr(_quality_text(task)))
        self.status.setText(tr(task.status))
        self.subtitle.setText(self._subtitle(task, queue_name))
        self.error.setVisible(task.status == FAILED and bool(task.error))
        if task.error:
            self.error.setText(task.error[:400])

        colour = {
            DONE: self.theme.success, FAILED: self.theme.danger,
            RUNNING: self.theme.accent, PAUSED: self.theme.warning,
        }.get(task.status, self.theme.muted)
        self.status.setStyleSheet(
            f"color: {colour}; background: transparent; border: 1px solid {colour}44;"
            "border-radius: 9px; padding: 3px 9px; font-size: 10px; font-weight: 700;"
        )

        icon_name = "audio" if task.audio_only else (
            "list" if task.kind == "playlist_item" else (
                "server" if task.engine == "direct" else "video"))
        self.badge.setPixmap(render_pixmap(icon_name, self.theme.accent, 19))

        self.bar.set_theme(self.theme)
        if task.status == RUNNING:
            self.bar.set_indeterminate(task.total <= 0)
            self.bar.set_value(task.progress)
            pieces = [f"{task.progress:.0f}%",
                      human_size(task.downloaded) + (" / " + human_size(task.total) if task.total else ""),
                      human_speed(task.speed),
                      f"{tr('ETA')} " + human_eta(task.eta) if task.eta else ""]
            self.meta.setText("   ·   ".join(p for p in pieces if p))
        elif task.status == DONE:
            self.bar.set_indeterminate(False)
            self.bar.set_value(100)
            pieces = [human_size(task.total)]
            if task.folder:
                pieces.append(f"{tr('saved to')} {task.folder}")
            if task.finished:
                pieces.append(_when(task.finished))
            self.meta.setText("   ·   ".join(p for p in pieces if p))
        elif task.status == FAILED:
            self.bar.set_indeterminate(False)
            self.bar.set_value(0)
            pieces = [tr("Failed — retry from the card menu")]
            if task.finished:
                pieces.append(_when(task.finished))
            self.meta.setText("   ·   ".join(pieces))
        elif task.status == PAUSED:
            self.bar.set_indeterminate(False)
            self.bar.set_value(task.progress)
            self.meta.setText(f"{tr('Paused')} {task.progress:.0f}%   ·   {human_size(task.downloaded)}")
        else:
            self.bar.set_indeterminate(False)
            self.bar.set_value(0)
            self.meta.setText(tr("Waiting for a slot"))

        busy = task.status in (RUNNING, QUEUED)
        self.btn_toggle.set_icon_name("pause" if busy else "play")
        self.btn_toggle.setToolTip(tr("Pause" if busy else "Resume"))
        self.btn_open.setEnabled(bool(task.output))
        self._task_status = task.status

    def refresh_theme(self, theme: Theme) -> None:
        self.theme = theme
        for button in (self.btn_toggle, self.btn_remove, self.btn_open):
            button.refresh(theme)

    # -------------------------------------------------------------- actions
    def _toggle(self) -> None:
        action = "pause" if self._task_status in (RUNNING, QUEUED) else "resume"
        self.action_requested.emit(self.task_id, action)


def open_in_explorer(path: str) -> None:
    """Select the file in Explorer (Windows) or open the containing folder."""
    if not path:
        return
    try:
        if os.name == "nt":
            if os.path.isfile(path):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                os.startfile(os.path.dirname(path) or path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path) or path])
    except Exception:
        pass
