"""Settings page: live theme picker and every engine knob."""
from __future__ import annotations

import os
import threading
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout,
    QWidget,
)

from ..engines import (
    AUDIO_LANGUAGES, COOKIE_BROWSERS, SUBTITLE_LANGUAGES, js_runtime_status,
    normalize_language,
)
from ..i18n import LANGUAGES, apply_tree, current_language, tr
from ..logger import log
from ..manager import DownloadManager
from ..netutil import test_proxy
from ..settings import SettingsStore
from ..themes import FONTS, THEMES, THEME_ORDER, Theme
from ..tools import ffmpeg_path, ffprobe_path, resolved_dir
from .icons import icon, render_pixmap
from .pages import BasePage
from .widgets import Card, ToggleSwitch, divider, label


class ThemePreview(QFrame):
    clicked = Signal(str)

    def __init__(self, theme: Theme, selected: bool, parent=None) -> None:
        super().__init__(parent)
        self.theme_data = theme
        self.setFixedHeight(116)
        self.setMinimumWidth(120)
        self.setMaximumWidth(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("Card")
        self._selected = selected
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        preview = QFrame()
        preview.setFixedHeight(46)
        preview.setStyleSheet(
            f"background: {theme.bg}; border-radius: 9px; border: 1px solid {theme.border};"
        )
        strip = QHBoxLayout(preview)
        strip.setContentsMargins(8, 8, 8, 8)
        strip.setSpacing(5)
        for colour in (theme.accent, theme.accent_hover, theme.surface_alt, theme.muted):
            dot = QLabel()
            dot.setFixedSize(16, 16)
            dot.setStyleSheet(f"background: {colour}; border-radius: 8px;")
            strip.addWidget(dot)
        strip.addStretch(1)
        layout.addWidget(preview)

        name = QLabel(theme.name)
        name.setWordWrap(True)
        name.setStyleSheet(f"font-weight: 700; font-size: 11px; color: {theme.text if not theme.light else '#0f172a'};")
        layout.addWidget(name)

        # The card itself carries the theme's own surface so the picker previews it.
        self.setStyleSheet(
            f"QFrame#Card {{ background: {theme.sidebar}; border: 2px solid "
            f"{theme.accent if selected else theme.border}; border-radius: 14px; }}"
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit(self.theme_data.key)
        super().mousePressEvent(event)


class SettingsPage(BasePage):
    theme_selected = Signal(str)
    language_selected = Signal(str)
    font_selected = Signal(str)
    background_selected = Signal(str)
    animations_toggled = Signal(bool)
    proxy_tested = Signal(bool, str)

    def __init__(self, manager: DownloadManager, theme: Theme, parent=None) -> None:
        super().__init__(manager, theme, parent)
        settings = self.settings_store.settings
        self.settings = settings
        self.header("Settings", "Every knob is saved the moment you flip it.")

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(0, 0, 8, 8)
        self.body_layout.setSpacing(14)
        self.scroll.setWidget(body)
        self.root.addWidget(self.scroll, 1)

        self._build_appearance()
        self._build_downloads()
        self._build_naming()
        self._build_media()
        self._build_speed()
        self._build_network()
        self._build_retries()
        self._build_behaviour()
        self._build_tools()
        self.body_layout.addStretch(1)

        self.proxy_tested.connect(self._on_proxy_tested)
        apply_tree(self)

    # --------------------------------------------------------------- helpers
    def _card(self, title: str, subtitle: str = "") -> Card:
        card = Card(padding=18)
        head = QVBoxLayout()
        head.setSpacing(2)
        heading = QLabel(title)
        heading.setProperty("role", "card-title")
        head.addWidget(heading)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setProperty("role", "small")
            head.addWidget(sub)
        card.body.addLayout(head)
        self.body_layout.addWidget(card)
        return card

    def _row(self, card: Card, caption: str, widget: QWidget, hint: str = "") -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        column = QVBoxLayout()
        column.setSpacing(1)
        title = QLabel(caption)
        title.setStyleSheet("font-size: 12px; font-weight: 600;")
        column.addWidget(title)
        if hint:
            note = QLabel(hint)
            note.setProperty("role", "small")
            note.setWordWrap(True)
            column.addWidget(note)
        layout.addLayout(column, 1)
        layout.addWidget(widget)
        card.body.addWidget(row)
        return row

    def _toggle(self, card: Card, caption: str, attr: str, hint: str = "",
                on_change: Optional[Callable[[bool], None]] = None) -> ToggleSwitch:
        switch = ToggleSwitch(bool(getattr(self.settings, attr)))
        switch.setObjectName(f"Toggle_{attr}")
        switch.set_theme(self.theme)

        def handler(value: bool) -> None:
            setattr(self.settings, attr, value)
            self.settings_store.save()
            self.manager.refresh_speed_limit()
            if on_change:
                on_change(value)
            log.info("setting %s = %s", attr, value)

        switch.toggled.connect(handler)
        self._row(card, caption, switch, hint)
        return switch

    def _spin(self, card: Card, caption: str, attr: str, low: int, high: int,
              suffix: str = "", hint: str = "", on_change=None) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(int(getattr(self.settings, attr)))
        spin.setFixedWidth(110)
        if suffix:
            spin.setSuffix(f" {suffix}")

        def handler(value: int) -> None:
            setattr(self.settings, attr, value)
            self.settings_store.save()
            if on_change:
                on_change(value)

        spin.valueChanged.connect(handler)
        self._row(card, caption, spin, hint)
        return spin

    # ------------------------------------------------------------ appearance
    def _build_appearance(self) -> None:
        card = self._card("Appearance", "Themes apply instantly — no restart, saved automatically.")

        language = QComboBox()
        for label, code in LANGUAGES:
            language.addItem(label, code)
        index = language.findData(current_language() or self.settings.language)
        language.setCurrentIndex(max(0, index))

        def language_changed(_index: int) -> None:
            code = language.currentData() or "fa"
            self.settings.language = code
            self.settings_store.save()
            self.language_selected.emit(code)

        language.currentIndexChanged.connect(language_changed)
        self._row(card, "Language", language,
                  "The whole interface flips the moment you pick it.")

        font = QComboBox()
        font.setEditable(False)
        for name in FONTS:
            font.addItem(name, name)
        index = font.findData(self.settings.font_family or FONTS[0])
        if index < 0:
            font.addItem(self.settings.font_family, self.settings.font_family)
            index = font.count() - 1
        font.setCurrentIndex(max(0, index))

        def font_changed(_i: int) -> None:
            name = font.currentData() or FONTS[0]
            self.settings.font_family = name
            self.settings_store.save()
            self.font_selected.emit(name)

        font.currentIndexChanged.connect(font_changed)
        self._row(card, "Font", font,
                  "Applies everywhere at once. JetBrains Mono is the default; "
                  "Persian faces are listed too.")

        background = QComboBox()
        for label, key in (("Aurora (soft colour fields)", "aurora"),
                           ("Waves (drifting bands)", "waves"),
                           ("Grid (moving lattice)", "grid"),
                           ("Orbits (rotating rings)", "orbits"),
                           ("Off (flat background)", "off")):
            background.addItem(label, key)
        background.setCurrentIndex(max(0, background.findData(self.settings.bg_animation)))

        def background_changed(_i: int) -> None:
            key = background.currentData() or "aurora"
            self.settings.bg_animation = key
            self.settings_store.save()
            self.background_selected.emit(key)

        background.currentIndexChanged.connect(background_changed)
        self._row(card, "Background", background,
                  "Pick the animation behind your pages — or turn it off for speed.")

        self._toggle(card, "Click animations", "ui_animations",
                     "Buttons dip while pressed. Turn off for a plain, instant feel.",
                     on_change=lambda value: self.animations_toggled.emit(value))

        grid = QGridLayout()
        grid.setSpacing(10)
        self.theme_previews = []
        for position, key in enumerate(THEME_ORDER):
            preview = ThemePreview(THEMES[key], key == self.settings.theme)
            preview.clicked.connect(self._choose_theme)
            grid.addWidget(preview, position // 5, position % 5)
            self.theme_previews.append(preview)
        card.body.addLayout(grid)

    def _choose_theme(self, key: str) -> None:
        self.settings.theme = key
        self.settings_store.save()
        for preview in self.theme_previews:
            selected = preview.theme_data.key == key
            t = preview.theme_data
            preview.setStyleSheet(
                f"QFrame#Card {{ background: {t.sidebar}; border: 2px solid "
                f"{t.accent if selected else t.border}; border-radius: 14px; }}"
            )
        self.theme_selected.emit(key)

    # ------------------------------------------------------------- downloads
    def _build_downloads(self) -> None:
        card = self._card("Downloads", "Where files land and how media is chosen.")

        holder = QWidget()
        holder.setMinimumWidth(380)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.folder_edit = QLineEdit(self.settings.download_dir)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._pick_folder)
        row.addWidget(self.folder_edit, 1)
        row.addWidget(browse)
        self.folder_edit.editingFinished.connect(self._save_folder)
        self._row(card, "Download folder", holder)

        quality = QComboBox()
        for q in (2160, 1440, 1080, 720, 480, 360, 240):
            quality.addItem(f"{q}p", q)
        for i in range(quality.count()):
            if quality.itemData(i) == self.settings.default_quality:
                quality.setCurrentIndex(i)
        quality.currentIndexChanged.connect(
            lambda i: self._set("default_quality", quality.itemData(i)))
        self._row(card, "Default quality", quality)

        subs = QComboBox()
        for caption, code in SUBTITLE_LANGUAGES:
            subs.addItem(caption, code)
        current = normalize_language(self.settings.subtitles, "off")
        subs.setCurrentIndex(max(0, subs.findData(current)))
        subs.currentIndexChanged.connect(
            lambda _i: self._set("subtitles", subs.currentData() or "off"))
        self._row(card, "Subtitles", subs,
                  "“Original” downloads the captions in the video's own language.")

        audio = QComboBox()
        for caption, code in AUDIO_LANGUAGES:
            audio.addItem(caption, code)
        audio.setCurrentIndex(max(0, audio.findData(
            (self.settings.audio_language or "original").lower())))
        audio.currentIndexChanged.connect(
            lambda _i: self._set("audio_language", audio.currentData() or "original"))
        self._row(card, "Audio track", audio,
                  "Original keeps the language the video was recorded in; picking "
                  "another one downloads that dub when the site offers it.")

        card.body.addWidget(divider())
        self._toggle(card, "Save video description", "save_description",
                     "Writes a .description.txt next to every video.")
        self._toggle(card, "Playlist into its own folder", "playlist_folder",
                     "Every playlist gets a folder named after it.")
        self._toggle(card, "Save metadata", "save_metadata",
                     "Writes title, date, tags and source as .metadata.json.")
        self._toggle(card, "Audio only", "audio_only",
                     "Extract audio for new downloads by default.")
        self._toggle(card, "Verify downloaded files", "verify_integrity",
                     "ffprobe container and stream checks after each download.")
        self.deep_switch = self._toggle(card, "Deep verify (decode whole file)", "deep_verify",
                                        "Slower, but catches damaged streams.")

    # --------------------------------------------------------------- naming
    def _build_naming(self) -> None:
        card = self._card("Naming & folders",
                          "How files are named and where playlists land.")
        naming = QComboBox()
        for label, key in (("Plain title", "plain"), ("Title [quality]", "quality"),
                           ("Uploader - title", "uploader")):
            naming.addItem(label, key)
        naming.setCurrentIndex(max(0, naming.findData(self.settings.filename_template)))
        naming.currentIndexChanged.connect(
            lambda _i: self._set("filename_template", naming.currentData()))
        self._row(card, "File name", naming,
                  "The quality tag keeps a 480p file from masking a new 1080p download.")

        merge = QComboBox()
        for label, key in (("Automatic", "auto"), ("MP4", "mp4"), ("MKV", "mkv")):
            merge.addItem(label, key)
        merge.setCurrentIndex(max(0, merge.findData(self.settings.merge_container)))
        merge.currentIndexChanged.connect(
            lambda _i: self._set("merge_container", merge.currentData()))
        self._row(card, "Merge container", merge,
                  "Video and audio streams are remuxed into this container.")

        self._spin(card, "Playlist items to load", "max_playlist_items", 20, 5000)

    # ---------------------------------------------------------------- media
    def _build_media(self) -> None:
        card = self._card(
            "YouTube & media sites",
            "Sign-in cookies and the JavaScript runtime the extractor needs.",
        )
        cookies = QComboBox()
        cookies.addItems(COOKIE_BROWSERS)
        cookies.setCurrentText(self.settings.cookies_browser)
        cookies.currentTextChanged.connect(lambda text: self._set("cookies_browser", text))
        self._row(card, "Cookies from browser", cookies,
                  "Pick the browser you are logged into YouTube with. Cookies are read "
                  "locally and never uploaded.")

        holder = QWidget()
        holder.setMinimumWidth(380)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.cookies_edit = QLineEdit(self.settings.cookies_file)
        self.cookies_edit.setPlaceholderText("Optional cookies.txt")
        self.cookies_edit.editingFinished.connect(
            lambda: self._set("cookies_file", self.cookies_edit.text().strip()))
        pick = QPushButton("Browse")
        pick.clicked.connect(self._pick_cookies)
        row.addWidget(self.cookies_edit, 1)
        row.addWidget(pick)
        self._row(card, "Cookies file", holder,
                  "A Netscape cookies.txt export; used instead of the browser when set.")

        card.body.addWidget(divider())
        self._toggle(card, "Browser impersonation", "impersonate",
                     "Impersonates a real browser (curl-cffi). Helps sites that block plain "
                     "requests.")

        runtime_row = QWidget()
        runtime_layout = QHBoxLayout(runtime_row)
        runtime_layout.setContentsMargins(0, 0, 0, 0)
        runtime_layout.setSpacing(10)
        self.runtime_status = QLabel("")
        self.runtime_status.setProperty("role", "small")
        self.runtime_status.setWordWrap(True)
        recheck = QPushButton("Re-check")
        recheck.setProperty("variant", "ghost")
        recheck.clicked.connect(self._refresh_runtime_status)
        runtime_layout.addWidget(self.runtime_status, 1)
        runtime_layout.addWidget(recheck)
        self._row(card, "JavaScript runtime", runtime_row,
                  "Deno or Node lets yt-dlp unlock every YouTube format.")
        self._refresh_runtime_status()

    def _pick_cookies(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select cookies.txt", "", "Cookies (*.txt);;All files (*.*)")
        if path:
            self.cookies_edit.setText(path)
            self._set("cookies_file", path)

    def _refresh_runtime_status(self) -> None:
        ok, message = js_runtime_status()
        self.runtime_status.setText("● " + tr(message))
        self.runtime_status.setStyleSheet(
            f"color: {self.theme.success if ok else self.theme.warning}; font-size: 11px;")

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Download folder", self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)
            self._save_folder()

    def _save_folder(self) -> None:
        value = self.folder_edit.text().strip()
        if value:
            self._set("download_dir", value)
            try:
                os.makedirs(value, exist_ok=True)
            except OSError as exc:
                log.warning("download folder not creatable: %s", exc)

    # ----------------------------------------------------------------- speed
    def _build_speed(self) -> None:
        card = self._card("Speed & connections", "Cap bandwidth and choose how hard the engine pushes.")
        self.speed_switch = ToggleSwitch(self.settings.speed_limit_kbps > 0)
        self.speed_switch.set_theme(self.theme)
        self.speed_spin = QSpinBox()
        self.speed_spin.setRange(64, 200000)
        self.speed_spin.setSingleStep(256)
        self.speed_spin.setSuffix(" KB/s")
        self.speed_spin.setValue(max(64, self.settings.speed_limit_kbps or 2048))
        self.speed_spin.setFixedWidth(140)
        self.speed_spin.setEnabled(self.settings.speed_limit_kbps > 0)

        holder = QWidget()
        holder.setMinimumWidth(280)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.speed_spin)
        row.addWidget(self.speed_switch)

        def speed_toggle(enabled: bool) -> None:
            self.speed_spin.setEnabled(enabled)
            self.settings.speed_limit_kbps = self.speed_spin.value() if enabled else 0
            self.settings_store.save()
            self.manager.refresh_speed_limit()

        def speed_changed(value: int) -> None:
            if self.speed_switch.isChecked():
                self.settings.speed_limit_kbps = value
                self.settings_store.save()
                self.manager.refresh_speed_limit()

        self.speed_switch.toggled.connect(speed_toggle)
        self.speed_spin.valueChanged.connect(speed_changed)
        self._row(card, "Speed limit", holder, "0 means unlimited; the cap is shared across parts.")

        self._spin(card, "Simultaneous downloads (global)", "concurrent_downloads", 1, 16)
        self._toggle(card, "Multi-part downloads", "multipart_enabled",
                     "Split ranged files across connections, resume per segment.")
        self._spin(card, "Connections per file", "multipart_connections", 1, 32)

    # --------------------------------------------------------------- network
    def _build_network(self) -> None:
        card = self._card("Proxy", "HTTP, SOCKS5, or whatever the system already uses.")
        proxy = self.settings.proxy
        proxy_switch = ToggleSwitch(proxy.enabled)
        proxy_switch.set_theme(self.theme)

        def proxy_enabled(value: bool) -> None:
            proxy.enabled = value
            self.settings_store.save()

        proxy_switch.toggled.connect(proxy_enabled)
        self._row(card, "Use proxy", proxy_switch, "Routes downloads through the proxy.")

        kind = QComboBox()
        kind.addItem("HTTP", "http")
        kind.addItem("SOCKS5", "socks5")
        kind.addItem("System proxy (VPN / Windows)", "system")
        kind.setCurrentIndex(max(0, kind.findData(proxy.kind)))

        manual: list[QWidget] = []

        def kind_changed(_i: int) -> None:
            picked = kind.currentData() or "http"
            self._set_proxy("kind", picked)
            for widget in manual:
                widget.setEnabled(picked != "system")

        kind.currentIndexChanged.connect(kind_changed)
        self._row(card, "Type", kind,
                  "“System proxy” reuses the address Windows, Telegram or your VPN "
                  "client already reference — nothing to retype.")

        host_row = QWidget()
        host_row.setMinimumWidth(340)
        host_layout = QHBoxLayout(host_row)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(8)
        self.proxy_host = QLineEdit(proxy.host)
        self.proxy_host.editingFinished.connect(
            lambda: self._set_proxy("host", self.proxy_host.text().strip()))
        self.proxy_port = QSpinBox()
        self.proxy_port.setRange(1, 65535)
        self.proxy_port.setValue(proxy.port)
        self.proxy_port.setFixedWidth(90)
        self.proxy_port.valueChanged.connect(lambda v: self._set_proxy("port", v))
        host_layout.addWidget(self.proxy_host, 1)
        host_layout.addWidget(self.proxy_port)
        manual.append(host_row)
        self._row(card, "Host and port", host_row)

        auth_row = QWidget()
        auth_row.setMinimumWidth(400)
        auth_layout = QHBoxLayout(auth_row)
        auth_layout.setContentsMargins(0, 0, 0, 0)
        auth_layout.setSpacing(8)
        self.proxy_user = QLineEdit(proxy.username)
        self.proxy_user.setPlaceholderText("username (optional)")
        self.proxy_user.editingFinished.connect(
            lambda: self._set_proxy("username", self.proxy_user.text().strip()))
        self.proxy_pass = QLineEdit(proxy.password)
        self.proxy_pass.setPlaceholderText("password (optional)")
        self.proxy_pass.setEchoMode(QLineEdit.Password)
        self.proxy_pass.editingFinished.connect(
            lambda: self._set_proxy("password", self.proxy_pass.text()))
        auth_layout.addWidget(self.proxy_user, 1)
        auth_layout.addWidget(self.proxy_pass, 1)
        manual.append(auth_row)
        self._row(card, "Authentication", auth_row)

        for widget in manual:
            widget.setEnabled(not proxy.uses_system)

        test_row = QWidget()
        test_layout = QHBoxLayout(test_row)
        test_layout.setContentsMargins(0, 0, 0, 0)
        test_layout.setSpacing(10)
        self.proxy_status = QLabel("Not tested")
        self.proxy_status.setProperty("role", "small")
        self.proxy_status.setWordWrap(True)
        self.test_btn = QPushButton("Test connection")
        self.test_btn.clicked.connect(self._test_proxy)
        test_layout.addWidget(self.proxy_status, 1)
        test_layout.addWidget(self.test_btn)
        card.body.addWidget(test_row)

    def _set_proxy(self, attr: str, value) -> None:
        setattr(self.settings.proxy, attr, value)
        self.settings_store.save()

    def _test_proxy(self) -> None:
        self.test_btn.setEnabled(False)
        self.proxy_status.setText("Testing proxy…")
        self.proxy_status.setStyleSheet(f"color: {self.theme.muted};")
        proxies = self.settings.proxy_list()
        if proxies is None and self.settings.proxy.uses_system:
            from ..netutil import system_proxy
            proxies = system_proxy()[0]
        if proxies is None:
            proxy_url = f"{'socks5h' if self.settings.proxy.kind == 'socks5' else 'http'}://" \
                        f"{self.settings.proxy.host}:{self.settings.proxy.port}"
            proxies = {"http": proxy_url, "https": proxy_url}
        mode = "proxy" if self.settings.proxy.enabled else "direct connection"

        def worker() -> None:
            try:
                ok, message = test_proxy(proxies if self.settings.proxy.enabled else None)
            except Exception as exc:  # noqa: BLE001 - the button must always come back
                ok, message = False, f"Proxy test failed: {exc}"
            if not self.settings.proxy.enabled:
                message = f"Direct connection · {message}" if ok else message
            try:
                self.proxy_tested.emit(ok, message)
            except RuntimeError:
                pass          # the page was closed while the probe was running

        threading.Thread(target=worker, daemon=True).start()

    def _on_proxy_tested(self, ok: bool, message: str) -> None:
        self.test_btn.setEnabled(True)
        if self.settings.proxy.enabled and self.settings.proxy.kind == "socks5" \
                and not ok and "PySocks" in message:
            message += "  (SOCKS is optional; the app still works without it.)"
        self.proxy_status.setText(message)
        self.proxy_status.setStyleSheet(
            f"color: {self.theme.success if ok else self.theme.danger}; font-size: 11px;")
        log.info("proxy test: %s — %s", "ok" if ok else "failed", message)

    # --------------------------------------------------------------- retries
    def _build_retries(self) -> None:
        card = self._card("Reliability", "What happens when the network blinks.")
        self._spin(card, "Retry attempts", "retry_count", 1, 50)
        self._spin(card, "Retry delay", "retry_delay", 1, 120, suffix="s",
                   hint="Multiplied by the attempt number.")
        self._toggle(card, "Auto resume", "auto_resume",
                     "Continue partial files instead of restarting them.")
        self._toggle(card, "Retry failed downloads on launch", "retry_failed_on_start")

    # ------------------------------------------------------------- behaviour
    def _build_behaviour(self) -> None:
        card = self._card("Behaviour", "How the app behaves around the desktop.")
        self._toggle(card, "Start minimized", "start_minimized")
        self._toggle(card, "Close to tray", "close_to_tray",
                     "Keep queues and schedules running after the window closes.")
        self._toggle(card, "Desktop notifications", "notifications")
        self._toggle(card, "Play a sound when a download finishes", "play_sound",
                     "A short chime plays as soon as a file lands on disk.")
        self._spin(card, "History entries to keep", "history_limit", 50, 5000)

    # ----------------------------------------------------------------- tools
    def _build_tools(self) -> None:
        card = self._card("Tools", "FFmpeg powers merging, audio extraction and integrity checks.")
        holder = QWidget()
        holder.setMinimumWidth(380)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.ffmpeg_edit = QLineEdit(self.settings.ffmpeg_dir)
        self.ffmpeg_edit.setPlaceholderText("Auto-detect")
        locate = QPushButton("Locate")
        locate.clicked.connect(self._locate_ffmpeg)
        row.addWidget(self.ffmpeg_edit, 1)
        row.addWidget(locate)
        self._row(card, "FFmpeg folder", holder)
        self.ffmpeg_status = QLabel("")
        self.ffmpeg_status.setProperty("role", "small")
        card.body.addWidget(self.ffmpeg_status)
        self._update_ffmpeg_status()

    def _locate_ffmpeg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select ffmpeg.exe", "", "FFmpeg (ffmpeg.exe ffmpeg)")
        if path:
            folder = os.path.dirname(path)
            self.ffmpeg_edit.setText(folder)
            self._set("ffmpeg_dir", folder)
            self._update_ffmpeg_status()

    def _update_ffmpeg_status(self) -> None:
        ff = ffmpeg_path(self.settings.ffmpeg_dir)
        probe = ffprobe_path(self.settings.ffmpeg_dir)
        if ff and probe:
            self.ffmpeg_status.setText(f"● {tr('FFmpeg ready')} · {os.path.dirname(ff)}")
            self.ffmpeg_status.setStyleSheet(f"color: {self.theme.success}; font-size: 11px;")
        elif ff:
            self.ffmpeg_status.setText("● " + tr("FFmpeg found, ffprobe missing — integrity checks disabled."))
            self.ffmpeg_status.setStyleSheet(f"color: {self.theme.warning}; font-size: 11px;")
        else:
            self.ffmpeg_status.setText("● " + tr("FFmpeg not found — merging and verification unavailable."))
            self.ffmpeg_status.setStyleSheet(f"color: {self.theme.danger}; font-size: 11px;")

    # ---------------------------------------------------------------- common
    def _set(self, attr: str, value) -> None:
        setattr(self.settings, attr, value)
        self.settings_store.save()

    def retranslate(self) -> None:
        apply_tree(self)

    def refresh_theme(self, theme: Theme) -> None:
        super().refresh_theme(theme)
        self._update_ffmpeg_status()
        self._refresh_runtime_status()
        for preview in getattr(self, "theme_previews", []):
            t = preview.theme_data
            selected = t.key == self.settings.theme
            preview.setStyleSheet(
                f"QFrame#Card {{ background: {t.sidebar}; border: 2px solid "
                f"{t.accent if selected else t.border}; border-radius: 14px; }}"
            )
