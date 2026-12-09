"""Modal dialogs: add download, playlist picker, queue editor, schedule."""
from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from PySide6 import QtCore
from PySide6.QtCore import QDateTime, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateTimeEdit, QDialog, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout,
    QWidget,
)

from ..engines import (
    AUDIO_LANGUAGES, SUBTITLE_LANGUAGES, audio_only_site, normalize_language,
    probe_media, probe_url,
)
from ..engines.spotify import (
    SpotifyError, collection as spotify_collection, first_match as spotify_match,
    is_spotify, playlist_entries as spotify_rows, query_for, search_url,
)
from ..engines.ytdlp_engine import MediaOptions, playlist_entries, probe_playlist
from ..i18n import apply_tree
from ..models import (
    DownloadQueue, Schedule, Task, human_size, safe_name,
)
from ..settings import SettingsStore
from ..store import StateStore
from ..themes import Theme
from .icons import icon
from .widgets import Card, GradientProgress, ToggleSwitch, divider, label


def _field(holder: QWidget, title: str, widget: QWidget, hint: str = "") -> QWidget:
    box = QWidget(holder)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    caption = QLabel(title)
    caption.setProperty("role", "small")
    layout.addWidget(caption)
    layout.addWidget(widget)
    if hint:
        note = QLabel(hint)
        note.setProperty("role", "small")
        note.setWordWrap(True)
        layout.addWidget(note)
    return box


class BaseDialog(QDialog):
    def __init__(self, parent: Optional[QWidget], title: str, width: int = 560) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(22, 20, 22, 18)
        self.root.setSpacing(14)


class QualityChoiceDialog(BaseDialog):
    """Shown when the chosen height does not exist on the video.

    Lists the heights the site actually offers and returns the pick in
    ``self.quality`` so the manager can re-queue the parked task.
    """

    def __init__(self, parent: Optional[QWidget], theme: Theme, media_title: str,
                 requested: int, heights: List[int]) -> None:
        super().__init__(parent, "Pick a quality", 460)
        self.theme = theme
        self.quality = 0
        options = [int(h) for h in heights if h] or []

        heading = QLabel("That quality is not available")
        heading.setProperty("role", "h1")
        self.root.addWidget(heading)

        body = QLabel(
            f"“{int(requested)}p” is not offered for this video. "
            f"cbnLoad found these instead — pick the one you want:"
        )
        body.setProperty("role", "muted")
        body.setWordWrap(True)
        self.root.addWidget(body)

        if media_title:
            card = Card(padding=12, object_name="CardFlat")
            title = QLabel(media_title)
            title.setProperty("role", "card-title")
            title.setWordWrap(True)
            card.body.addWidget(title)
            self.root.addWidget(card)

        self.picker = QComboBox()
        for height in options:
            self.picker.addItem(f"{height}p", height)
        nearest = min(options, key=lambda h: (abs(h - int(requested or 0)), h)) if options else 0
        index = self.picker.findData(nearest)
        if index >= 0:
            self.picker.setCurrentIndex(index)
        self.root.addWidget(_field(self, "Available quality", self.picker))

        hint = QLabel("You can change the default in Settings → Downloads: "
                      "always take the closest quality, or always ask.")
        hint.setProperty("role", "small")
        hint.setWordWrap(True)
        self.root.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        download = QPushButton("Download")
        download.setProperty("variant", "accent")
        download.clicked.connect(self._accept)
        download.setEnabled(bool(options))
        buttons.addWidget(cancel)
        buttons.addWidget(download)
        self.root.addLayout(buttons)

    def _accept(self) -> None:
        self.quality = int(self.picker.currentData() or 0)
        self.accept()


# --------------------------------------------------------------------- add
class AddDownloadDialog(BaseDialog):
    """Collects a URL plus its destination route."""

    MODES = [("Auto", "auto"), ("Video", "video"), ("Audio only", "audio"), ("File", "file")]

    preview_ready = Signal(str, str)
    preview_failed = Signal(str)
    preview_finished = Signal()
    thumb_ready = Signal(object)

    def __init__(self, store: StateStore, settings: SettingsStore, theme: Theme,
                 parent: Optional[QWidget] = None, default_queue: str = "") -> None:
        super().__init__(parent, "New download", 620)
        self.store = store
        self.settings_store = settings
        self.theme = theme
        self._probe_thread: Optional[threading.Thread] = None
        self._playlist: List[Dict[str, Any]] = []
        self._playlist_dialog: Optional[PlaylistDialog] = None
        # Spotify links are read here first; the answer is reused on accept so
        # one click on “Preview” does not turn into two page reads.
        self._spotify_data: Optional[Dict[str, Any]] = None
        self._spotify_url = ""
        self._spotify_resolved: Dict[str, Any] = {}
        self.created: List[Task] = []
        self.schedule: Optional[Schedule] = None

        heading = QLabel("What are we grabbing?")
        heading.setProperty("role", "h1")
        self.root.addWidget(heading)
        sub = QLabel("Paste a video, playlist or direct file link. cbnLoad picks the right engine.")
        sub.setProperty("role", "muted")
        self.root.addWidget(sub)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://…")
        self.url_edit.setClearButtonEnabled(True)
        self.root.addWidget(self.url_edit)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        self.mode_buttons: List[QPushButton] = []
        for text, key in self.MODES:
            btn = QPushButton(text)
            btn.setProperty("variant", "chip")
            btn.setCheckable(True)
            btn.setChecked(key == "auto")
            btn.clicked.connect(lambda _=False, k=key: self._set_mode(k))
            chip_row.addWidget(btn)
            self.mode_buttons.append(btn)
        chip_row.addStretch(1)
        self.preview_btn = QPushButton("Preview info")
        self.preview_btn.clicked.connect(self._fetch_info)
        chip_row.addWidget(self.preview_btn)
        self.root.addLayout(chip_row)

        self.info_card = Card(padding=12, object_name="CardFlat")
        info_layout = QVBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 0)
        self.info_title = QLabel("No preview yet")
        self.info_title.setProperty("role", "card-title")
        self.info_meta = QLabel("Preview shows the real title, quality and size before you commit.")
        self.info_meta.setProperty("role", "muted")
        self.info_meta.setWordWrap(True)
        info_layout.addWidget(self.info_title)
        info_layout.addWidget(self.info_meta)
        self.info_bar = GradientProgress(6)
        self.info_bar.hide()
        info_layout.addWidget(self.info_bar)
        self.info_card.body.addLayout(info_layout)
        self.root.addWidget(self.info_card)
        self.info_thumb = QLabel()
        self.info_thumb.setFixedSize(148, 84)
        self.info_thumb.setStyleSheet("border-radius: 9px; border: 1px solid palette(mid);")
        self.info_thumb.hide()
        self.root.addWidget(self.info_thumb)
        self.thumb_ready.connect(self._apply_thumb)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        self.queue_combo = QComboBox()
        self._fill_queues(default_queue)
        self.quality_combo = QComboBox()
        for q in (2160, 1440, 1080, 720, 480, 360, 240):
            self.quality_combo.addItem(f"{q}p", q)
        default_quality = int(settings.settings.default_quality or 1080)
        for index in range(self.quality_combo.count()):
            if self.quality_combo.itemData(index) == default_quality:
                self.quality_combo.setCurrentIndex(index)
                break
        else:
            self.quality_combo.setCurrentIndex(2)
        self.folder_edit = QLineEdit(str(settings.settings.download_dir))
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(6)
        folder_layout.addWidget(self.folder_edit, 1)
        folder_layout.addWidget(browse)

        self.subtitles_combo = QComboBox()
        for caption, code in SUBTITLE_LANGUAGES:
            self.subtitles_combo.addItem(caption, code)
        current = normalize_language(settings.settings.subtitles, "off")
        self.subtitles_combo.setCurrentIndex(max(0, self.subtitles_combo.findData(current)))

        self.audio_combo = QComboBox()
        for caption, code in AUDIO_LANGUAGES:
            self.audio_combo.addItem(caption, code)
        self.audio_combo.setCurrentIndex(max(0, self.audio_combo.findData(
            (settings.settings.audio_language or "original").lower())))
        self.audio_combo.setToolTip(
            "Original keeps the recording language; other choices fetch that dub.")

        grid.addWidget(_field(self, "Queue", self.queue_combo), 0, 0)
        grid.addWidget(_field(self, "Max quality", self.quality_combo), 0, 1)
        grid.addWidget(_field(self, "Save to", folder_row), 1, 0, 1, 2)
        grid.addWidget(_field(self, "Subtitles", self.subtitles_combo), 2, 0)
        grid.addWidget(_field(self, "Audio language", self.audio_combo), 2, 1)
        self.root.addLayout(grid)

        self.save_desc = QCheckBox("Save video description (.txt)")
        self.save_desc.setChecked(settings.settings.save_description)
        self.save_meta = QCheckBox("Save metadata (.json)")
        self.save_meta.setChecked(settings.settings.save_metadata)
        flags = QHBoxLayout()
        flags.addWidget(self.save_desc)
        flags.addWidget(self.save_meta)
        flags.addStretch(1)
        self.root.addLayout(flags)

        self.root.addWidget(divider())

        action_row = QHBoxLayout()
        action_row.setSpacing(6)
        self.action_buttons: List[QPushButton] = []
        for text, key in (("Download now", "now"), ("Add to queue", "queue"), ("Schedule", "schedule")):
            btn = QPushButton(text)
            btn.setProperty("variant", "chip")
            btn.setCheckable(True)
            btn.setChecked(key == "queue")
            btn.clicked.connect(lambda _=False, k=key: self._set_action(k))
            action_row.addWidget(btn)
            self.action_buttons.append(btn)
        action_row.addStretch(1)
        self.root.addLayout(action_row)
        self.action = "queue"

        self.schedule_row = QWidget()
        sched_layout = QHBoxLayout(self.schedule_row)
        sched_layout.setContentsMargins(0, 0, 0, 0)
        sched_layout.setSpacing(8)
        self.when_edit = QDateTimeEdit()
        self.when_edit.setCalendarPopup(True)
        self.when_edit.setDisplayFormat("yyyy-MM-dd  HH:mm")
        self.when_edit.setDateTime(QDateTime.currentDateTime().addSecs(3600))
        self.repeat_combo = QComboBox()
        self.repeat_combo.addItem("Once", "once")
        self.repeat_combo.addItem("Daily", "daily")
        self.repeat_combo.addItem("Weekdays", "weekdays")
        sched_layout.addWidget(self.when_edit, 1)
        sched_layout.addWidget(self.repeat_combo)
        self.schedule_row.hide()
        self.root.addWidget(self.schedule_row)

        footer = QHBoxLayout()
        self.playlist_btn = QPushButton("Pick from playlist…")
        self.playlist_btn.setProperty("variant", "ghost")
        self.playlist_btn.clicked.connect(self._open_playlist)
        footer.addWidget(self.playlist_btn)
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(self.reject)
        self.confirm = QPushButton("Start download")
        self.confirm.setProperty("variant", "accent")
        self.confirm.clicked.connect(self._accept)
        footer.addWidget(cancel)
        footer.addWidget(self.confirm)
        self.root.addLayout(footer)

        self.error_label = QLabel("")
        self.error_label.setProperty("role", "error")
        self.error_label.hide()
        self.root.addWidget(self.error_label)

        self.preview_ready.connect(self._apply_info)
        self.preview_failed.connect(self._apply_error)
        self.preview_finished.connect(self._preview_done)
        self.url_edit.returnPressed.connect(self._accept)
        apply_tree(self)

    # ------------------------------------------------------------- helpers
    def _fill_queues(self, selected: str = "") -> None:
        self.queue_combo.clear()
        for queue in self.store.queues:
            self.queue_combo.addItem(queue.name, queue.id)
        if selected:
            index = self.queue_combo.findData(selected)
            if index >= 0:
                self.queue_combo.setCurrentIndex(index)

    def _set_mode(self, key: str) -> None:
        self.mode = key
        for btn, (_, k) in zip(self.mode_buttons, self.MODES):
            btn.setChecked(k == key)
        self.quality_combo.setEnabled(key != "file")

    def _set_action(self, key: str) -> None:
        self.action = key
        for btn, k in zip(self.action_buttons, ("now", "queue", "schedule")):
            btn.setChecked(k == key)
        self.schedule_row.setVisible(key == "schedule")
        self.confirm.setText({
            "now": "Download now", "queue": "Add to queue", "schedule": "Save schedule",
        }[key])

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Download folder", self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    # ------------------------------------------------------------- preview
    def _fetch_info(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            self._show_error("Paste a link first.")
            return
        self.error_label.hide()
        self.preview_btn.setEnabled(False)
        self.info_title.setText("Reading the page…")
        self.info_meta.setText("Talking to the site extractor.")
        self.info_bar.set_indeterminate(True)
        self.info_bar.show()
        settings = self.settings_store.settings
        media = MediaOptions.from_settings(settings)

        if is_spotify(url):
            self._fetch_spotify(url, settings)
            return

        def worker() -> None:
            try:
                probe = probe_url(url, settings.proxy_list(), timeout=20)
                if self.mode == "file" or (self.mode == "auto" and not probe.is_media
                                           and not probe.content_type.startswith("text/")):
                    text = (f"{probe.content_type or 'binary'} · {human_size(probe.total)} · "
                            f"{'range' if probe.ranges else 'no range'}")
                    self.preview_ready.emit(probe.filename, text)
                    return
                info = probe_media(url, settings.proxy_list(),
                                   settings.ffmpeg_dir, media=media)
                thumb = info.get("thumbnail") or ""
                if thumb:
                    self._load_thumbnail(thumb)
                size = info.get("filesize") or info.get("filesize_approx") or 0
                bits = [info.get("uploader") or info.get("channel") or "",
                        f"{int(info.get('duration') or 0) // 60}:{int(info.get('duration') or 0) % 60:02d}",
                        human_size(size) if size else "size unknown",
                        f"{len(info.get('formats') or [])} formats"]
                self.preview_ready.emit(info.get("title") or "Untitled",
                                        " · ".join(b for b in bits if b))
            except Exception as exc:  # noqa: BLE001
                self.preview_failed.emit(f"Preview failed: {exc}")
            finally:
                self.preview_finished.emit()

        self._probe_thread = threading.Thread(target=worker, daemon=True)
        self._probe_thread.start()

    def _load_thumbnail(self, url: str) -> None:
        def worker() -> None:
            try:
                import requests
                from ..netutil import USER_AGENT
                resp = requests.get(url, timeout=12, headers={"User-Agent": USER_AGENT})
                if resp.status_code == 200 and resp.content:
                    image = QImage()
                    if image.loadFromData(resp.content):
                        self.thumb_ready.emit(image)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    @QtCore.Slot(object)  # type: ignore[name-defined]
    def _apply_thumb(self, image) -> None:
        pixmap = QPixmap.fromImage(image).scaled(
            148, 84, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self.info_thumb.setPixmap(pixmap)
        self.info_thumb.show()

    @QtCore.Slot(str, str)  # type: ignore[name-defined]
    def _apply_info(self, title: str, meta: str) -> None:
        self.info_title.setText(title)
        self.info_meta.setText(meta)
        self.info_bar.set_indeterminate(False)
        self.info_bar.set_value(100)

    @QtCore.Slot(str)  # type: ignore[name-defined]
    def _apply_error(self, message: str) -> None:
        self.info_title.setText("Preview unavailable")
        self.info_meta.setText(message)
        self.info_bar.set_indeterminate(False)
        self.info_bar.hide()
        self.error_label.setText(message)
        self.error_label.show()

    @QtCore.Slot()  # type: ignore[name-defined]
    def _preview_done(self) -> None:
        self.preview_btn.setEnabled(True)

    # -------------------------------------------------------------- spotify
    def _fetch_spotify(self, url: str, settings) -> None:
        """Read a Spotify link: name, songs and a real match for a single one."""
        limit = max(1, int(getattr(settings, "max_playlist_items", 500) or 500))

        def worker() -> None:
            try:
                data = spotify_collection(url, settings.proxy_list(), limit=limit)
                tracks = data.get("tracks") or []
                cover = data.get("cover") or next(
                    (t.get("cover") for t in tracks if t.get("cover")), "")
                if cover:
                    self._load_thumbnail(cover)
                if len(tracks) == 1:
                    found = spotify_match(tracks[0], settings.proxy_list())
                    match = found or {}
                    seconds = int(match.get("duration") or tracks[0].get("duration") or 0)
                    bits = ["Spotify · audio", tracks[0].get("artists") or "",
                            f"{seconds // 60}:{seconds % 60:02d}" if seconds else ""]
                    title = match.get("title") or query_for(tracks[0])
                    self._spotify_data, self._spotify_url = data, url
                    self._spotify_resolved = match
                    self.preview_ready.emit(title, " · ".join(b for b in bits if b))
                else:
                    total = sum(float(t.get("duration") or 0) for t in tracks)
                    bits = ["Spotify · audio", f"{len(tracks)} songs",
                            f"{int(total) // 60} min"]
                    self._spotify_data, self._spotify_url = data, url
                    self.preview_ready.emit(str(data.get("name") or "Spotify"),
                                            " · ".join(bits))
            except SpotifyError as exc:
                self.preview_failed.emit(str(exc))
            except Exception as exc:  # noqa: BLE001
                self.preview_failed.emit(f"Could not read this Spotify link: {exc}")
            finally:
                self.preview_finished.emit()

        threading.Thread(target=worker, daemon=True).start()

    def _accept_spotify(self, url: str, queue_id: str, quality: int,
                        folder_root: str) -> None:
        """Queue one task per song. Spotify sound never leaves the DRM, so
        each song is fetched from its YouTube match instead."""
        settings = self.settings_store.settings
        limit = max(1, int(getattr(settings, "max_playlist_items", 500) or 500))
        data = self._spotify_data if self._spotify_url == url else None
        if data is None:
            try:
                data = spotify_collection(url, settings.proxy_list(), limit=limit)
            except SpotifyError as exc:
                self._show_error(str(exc))
                return
            except Exception as exc:  # noqa: BLE001
                self._show_error(f"Could not read this Spotify link: {exc}")
                return
        tracks = data.get("tracks") or []
        if not tracks:
            self._show_error("This Spotify link holds no songs.")
            return
        multi = len(tracks) > 1
        label = ""
        if multi:
            label = safe_name(data.get("name") or "Spotify", "Spotify")
            base = os.path.join(str(settings.ensure_download_dir()), "Playlists")
            if getattr(settings, "playlist_folder", True):
                folder = os.path.join(base, label)
            else:
                folder, label = base, ""
        else:
            folder = os.path.join(folder_root, "Audio")

        def task_url(track: Dict[str, Any]) -> str:
            if not multi:
                found = (self._spotify_resolved.get("url")
                         if self._spotify_url == url else "")
                if found:
                    return str(found)
            return search_url(track)

        if self.action == "schedule":
            if multi:
                self._show_error(
                    "A schedule takes one file. Add this Spotify playlist now, "
                    "or schedule a single track.")
                return
            when = self.when_edit.dateTime().toPython()
            if when <= datetime.now():
                self._show_error("Pick a time in the future.")
                return
            track = tracks[0]
            payload = {
                "url": task_url(track), "title": query_for(track), "kind": "audio",
                "queue_id": queue_id, "folder": folder, "quality": int(quality),
                "audio_only": True, "subtitles": "off",
                "audio_language": "original",
                "save_description": self.save_desc.isChecked(),
                "save_metadata": self.save_meta.isChecked(),
            }
            self.schedule = Schedule(
                name=safe_name("Spotify", "Spotify")[:60],
                at=when.isoformat(timespec="minutes"), queue_id=queue_id,
                task=payload, repeat=self.repeat_combo.currentData() or "once",
                next_run=when.timestamp(),
            )
            self.accept()
            return

        for index, track in enumerate(tracks, start=1):
            self.created.append(Task(
                url=task_url(track),
                title=query_for(track) or f"Track {index}",
                kind="audio", queue_id=queue_id, folder=folder,
                quality=int(quality), audio_only=True,
                subtitles="off", audio_language="original",
                save_description=self.save_desc.isChecked(),
                save_metadata=self.save_meta.isChecked(),
                immediate=(self.action == "now"),
                filename="%(title)s.%(ext)s" if not multi else "",
                playlist=label, index=index if multi else 0,
                uploader=str(track.get("artists") or ""),
                duration=float(track.get("duration") or 0),
                thumbnail=str(track.get("cover") or ""),
            ))
        self.accept()

    # ------------------------------------------------------------ playlist
    def _open_playlist(self) -> None:
        dialog = PlaylistDialog(self.store, self.settings_store, self.theme,
                                self.url_edit.text().strip(), self)
        if dialog.exec() == QDialog.Accepted:
            self.created.extend(dialog.selected_tasks)
            self.accept()

    # -------------------------------------------------------------- accept
    def _accept(self) -> None:
        url = self.url_edit.text().strip()
        if not url or not url.lower().startswith(("http://", "https://", "spotify:")):
            self._show_error("Enter a valid http(s) link.")
            return
        queue_id = self.queue_combo.currentData() or "default"
        mode = getattr(self, "mode", "auto")
        quality = self.quality_combo.currentData() or self.settings_store.settings.default_quality
        folder_root = self.folder_edit.text().strip() or self.settings_store.settings.download_dir
        target = self._folder_for(mode, folder_root)
        # A music site has no video stream to choose from, so the audio route is
        # the only one that lands on a file.
        audio_only = mode == "audio" or audio_only_site(url)
        if is_spotify(url):
            self._accept_spotify(url, queue_id, int(quality), folder_root)
            return
        if mode == "file" and self.action == "schedule":
            kind = "file"
        elif mode == "file":
            kind = "file"
        elif mode == "audio":
            kind = "audio"
        elif mode == "video":
            kind = "video"
        else:
            kind = "auto"

        if self.action == "schedule":
            when = self.when_edit.dateTime().toPython()
            if when <= datetime.now():
                self._show_error("Pick a time in the future.")
                return
            payload = {
                "url": url, "title": url, "kind": kind, "queue_id": queue_id,
                "folder": target, "quality": quality, "audio_only": audio_only,
                "subtitles": self.subtitles_combo.currentData() or "off",
                "audio_language": self.audio_combo.currentData() or "original",
                "save_description": self.save_desc.isChecked(),
                "save_metadata": self.save_meta.isChecked(),
            }
            self.schedule = Schedule(
                name=safe_name(urlparse_host(url) or url, "Scheduled")[:60],
                at=when.isoformat(timespec="minutes"),
                queue_id=queue_id,
                task=payload,
                repeat=self.repeat_combo.currentData() or "once",
                next_run=when.timestamp(),
            )
            self.accept()
            return

        task = Task(
            url=url, title=url, kind=kind, queue_id=queue_id, folder=target,
            quality=int(quality), audio_only=audio_only,
            subtitles=self.subtitles_combo.currentData() or "off",
            audio_language=self.audio_combo.currentData() or "original",
            save_description=self.save_desc.isChecked(),
            save_metadata=self.save_meta.isChecked(),
            immediate=(self.action == "now"),
            filename="%(title)s.%(ext)s" if kind != "file" else "",
        )
        self.created.append(task)
        self.accept()

    def _folder_for(self, mode: str, root: str) -> str:
        if mode == "audio":
            return os.path.join(root, "Audio")
        if mode == "file":
            return os.path.join(root, "Files")
        return os.path.join(root, "Video")


def urlparse_host(url: str) -> str:
    from urllib.parse import urlparse
    try:
        return urlparse(url).hostname or ""
    except Exception:
        return ""


# --------------------------------------------------------------- playlist
class PlaylistDialog(BaseDialog):
    entries_loaded = Signal(object, str)
    load_failed = Signal(str)
    thumb_row_ready = Signal(int, object)

    def __init__(self, store: StateStore, settings: SettingsStore, theme: Theme,
                 url: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, "Playlist picker", 680)
        self.store = store
        self.settings_store = settings
        self.url = url
        self.selected_tasks: List[Task] = []
        self._entries: List[Dict[str, Any]] = []
        self._collection = "Playlist"

        heading = QLabel("Choose videos")
        heading.setProperty("role", "h1")
        self.root.addWidget(heading)
        self.url_edit = QLineEdit(url)
        self.url_edit.setPlaceholderText("Playlist or channel URL")
        self.root.addWidget(self.url_edit)
        self.load_btn = QPushButton("Load playlist")
        self.load_btn.setProperty("variant", "accent")
        self.load_btn.clicked.connect(self._load)
        self.root.addWidget(self.load_btn)
        self.status = QLabel("Nothing loaded yet.")
        self.status.setProperty("role", "muted")
        self.root.addWidget(self.status)
        self.bar = GradientProgress(6)
        self.bar.hide()
        self.root.addWidget(self.bar)

        self.list = QListWidget()
        self.list.setMinimumHeight(300)
        self.list.setIconSize(QSize(96, 54))
        self.list.setSpacing(2)
        self.root.addWidget(self.list)
        self.entries_loaded.connect(self._apply_entries)
        self.load_failed.connect(self._apply_error)
        self.thumb_row_ready.connect(self._apply_row_thumb)

        row = QHBoxLayout()
        self.select_all = QCheckBox("Select all")
        self.select_all.toggled.connect(self._toggle_all)
        row.addWidget(self.select_all)
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(self.reject)
        self.add_btn = QPushButton("Add selected")
        self.add_btn.setProperty("variant", "accent")
        self.add_btn.clicked.connect(self._accept)
        row.addWidget(cancel)
        row.addWidget(self.add_btn)
        self.root.addLayout(row)
        apply_tree(self)

    def _load(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            return
        self.load_btn.setEnabled(False)
        self.status.setText("Reading the collection…")
        self.bar.set_indeterminate(True)
        self.bar.show()
        settings = self.settings_store.settings

        limit = max(1, int(getattr(settings, "max_playlist_items", 500) or 500))

        def worker() -> None:
            try:
                if is_spotify(url):
                    data = spotify_collection(url, settings.proxy_list(), limit=limit)
                    self.entries_loaded.emit(spotify_rows(data),
                                             str(data.get("name") or "Spotify"))
                    return
                info = probe_playlist(url, settings.proxy_list(), settings.ffmpeg_dir,
                                      limit=limit,
                                      media=MediaOptions.from_settings(settings))
                entries = playlist_entries(info)
                if not entries:
                    raise RuntimeError("No downloadable videos were found in this collection.")
                if audio_only_site(url):
                    for row in entries:
                        row["audio_only"] = True
                self.entries_loaded.emit(entries, info.get("title") or "Playlist")
            except Exception as exc:  # noqa: BLE001
                self.load_failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    @QtCore.Slot(object, str)  # type: ignore[name-defined]
    def _apply_entries(self, entries: List[Dict[str, Any]], name: str) -> None:
        self._entries = entries
        self._collection = name or "Playlist"
        self.list.clear()
        for entry in entries:
            duration = int(entry.get("duration") or 0)
            clock = f"{duration // 60}:{duration % 60:02d}" if duration else ""
            label = f"{entry['index']:02d}   {entry['title']}"
            if clock:
                label += f"   ·   {clock}"
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setSizeHint(QSize(0, 60))
            item.setData(Qt.UserRole, entry)
            self.list.addItem(item)
        self.status.setText(f"{len(entries)} videos in “{name}”.")
        self.bar.set_indeterminate(False)
        self.bar.set_value(100)
        self.load_btn.setEnabled(True)
        self.select_all.setChecked(True)
        threading.Thread(target=self._fetch_thumbnails, args=(entries,), daemon=True).start()

    def _fetch_thumbnails(self, entries: List[Dict[str, Any]]) -> None:
        """Pull each entry's poster so the list is recognisable at a glance."""
        from ..netutil import USER_AGENT
        try:
            import requests
        except Exception:
            return
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})
        for row, entry in enumerate(entries):
            url = entry.get("thumbnail") or ""
            if not url:
                continue
            try:
                resp = session.get(url, timeout=12)
                if resp.status_code != 200 or not resp.content:
                    continue
                image = QImage()
                if image.loadFromData(resp.content):
                    self.thumb_row_ready.emit(row, image)
            except Exception:
                continue

    @QtCore.Slot(int, object)  # type: ignore[name-defined]
    def _apply_row_thumb(self, row: int, image) -> None:
        if row < 0 or row >= self.list.count():
            return
        pixmap = QPixmap.fromImage(image).scaled(
            96, 54, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self.list.item(row).setIcon(QIcon(pixmap))

    @QtCore.Slot(str)  # type: ignore[name-defined]
    def _apply_error(self, message: str) -> None:
        self.status.setText(f"Could not read the collection: {message}")
        self.bar.set_indeterminate(False)
        self.bar.hide()
        self.load_btn.setEnabled(True)

    def _toggle_all(self, checked: bool) -> None:
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def _accept(self) -> None:
        settings = self.settings_store.settings
        named = safe_name(self._collection, "Playlist")
        base = os.path.join(str(settings.ensure_download_dir()), "Playlists")
        # Each playlist lives in a folder carrying its own name.
        if getattr(settings, "playlist_folder", True):
            root = os.path.join(base, named)
            label = named
        else:
            root = base
            label = ""
        checked = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                   if self.list.item(i).checkState() == Qt.Checked]
        if not checked:
            self.status.setText("Select at least one video.")
            return
        for entry in checked:
            self.selected_tasks.append(Task(
                url=entry["url"], title=entry["title"], kind="playlist_item",
                queue_id=self.store.queues[0].id, folder=root,
                quality=settings.default_quality,
                save_description=settings.save_description,
                save_metadata=settings.save_metadata,
                subtitles=normalize_language(settings.subtitles, "off"),
                audio_language=settings.audio_language or "original",
                playlist=label, index=entry["index"],
                audio_only=bool(entry.get("audio_only")),
                uploader=entry.get("uploader", ""), duration=entry.get("duration", 0),
                thumbnail=entry.get("thumbnail", ""),
            ))
        self.accept()


# ------------------------------------------------------------------ queue
class QueueDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], queue: Optional[DownloadQueue] = None) -> None:
        super().__init__(parent, "Queue", 460)
        self.queue = queue
        heading = QLabel("Edit queue" if queue else "New queue")
        heading.setProperty("role", "h1")
        self.root.addWidget(heading)

        self.name_edit = QLineEdit(queue.name if queue else "")
        self.name_edit.setPlaceholderText("e.g. YouTube Queue")
        self.root.addWidget(_field(self, "Name", self.name_edit))

        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 12)
        self.concurrency.setValue(queue.max_concurrent if queue else 3)
        self.priority = QSpinBox()
        self.priority.setRange(1, 10)
        self.priority.setValue(queue.priority if queue else 5)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(_field(self, "Simultaneous downloads", self.concurrency))
        row.addWidget(_field(self, "Priority (10 = first)", self.priority))
        self.root.addLayout(row)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save queue")
        save.setProperty("variant", "accent")
        save.clicked.connect(self._accept)
        footer.addWidget(cancel)
        footer.addWidget(save)
        self.root.addLayout(footer)
        apply_tree(self)

    def _accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.name_edit.setFocus()
            return
        if self.queue is None:
            self.queue = DownloadQueue(name=name)
        self.queue.name = name
        self.queue.max_concurrent = self.concurrency.value()
        self.queue.priority = self.priority.value()
        self.accept()


# --------------------------------------------------------------- schedule
class ScheduleDialog(BaseDialog):
    def __init__(self, store: StateStore, settings: SettingsStore,
                 parent: Optional[QWidget], schedule: Optional[Schedule] = None) -> None:
        super().__init__(parent, "Schedule", 560)
        self.store = store
        self.settings_store = settings
        self.schedule = schedule

        heading = QLabel("Edit schedule" if schedule else "Schedule a download")
        heading.setProperty("role", "h1")
        self.root.addWidget(heading)

        self.name_edit = QLineEdit(schedule.name if schedule else "")
        self.name_edit.setPlaceholderText("Night batch")
        self.url_edit = QLineEdit(schedule.task.get("url", "") if schedule else "")
        self.url_edit.setPlaceholderText("https://…")
        self.queue_combo = QComboBox()
        for queue in store.queues:
            self.queue_combo.addItem(queue.name, queue.id)
        if schedule:
            index = self.queue_combo.findData(schedule.queue_id)
            if index >= 0:
                self.queue_combo.setCurrentIndex(index)

        self.when_edit = QDateTimeEdit()
        self.when_edit.setCalendarPopup(True)
        self.when_edit.setDisplayFormat("yyyy-MM-dd  HH:mm")
        if schedule and schedule.next_run:
            self.when_edit.setDateTime(QDateTime.fromSecsSinceEpoch(int(schedule.next_run)))
        else:
            self.when_edit.setDateTime(QDateTime.currentDateTime().addSecs(3600))

        self.repeat_combo = QComboBox()
        for text, key in (("Once", "once"), ("Daily", "daily"), ("Weekdays", "weekdays")):
            self.repeat_combo.addItem(text, key)
        if schedule:
            idx = self.repeat_combo.findData(schedule.repeat)
            if idx >= 0:
                self.repeat_combo.setCurrentIndex(idx)

        self.root.addWidget(_field(self, "Name", self.name_edit))
        self.root.addWidget(_field(self, "URL", self.url_edit))
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(_field(self, "Start at", self.when_edit), 1)
        row.addWidget(_field(self, "Repeat", self.repeat_combo))
        self.root.addLayout(row)
        self.root.addWidget(_field(self, "Queue", self.queue_combo))

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save schedule")
        save.setProperty("variant", "accent")
        save.clicked.connect(self._accept)
        footer.addWidget(cancel)
        footer.addWidget(save)
        self.root.addLayout(footer)
        apply_tree(self)

    def _accept(self) -> None:
        url = self.url_edit.text().strip()
        if not url.lower().startswith("http"):
            self.url_edit.setFocus()
            return
        when = self.when_edit.dateTime().toPython()
        if self.schedule is None:
            self.schedule = Schedule(name=self.name_edit.text().strip() or "Scheduled download")
        self.schedule.name = self.name_edit.text().strip() or "Scheduled download"
        self.schedule.at = when.isoformat(timespec="minutes")
        self.schedule.next_run = when.timestamp()
        self.schedule.queue_id = self.queue_combo.currentData() or "default"
        self.schedule.repeat = self.repeat_combo.currentData() or "once"
        self.schedule.enabled = True
        task = dict(self.schedule.task or {})
        task.update({
            "url": url, "title": url, "kind": "auto",
            "queue_id": self.schedule.queue_id,
            "quality": self.settings_store.settings.default_quality,
        })
        self.schedule.task = task
        self.accept()

