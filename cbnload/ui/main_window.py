"""Main window: sidebar navigation, page stack, tray integration."""
from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QMainWindow, QMenu, QPushButton, QStackedWidget, QSystemTrayIcon,
    QVBoxLayout, QWidget,
)

from .. import APP_NAME, VERSION
from ..i18n import apply_tree, set_language, tr
from ..manager import DownloadManager
from ..models import ANALYZING, RUNNING, human_speed
from ..settings import SettingsStore
from ..store import StateStore
from ..themes import Theme, apply_theme, get_theme
from .dialogs import AddDownloadDialog, QualityChoiceDialog
from .icons import icon, render_pixmap
from .logo import badge_icon, logo_icon, logo_pixmap, state_icon
from .pages import AboutPage, HistoryPage, HomePage, QueuesPage, SchedulesPage
from .settings_page import SettingsPage
from .widgets import AuroraRoot, PressAnimator, ToastHost, divider


class Sidebar(QFrame):
    navigate = Signal(int)
    new_download = Signal()

    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(222)
        self.theme = theme
        self._compact = False
        layout = QVBoxLayout(self)
        self._layout = layout
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(36, 36)
        self.logo.setPixmap(logo_pixmap(36, theme))
        brand_row.addWidget(self.logo)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        self.brand_name = QLabel("cbnLoad")
        self.brand_name.setProperty("role", "brand")
        self.brand_tag = QLabel("download manager")
        self.brand_tag.setProperty("role", "small")
        brand_col.addWidget(self.brand_name)
        brand_col.addWidget(self.brand_tag)
        brand_row.addLayout(brand_col, 1)
        layout.addLayout(brand_row)
        layout.addSpacing(6)

        self.new_btn = QPushButton("  New download")
        self.new_btn.setProperty("variant", "accent")
        self.new_btn.setCursor(Qt.PointingHandCursor)
        self.new_btn.setMinimumHeight(38)
        self.new_btn.clicked.connect(self.new_download)
        layout.addWidget(self.new_btn)
        layout.addSpacing(8)

        self.nav_buttons: List[QPushButton] = []
        entries = [
            ("Downloads", "home"), ("Queues", "queue"), ("Scheduler", "clock"),
            ("History", "history"), ("Settings", "settings"), ("About", "info"),
        ]
        for index, (text, icon_name) in enumerate(entries):
            btn = QPushButton(f"  {text}")
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(QSize(17, 17))
            btn.setProperty("icon_name", icon_name)
            btn.setProperty("full_text", text)
            btn.setToolTip(tr(text))
            btn.setChecked(index == 0)
            btn.clicked.connect(lambda _=False, i=index: self.navigate.emit(i))
            layout.addWidget(btn)
            self.nav_buttons.append(btn)

        layout.addStretch(1)
        layout.addWidget(divider())

        self.speed = QLabel("Idle")
        self.speed.setProperty("role", "small")
        layout.addWidget(self.speed)
        footer = QLabel(f"v{VERSION}  ·  ofx")
        footer.setProperty("role", "small")
        layout.addWidget(footer)
        self.refresh_theme(theme)

    def set_compact(self, compact: bool) -> None:
        """Icon-only rail for small windows; labels come back when there is room."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedWidth(66 if compact else 222)
        self._layout.setContentsMargins(*((10, 16, 10, 14) if compact else (16, 18, 16, 16)))
        self.brand_name.setVisible(not compact)
        self.brand_tag.setVisible(not compact)
        self.new_btn.setText("+" if compact else "  " + tr("New download"))
        self.new_btn.setToolTip(tr("New download"))
        for btn in self.nav_buttons:
            text = tr(str(btn.property("full_text") or ""))
            btn.setText("" if compact else "  " + text)
            btn.setToolTip(text)

    def set_active(self, index: int) -> None:
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        self.refresh_theme(self.theme)

    def set_speed(self, bps: float) -> None:
        self.speed.setText(f"{human_speed(bps)} {tr('total')}" if bps else tr("Idle"))

    def refresh_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.logo.setPixmap(logo_pixmap(36, theme))
        for btn in self.nav_buttons:
            name = btn.property("icon_name")
            colour = theme.accent if btn.isChecked() else theme.muted_sidebar
            btn.setIcon(icon(name, colour, 18))


class MainWindow(QMainWindow):
    def __init__(self, store: StateStore, settings_store: SettingsStore) -> None:
        super().__init__()
        self.store = store
        self.settings_store = settings_store
        self.settings = settings_store.settings
        self.theme = get_theme(self.settings.theme)
        self._quitting = False
        self._tray_hint_shown = False
        set_language(self.settings.language or "fa")

        self.manager = DownloadManager(store, settings_store, self)
        self.setWindowTitle(f"{APP_NAME} — {tr('Media Downloader')}")
        # Small enough to sit beside a browser on a laptop without going
        # fullscreen; every page reflows below 1040px (compact rail, 2×2 stats).
        self.setMinimumSize(820, 600)
        self._compact_sidebar: bool | None = None
        self._brand_busy: bool | None = None
        self._brand_timer = QTimer(self)
        self._brand_timer.setSingleShot(True)
        self._brand_timer.setInterval(250)
        self._brand_timer.timeout.connect(self._sync_brand_icon)
        self._page_anims: list = []
        self.setWindowIcon(state_icon(self.theme))
        self._click_animator = PressAnimator(self)
        QApplication.instance().installEventFilter(self._click_animator)

        root = AuroraRoot(self.theme, style=self.settings.bg_animation)
        self.aurora = root
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self.sidebar = Sidebar(self.theme)
        shell.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        shell.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.home = HomePage(self.manager, self.theme)
        self.queues = QueuesPage(self.manager, self.theme)
        self.schedules = SchedulesPage(self.manager, self.theme)
        self.history = HistoryPage(self.manager, self.theme)
        self.settings_page = SettingsPage(self.manager, self.theme)
        self.about = AboutPage(self.manager, self.theme)
        self.pages = [self.home, self.queues, self.schedules, self.history,
                      self.settings_page, self.about]
        for page in self.pages:
            self.stack.addWidget(page)

        self.toasts = ToastHost(self, self.theme)

        self.sidebar.navigate.connect(self._navigate)
        self.sidebar.new_download.connect(self.open_new_download)
        self.home.new_btn.clicked.connect(self.open_new_download)
        self.settings_page.theme_selected.connect(self.set_theme)
        self.settings_page.language_selected.connect(self.set_language)
        self.settings_page.font_selected.connect(self.set_font)
        self.settings_page.background_selected.connect(self.set_background)
        self.settings_page.animations_toggled.connect(self.set_animations)
        self.settings_page.sound_toggled.connect(self.home.sync_sound)
        self.home.sound_changed.connect(self.settings_page.sound_switch.setChecked)
        self.manager.notified.connect(self._notify)
        self.manager.overall_speed.connect(self.sidebar.set_speed)
        self.manager.schedules_changed.connect(self._sync_scheduler)
        self.manager.quality_choice_required.connect(self._ask_quality)
        # Purple tile at rest, blue progress tile while anything downloads.
        self.manager.task_updated.connect(lambda *_: self._brand_timer.start())
        self.manager.state_changed.connect(self._brand_timer.start)
        self._sync_brand_icon()

        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.open_new_download)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=lambda: self._navigate(4))

        self._build_tray()
        self._restore_geometry()
        apply_tree(self)
        self._apply_compact_layout()
        self._navigate(0)

        from ..scheduler import SchedulerService
        self.scheduler = SchedulerService(store, self._fire_schedule)
        self.scheduler.start()

        if self.settings.retry_failed_on_start:
            QTimer.singleShot(1200, self.manager.retry_failed)

    # ----------------------------------------------------------------- tray
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(state_icon(self.theme), self)
        self.tray.setToolTip(f"{APP_NAME} {VERSION}")
        menu = QMenu()
        self.action_show = QAction("Show window", self)
        self.action_show.triggered.connect(self._show_window)
        self.action_pause = QAction("Pause all", self)
        self.action_pause.triggered.connect(self.manager.pause_all)
        self.action_resume = QAction("Resume all", self)
        self.action_resume.triggered.connect(self.manager.resume_all)
        self.action_quit = QAction("Quit", self)
        self.action_quit.triggered.connect(self._quit)
        for action in (self.action_show, self.action_pause, self.action_resume):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.action_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._show_window()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _notify(self, title: str, message: str) -> None:
        if self.settings.notifications:
            localised = tr(title)
            self.toasts.push(localised, message)
            if self.tray.isVisible() and not self.isVisible():
                self.tray.showMessage(localised, message, QSystemTrayIcon.Information, 4000)

    # -------------------------------------------------------------- routing
    def _navigate(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.sidebar.set_active(index)
        page = self.pages[index]
        page.on_show()
        self._fade_in(page)
        self.settings.last_page = ["home", "queues", "schedules", "history",
                                   "settings", "about"][index]
        self.settings_store.save(delay=1.0)

    def _fade_in(self, page: QWidget) -> None:
        """A calm 260 ms fade whenever the page changes."""
        if not getattr(self.settings, "ui_animations", True):
            return
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.15)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(260)
        anim.setStartValue(0.15)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
        self._page_anims = [a for a in self._page_anims
                            if a.state() == QAbstractAnimation.Running] + [anim]
        anim.start()

    def _sync_brand_icon(self) -> None:
        busy = any(task.status in (RUNNING, ANALYZING) for task in self.store.tasks)
        if busy == self._brand_busy:
            return
        self._brand_busy = busy
        icon = state_icon(self.theme, busy)
        self.setWindowIcon(icon)
        tray = getattr(self, "tray", None)
        if tray is not None:
            tray.setIcon(icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(icon)

    def _ask_quality(self, task_id: str, heights, requested: int) -> None:
        """The site had no stream at the chosen height — let the user pick."""
        task = self.store.find_task(task_id)
        dialog = QualityChoiceDialog(self, self.theme,
                                     task.display_title if task else "",
                                     int(requested or 0), list(heights or []))
        if dialog.exec() == QualityChoiceDialog.Accepted and dialog.quality:
            self.manager.set_task_quality(task_id, dialog.quality)

    def open_new_download(self) -> None:
        dialog = AddDownloadDialog(self.store, self.settings_store, self.theme, self)
        if dialog.exec() != AddDownloadDialog.Accepted:
            return
        if dialog.schedule is not None:
            self.store.add_schedule(dialog.schedule)
            self.manager.schedules_changed.emit()
            self.toasts.push("Scheduled", f"{dialog.schedule.name} · {dialog.schedule.at}")
            return
        if not dialog.created:
            return
        tasks = dialog.created
        for task in tasks:
            task.status = "Queued"
        self.manager.add_tasks(tasks)
        if dialog.action == "now":
            for task in tasks:
                self.manager.resume_task(task.id)
        self._navigate(0)
        label = tasks[0].display_title if len(tasks) == 1 else f"{len(tasks)} items"
        self.toasts.push("Added to the bench", label)

    def _fire_schedule(self, task) -> None:
        self.manager.add_task(task)
        self.toasts.push("Schedule fired", task.display_title)

    def _sync_scheduler(self) -> None:
        # SchedulerService reads the same store, so a signal is enough.
        pass

    # ------------------------------------------------------------- language
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_compact_layout()

    def _apply_compact_layout(self) -> None:
        compact = self.width() < 1040
        if compact == self._compact_sidebar:
            return
        self._compact_sidebar = compact
        self.sidebar.set_compact(compact)

    def set_language(self, code: str) -> None:
        set_language(code)
        self.settings.language = code
        self.settings_store.save()
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(Qt.RightToLeft if code == "fa" else Qt.LeftToRight)
        apply_tree(self)
        for action, source in (
            (self.action_show, "Show window"), (self.action_pause, "Pause all"),
            (self.action_resume, "Resume all"), (self.action_quit, "Quit"),
        ):
            action.setText(tr(source))
        self.setWindowTitle(f"{APP_NAME} — {tr('Media Downloader')}")

    # ---------------------------------------------------------------- theme
    def set_theme(self, key: str) -> None:
        if key == self.theme.key:
            return
        self.theme = apply_theme(QApplication.instance(), key,
                                self.settings.font_family or "")
        self.settings.theme = key
        self.settings_store.save()
        self.sidebar.refresh_theme(self.theme)
        self.aurora.set_theme(self.theme)
        for page in self.pages:
            page.refresh_theme(self.theme)
        self.toasts.set_theme(self.theme)
        icon = state_icon(self.theme, bool(self._brand_busy))
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_font(self, family: str) -> None:
        """Swap the UI typeface everywhere without a restart."""
        self.settings.font_family = family
        self.settings_store.save()
        apply_theme(QApplication.instance(), self.theme.key, family)
        self.refresh_theme()

    def set_background(self, style: str) -> None:
        self.settings.bg_animation = style
        self.settings_store.save()
        self.aurora.set_style(style)

    def set_animations(self, enabled: bool) -> None:
        self.settings.ui_animations = bool(enabled)
        self.settings_store.save()
        self._click_animator.enabled = bool(enabled)

    def refresh_theme(self) -> None:
        self.sidebar.refresh_theme(self.theme)
        for page in self.pages:
            page.refresh_theme(self.theme)
        self.toasts.set_theme(self.theme)

    # ------------------------------------------------------------- geometry
    def _restore_geometry(self) -> None:
        # Launch shape: never maximised, never touching the screen edge, and
        # always opened in the middle. Only the *size* is remembered — a saved
        # position is what used to leave the window parked half off screen.
        raw = self.settings.window_geometry
        size: tuple[int, int] | None = None
        if raw:
            try:
                _x, _y, w, h = (int(v) for v in raw.split(","))
                if w >= 900 and h >= 600:
                    size = (w, h)
            except (ValueError, TypeError):
                pass
        self._center_on_screen(size)
        try:
            index = ["home", "queues", "schedules", "history",
                     "settings", "about"].index(self.settings.last_page)
            self._navigate(index)
        except ValueError:
            pass

    def _center_on_screen(self, size: tuple[int, int] | None = None) -> None:
        """A centred window with breathing room from every screen edge."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(*(size or (1200, 800)))
            return
        area = screen.availableGeometry()
        margin = max(24, int(min(area.width(), area.height()) * 0.035))
        limit_w = max(900, area.width() - margin * 2)
        limit_h = max(600, area.height() - margin * 2)
        if size:
            width, height = size
        else:
            width = int(min(area.width() * 0.78, 1320))
            height = int(min(area.height() * 0.82, 880))
        width = max(self.minimumWidth(), min(width, limit_w))
        height = max(self.minimumHeight(), min(height, limit_h))
        self.resize(width, height)
        self.move(area.x() + (area.width() - width) // 2,
                  area.y() + (area.height() - height) // 2)
        self.setWindowState(self.windowState() & ~Qt.WindowMaximized)

    def _save_geometry(self) -> None:
        geo = self.geometry()
        self.settings.window_geometry = f"{geo.x()},{geo.y()},{geo.width()},{geo.height()}"
        self.settings_store.save_now()

    # -------------------------------------------------------------- closing
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._quitting or not self.settings.close_to_tray:
            self._shutdown()
            event.accept()
            return
        event.ignore()
        self.hide()
        if not self._tray_hint_shown and self.settings.notifications:
            self._tray_hint_shown = True
            self.tray.showMessage(
                APP_NAME,
                "Still running in the tray — queues and schedules keep going.",
                QSystemTrayIcon.Information, 3500,
            )

    def _quit(self) -> None:
        self._quitting = True
        self._shutdown()
        QApplication.instance().quit()

    def _shutdown(self) -> None:
        self._save_geometry()
        try:
            self.scheduler.stop()
        except Exception:
            pass
        self.manager.shutdown()
        self.tray.hide()
