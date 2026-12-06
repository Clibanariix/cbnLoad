"""Main pages: downloads, queues, schedules, history and about."""
from __future__ import annotations

import os
from datetime import datetime
from typing import Dict, List, Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from .. import VERSION
from ..manager import DownloadManager
from ..i18n import tr
from ..models import (
    CANCELLED, DONE, FAILED, PAUSED, QUEUED, RUNNING, DownloadQueue, Schedule,
    Task, human_size, human_speed,
)
from ..settings import SettingsStore
from ..store import StateStore
from ..themes import Theme
from .download_card import DownloadCard, open_in_explorer
from .icons import icon, render_pixmap
from .logo import logo_pixmap
from .widgets import (
    Card, EmptyState, IconAction, StatCard, ToggleSwitch, divider, label,
)


class BasePage(QWidget):
    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.store: StateStore = manager.store
        self.settings_store: SettingsStore = manager.settings
        self.theme = theme
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(26, 22, 26, 18)
        self.root.setSpacing(16)

    def refresh_theme(self, theme: Theme) -> None:
        self.theme = theme

    def on_show(self) -> None:
        pass

    def header(self, title: str, subtitle: str) -> tuple[QLabel, QHBoxLayout]:
        row = QHBoxLayout()
        column = QVBoxLayout()
        column.setSpacing(2)
        heading = QLabel(title)
        heading.setProperty("role", "h1")
        sub = QLabel(subtitle)
        sub.setProperty("role", "muted")
        column.addWidget(heading)
        column.addWidget(sub)
        row.addLayout(column, 1)
        self.root.addLayout(row)
        return heading, row


# -------------------------------------------------------------------- home
class HomePage(BasePage):
    FILTERS = [("All", "all"), ("Active", "active"), ("Queued", "queued"),
               ("Completed", "done"), ("Failed", "failed")]

    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        self._cards: Dict[str, DownloadCard] = {}
        self._filter = "all"
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self.rebuild)

        _, head_row = self.header("Downloads", "Everything cbnLoad is fetching, in one place.")
        self.new_btn = QPushButton("  New download")
        self.new_btn.setProperty("variant", "accent")
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        self.new_btn.setIconSize(QSize(15, 15))
        self.new_btn.setCursor(Qt.PointingHandCursor)
        head_row.addWidget(self.new_btn, 0, Qt.AlignTop)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_active = StatCard("Active now", "0", "bolt")
        self.stat_queued = StatCard("In queue", "0", "queue")
        self.stat_done = StatCard("Completed", "0", "check")
        self.stat_speed = StatCard("Total speed", "—", "speed")
        for card in (self.stat_active, self.stat_queued, self.stat_done, self.stat_speed):
            card.refresh(self.theme)
            stats_row.addWidget(card, 1)
        self.root.addLayout(stats_row)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.filter_buttons: List[QPushButton] = []
        for text, key in self.FILTERS:
            btn = QPushButton(text)
            btn.setProperty("variant", "chip")
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            chips.addWidget(btn)
            self.filter_buttons.append(btn)
        chips.addStretch(1)
        self.clear_btn = QPushButton("Clear finished")
        self.clear_btn.setProperty("variant", "ghost")
        self.clear_btn.clicked.connect(self._clear_finished)
        chips.addWidget(self.clear_btn)
        self.root.addLayout(chips)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(9)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        self.root.addWidget(self.scroll, 1)
        self.empty = EmptyState(
            "Nothing downloading yet",
            "Hit “New download”, drop a link and cbnLoad picks the right engine for it.",
            "download",
        )
        self.root.addWidget(self.empty, 1)
        self.empty.hide()

        manager.task_added.connect(lambda *_: self._schedule())
        manager.task_updated.connect(self._on_task_updated)
        manager.task_removed.connect(lambda *_: self._schedule())
        manager.state_changed.connect(self._schedule)
        manager.overall_speed.connect(self._on_speed)

        self.rebuild()

    # ------------------------------------------------------------- filters
    def _set_filter(self, key: str) -> None:
        self._filter = key
        for btn, (_, k) in zip(self.filter_buttons, self.FILTERS):
            btn.setChecked(k == key)
        self.rebuild()

    def _schedule(self) -> None:
        self._refresh_timer.start()

    def _on_speed(self, speed: float) -> None:
        self.stat_speed.set_value(human_speed(speed) if speed else "—")

    def _on_task_updated(self, task_id: str) -> None:
        task = self.store.find_task(task_id)
        card = self._cards.get(task_id)
        if task and card:
            card.update_from(task, self.store.queue_name(task.queue_id))
        else:
            self._schedule()
        self._update_stats()

    # ------------------------------------------------------------ building
    def _matches(self, task: Task) -> bool:
        if self._filter == "all":
            return True
        if self._filter == "active":
            return task.status in (RUNNING, "Analyzing")
        if self._filter == "queued":
            return task.status == QUEUED
        if self._filter == "done":
            return task.status == DONE
        if self._filter == "failed":
            return task.status == FAILED
        return True

    def rebuild(self) -> None:
        tasks = [t for t in self.store.tasks if self._matches(t)]
        order = {RUNNING: 0, "Analyzing": 0, QUEUED: 1, FAILED: 2, PAUSED: 3, DONE: 4, CANCELLED: 5}
        tasks.sort(key=lambda t: (order.get(t.status, 6), -t.created))
        visible_ids = {t.id for t in tasks}

        for task_id in list(self._cards):
            if task_id not in visible_ids:
                card = self._cards.pop(task_id)
                self.list_layout.removeWidget(card)
                card.hide()
                card.setParent(None)
                card.deleteLater()

        for index, task in enumerate(tasks):
            card = self._cards.get(task.id)
            if card is None:
                card = DownloadCard(task, self.theme, self.store.queue_name(task.queue_id))
                card.action_requested.connect(self._handle_action)
                self._cards[task.id] = card
            card.update_from(task, self.store.queue_name(task.queue_id))
            self.list_layout.insertWidget(index, card)

        has_tasks = bool(tasks)
        self.scroll.setVisible(has_tasks)
        self.empty.setVisible(not has_tasks)
        self._update_stats()

    def _update_stats(self) -> None:
        running = sum(1 for t in self.store.tasks if t.status == RUNNING)
        queued = sum(1 for t in self.store.tasks if t.status == QUEUED)
        done = sum(1 for t in self.store.tasks if t.status == DONE)
        self.stat_active.set_value(str(running))
        self.stat_queued.set_value(str(queued))
        self.stat_done.set_value(str(done))

    # ------------------------------------------------------------ actions
    def _handle_action(self, task_id: str, action: str) -> None:
        if action == "pause":
            self.manager.pause_task(task_id)
        elif action == "resume":
            self.manager.resume_task(task_id)
        elif action == "remove":
            self.manager.remove_task(task_id)
        elif action == "open":
            task = self.store.find_task(task_id)
            if task and task.output:
                open_in_explorer(task.output)

    def _clear_finished(self) -> None:
        self.manager.clear_finished()
        self._schedule()

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        for card in self._cards.values():
            card.refresh_theme(theme)
        for stat in (self.stat_active, self.stat_queued, self.stat_done, self.stat_speed):
            stat.refresh(theme)
        self.empty.refresh(theme)


# ------------------------------------------------------------------ queues
class QueueCard(QFrame):
    changed = Signal()

    def __init__(self, queue: DownloadQueue, manager: DownloadManager,
                 theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.queue = queue
        self.manager = manager
        self.theme = theme
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        name = QLabel(queue.name)
        name.setProperty("role", "card-title")
        top.addWidget(name)
        self.badge = QLabel("")
        self.badge.setProperty("role", "chip")
        top.addWidget(self.badge)
        top.addStretch(1)
        self.switch = ToggleSwitch(not queue.paused)
        self.switch.setToolTip("Pause this queue")
        self.switch.toggled.connect(self._toggle_pause)
        top.addWidget(self.switch)
        layout.addLayout(top)

        self.meta = QLabel("")
        self.meta.setProperty("role", "muted")
        layout.addWidget(self.meta)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        controls.addWidget(self._spin("Simultaneous", queue, "max_concurrent", 1, 12))
        controls.addWidget(self._spin("Priority", queue, "priority", 1, 10))
        controls.addStretch(1)

        start = QPushButton("Start queue")
        start.setProperty("variant", "ghost")
        start.clicked.connect(self._start_queue)
        controls.addWidget(start)
        edit = QPushButton("Edit")
        edit.setProperty("variant", "ghost")
        edit.clicked.connect(self._edit)
        controls.addWidget(edit)
        remove = QPushButton("Delete")
        remove.setProperty("variant", "danger")
        remove.clicked.connect(self._delete)
        controls.addWidget(remove)
        layout.addLayout(controls)
        self._refresh_counts()

    def _spin(self, caption: str, queue: DownloadQueue, attr: str,
              low: int, high: int) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        text = QLabel(caption)
        text.setProperty("role", "small")
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(getattr(queue, attr))
        spin.setFixedWidth(64)
        spin.valueChanged.connect(lambda value: self._set_attr(attr, value))
        row.addWidget(text)
        row.addWidget(spin)
        return holder

    def _set_attr(self, attr: str, value: int) -> None:
        setattr(self.queue, attr, value)
        self.manager.store.save(force=True)
        self.manager.queues_changed.emit()
        self.changed.emit()

    def _toggle_pause(self, enabled: bool) -> None:
        self.queue.paused = not enabled
        self.manager.store.save(force=True)
        self.manager.queues_changed.emit()
        self.manager.state_changed.emit()
        self._refresh_counts()

    def _start_queue(self) -> None:
        self.queue.paused = False
        self.switch.setChecked(True)
        for task in self.manager.store.queue_tasks(self.queue.id):
            if task.status in (FAILED, CANCELLED):
                task.status = QUEUED
        self.manager.store.save(force=True)
        self.manager.state_changed.emit()
        self._refresh_counts()

    def _edit(self) -> None:
        from .dialogs import QueueDialog
        dialog = QueueDialog(self.window(), self.queue)
        if dialog.exec():
            self.manager.store.save(force=True)
            self.manager.queues_changed.emit()

    def _delete(self) -> None:
        if self.manager.store.remove_queue(self.queue.id):
            self.manager.queues_changed.emit()
            self.manager.state_changed.emit()

    def _refresh_counts(self) -> None:
        tasks = [t for t in self.manager.store.tasks if t.queue_id == self.queue.id]
        active = sum(1 for t in tasks if t.status in (QUEUED, RUNNING))
        done = sum(1 for t in tasks if t.status == DONE)
        failed = sum(1 for t in tasks if t.status == FAILED)
        speed = sum(t.speed for t in tasks if t.status == RUNNING)
        state = "Paused" if self.queue.paused else "Running"
        self.badge.setText(state)
        self.badge.setStyleSheet(
            f"color: {self.theme.warning if self.queue.paused else self.theme.success};"
            "background: transparent; font-size: 10px; font-weight: 700;"
        )
        bits = [f"{active} {tr('waiting')}", f"{done} {tr('done')}"]
        if failed:
            bits.append(f"{failed} {tr('failed')}")
        if speed:
            bits.append(human_speed(speed))
        self.meta.setText("   ·   ".join(bits))


class QueuesPage(BasePage):
    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        self._cards: List[QueueCard] = []
        _, head = self.header("Queues", "Separate lanes with their own concurrency and priority.")
        self.new_btn = QPushButton("  New queue")
        self.new_btn.setProperty("variant", "accent")
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        self.new_btn.clicked.connect(self._new_queue)
        head.addWidget(self.new_btn, 0, Qt.AlignTop)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(10)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        self.root.addWidget(self.scroll, 1)

        manager.queues_changed.connect(self.rebuild)
        manager.state_changed.connect(self.refresh_counts)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_counts)
        self._timer.start(1500)
        self.rebuild()

    def rebuild(self) -> None:
        for card in self._cards:
            self.list_layout.removeWidget(card)
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards = []
        for index, queue in enumerate(sorted(self.store.queues, key=lambda q: -q.priority)):
            card = QueueCard(queue, self.manager, self.theme)
            self._cards.append(card)
            self.list_layout.insertWidget(index, card)
        self.container.updateGeometry()

    def refresh_counts(self) -> None:
        for card in self._cards:
            card._refresh_counts()

    def _new_queue(self) -> None:
        from ..models import DownloadQueue
        from .dialogs import QueueDialog
        dialog = QueueDialog(self, DownloadQueue(name=""))
        if dialog.exec() and dialog.queue:
            self.store.add_queue(dialog.queue)
            self.manager.queues_changed.emit()
            self.rebuild()

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        self.rebuild()


# --------------------------------------------------------------- schedules
class ScheduleCard(QFrame):
    changed = Signal()

    def __init__(self, schedule: Schedule, manager: DownloadManager,
                 theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.schedule = schedule
        self.manager = manager
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        badge = QFrame()
        badge.setObjectName("QueueBadge")
        badge.setFixedSize(42, 42)
        badge_layout = QVBoxLayout(badge)
        badge_layout.setContentsMargins(0, 0, 0, 0)
        icon_label = QLabel()
        icon_label.setPixmap(render_pixmap("clock", theme.accent, 19))
        icon_label.setAlignment(Qt.AlignCenter)
        badge_layout.addWidget(icon_label)
        layout.addWidget(badge)

        column = QVBoxLayout()
        column.setSpacing(3)
        self.name = QLabel(schedule.name)
        self.name.setProperty("role", "card-title")
        column.addWidget(self.name)
        self.when = QLabel("")
        self.when.setProperty("role", "small")
        column.addWidget(self.when)
        url = schedule.task.get("url", "")
        self.url = QLabel(url)
        self.url.setProperty("role", "small")
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        column.addWidget(self.url)
        layout.addLayout(column, 1)

        self.switch = ToggleSwitch(schedule.enabled)
        self.switch.toggled.connect(self._toggle)
        layout.addWidget(self.switch)

        edit = IconAction("settings", "Edit", theme)
        edit.clicked.connect(self._edit)
        delete = IconAction("trash", "Delete", theme)
        delete.clicked.connect(self._delete)
        layout.addWidget(edit)
        layout.addWidget(delete)
        self._tick()

    def _tick(self) -> None:
        repeat = {"once": "once", "daily": "every day", "weekdays": "weekdays"}.get(
            self.schedule.repeat, self.schedule.repeat)
        if not self.schedule.enabled:
            self.when.setText(f"Disabled · {self.schedule.at} · {repeat}")
            return
        if self.schedule.next_run:
            delta = self.schedule.next_run - datetime.now().timestamp()
            if delta > 0:
                if delta > 86400:
                    human = f"in {int(delta // 86400)}d {int((delta % 86400) // 3600)}h"
                elif delta > 3600:
                    human = f"in {int(delta // 3600)}h {int((delta % 3600) // 60)}m"
                else:
                    human = f"in {max(1, int(delta // 60))}m"
            else:
                human = "due now"
            self.when.setText(f"{self.schedule.at}  ·  {repeat}  ·  {human}")
        else:
            self.when.setText(f"{self.schedule.at}  ·  {repeat}")

    def _toggle(self, enabled: bool) -> None:
        self.schedule.enabled = enabled
        self.manager.store.save(force=True)
        self._tick()

    def _edit(self) -> None:
        from .dialogs import ScheduleDialog
        dialog = ScheduleDialog(self.manager.store, self.manager.settings, self.window(),
                                self.schedule)
        if dialog.exec():
            self.manager.store.save(force=True)
            self.manager.schedules_changed.emit()
            self._tick()

    def _delete(self) -> None:
        self.manager.store.remove_schedule(self.schedule.id)
        self.manager.schedules_changed.emit()
        self.changed.emit()


class SchedulesPage(BasePage):
    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        self._cards: List[ScheduleCard] = []
        _, head = self.header("Scheduler",
                              "Start downloads at a set time, even while the window is in the tray.")
        self.new_btn = QPushButton("  New schedule")
        self.new_btn.setProperty("variant", "accent")
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        self.new_btn.clicked.connect(self._new_schedule)
        head.addWidget(self.new_btn, 0, Qt.AlignTop)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(10)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        self.root.addWidget(self.scroll, 1)
        self.empty = EmptyState("No schedules yet",
                                "Queue a link and pick “Schedule” to run it later.",
                                "clock")
        self.root.addWidget(self.empty, 1)
        self.empty.hide()

        manager.schedules_changed.connect(self.rebuild)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self.rebuild()

    def rebuild(self) -> None:
        for card in self._cards:
            self.list_layout.removeWidget(card)
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards = []
        for index, schedule in enumerate(self.store.schedules):
            card = ScheduleCard(schedule, self.manager, self.theme)
            card.changed.connect(self.rebuild)
            self._cards.append(card)
            self.list_layout.insertWidget(index, card)
        self.container.updateGeometry()
        empty = not self.store.schedules
        self.scroll.setVisible(not empty)
        self.empty.setVisible(empty)

    def _tick(self) -> None:
        for card in self._cards:
            card._tick()

    def _new_schedule(self) -> None:
        from .dialogs import ScheduleDialog
        dialog = ScheduleDialog(self.store, self.settings_store, self)
        if dialog.exec() and dialog.schedule:
            self.store.add_schedule(dialog.schedule)
            self.manager.schedules_changed.emit()
            self.rebuild()

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        self.new_btn.setIcon(icon("plus", theme.accent_text, 16))
        self.empty.refresh(theme)
        self.rebuild()


# ----------------------------------------------------------------- history
class HistoryPage(BasePage):
    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        self._cards: Dict[str, DownloadCard] = {}
        _, head = self.header("History", "Completed and failed downloads from this bench.")
        self.clear_btn = QPushButton("Clear history")
        self.clear_btn.setProperty("variant", "ghost")
        self.clear_btn.clicked.connect(self._clear)
        head.addWidget(self.clear_btn, 0, Qt.AlignTop)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(9)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        self.root.addWidget(self.scroll, 1)
        self.empty = EmptyState("No history yet", "Finished downloads will land here.", "history")
        self.root.addWidget(self.empty, 1)
        self.empty.hide()
        manager.state_changed.connect(self.rebuild)
        self.rebuild()

    def _finished(self) -> List[Task]:
        return sorted(
            [t for t in self.store.tasks if t.status in (DONE, FAILED, CANCELLED)],
            key=lambda t: -t.finished,
        )

    def rebuild(self) -> None:
        tasks = self._finished()
        visible = {t.id for t in tasks}
        for task_id in list(self._cards):
            if task_id not in visible:
                card = self._cards.pop(task_id)
                self.list_layout.removeWidget(card)
                card.hide()
                card.setParent(None)
                card.deleteLater()
        for index, task in enumerate(tasks):
            card = self._cards.get(task.id)
            if card is None:
                card = DownloadCard(task, self.theme, self.store.queue_name(task.queue_id))
                card.action_requested.connect(self._handle)
                self._cards[task.id] = card
            card.update_from(task, self.store.queue_name(task.queue_id))
            self.list_layout.insertWidget(index, card)
        self.scroll.setVisible(bool(tasks))
        self.empty.setVisible(not tasks)

    def _handle(self, task_id: str, action: str) -> None:
        if action == "open":
            task = self.store.find_task(task_id)
            if task and task.output:
                open_in_explorer(task.output)
        elif action == "resume":
            self.manager.resume_task(task_id)
        elif action == "remove":
            self.manager.remove_task(task_id)
        elif action == "pause":
            pass

    def _clear(self) -> None:
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self, "Clear history",
                                "Remove finished entries from the list? Files stay on disk.") \
                == QMessageBox.Yes:
            self.manager.clear_finished()
            self.rebuild()

    def on_show(self) -> None:
        self.rebuild()

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        for card in self._cards.values():
            card.refresh_theme(theme)
        self.empty.refresh(theme)


# ------------------------------------------------------------------- about
class AboutPage(BasePage):
    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        self.root.setAlignment(Qt.AlignTop)
        self.header("About", "cbnLoad — a desktop download manager built to last.")

        card = Card(padding=22)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.logo_label = QLabel()
        self.logo_label.setPixmap(logo_pixmap(88, theme))
        row.addWidget(self.logo_label, 0, Qt.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(4)
        title = QLabel("cbnLoad")
        title.setProperty("role", "h1")
        column.addWidget(title)
        version = QLabel(f"Version {VERSION}  ·  modern rebuild")
        version.setProperty("role", "muted")
        column.addWidget(version)
        blurb = QLabel(
            "Multi-threaded direct downloads with resume, yt-dlp media extraction, "
            "per-queue concurrency, scheduling and a live theme engine."
        )
        blurb.setWordWrap(True)
        blurb.setProperty("role", "muted")
        column.addWidget(blurb)
        row.addLayout(column, 1)
        card.body.addLayout(row)
        self.root.addWidget(card)

        features = [
            ("download", "Direct engine", "HTTP range splitting, per-segment resume, size checks."),
            ("video", "Media engine", "yt-dlp with format selection, playlists and subtitles."),
            ("queue", "Queues", "Concurrency, priority, pause/resume, persisted across restarts."),
            ("clock", "Scheduler", "One-off, daily and weekday runs that survive a hidden window."),
            ("palette", "Themes", "Twenty palettes applied live, saved automatically."),
            ("shield", "Integrity", "ffprobe container checks and optional full decode."),
        ]
        grid = QHBoxLayout()
        for index, (icon_name, name, copy) in enumerate(features):
            tile = Card(padding=14, object_name="CardFlat")
            tile.body.setSpacing(6)
            badge = QLabel()
            badge.setPixmap(render_pixmap(icon_name, theme.accent, 20))
            tile.body.addWidget(badge)
            heading = QLabel(name)
            heading.setProperty("role", "card-title")
            tile.body.addWidget(heading)
            text = QLabel(copy)
            text.setProperty("role", "small")
            text.setWordWrap(True)
            tile.body.addWidget(text)
            grid.addWidget(tile, 1)
            if index == 2:
                self.root.addLayout(grid)
                grid = QHBoxLayout()
        self.root.addLayout(grid)
        self.root.addStretch(1)

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        self.logo_label.setPixmap(logo_pixmap(88, theme))
