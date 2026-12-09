"""Download coordinator.

Owns the worker threads, applies per-queue concurrency and priority, routes
each task to the correct engine, throttles globally, and reports state
changes through Qt signals so the UI stays in the main thread.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
from typing import Dict, List, Optional

from PySide6.QtCore import QObject, Signal

from .engines import (
    DirectDownloader, MediaOptions, QualityChoiceRequired, YtDlpEngine,
    probe_media, probe_url,
)
from .logger import log
from .models import (
    ANALYZING, CANCELLED, DONE, FAILED, PAUSED, QUEUED, RUNNING, SCHEDULED,
    Task, default_folders, human_size, safe_name,
)
from .netutil import RateLimiter
from .settings import SettingsStore
from .sound import play_all_done, play_completion
from .store import StateStore
from .tools import ffmpeg_path, ffprobe_path, resolved_dir, verify_media, verify_plain_file


def _looks_like_file(url: str) -> bool:
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    return bool(os.path.splitext(path)[1]) and not path.endswith((".html", ".htm", ".php", ".aspx"))


class DownloadManager(QObject):
    task_updated = Signal(str)
    task_added = Signal(str)
    task_removed = Signal(str)
    queues_changed = Signal()
    schedules_changed = Signal()
    state_changed = Signal()
    log_message = Signal(str)
    notified = Signal(str, str)          # title, body
    overall_speed = Signal(float)
    # task id, available heights, requested height — the UI asks which to use.
    quality_choice_required = Signal(str, object, int)

    def __init__(self, store: StateStore, settings: SettingsStore, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.settings = settings
        self.settings_store = settings
        self._threads: Dict[str, threading.Thread] = {}
        self._cancels: Dict[str, threading.Event] = {}
        self._lock = threading.RLock()
        self._running = True
        self._paused = False
        self._limiter = RateLimiter(0)
        self._apply_speed_limit()
        self._coordinator = threading.Thread(target=self._coordinate, daemon=True, name="coordinator")
        self._coordinator.start()

    # --------------------------------------------------------------- helpers
    def _apply_speed_limit(self) -> None:
        kbps = int(self.settings.settings.speed_limit_kbps or 0)
        self._limiter.configure(kbps * 1024 if kbps > 0 else 0)

    def refresh_speed_limit(self) -> None:
        self._apply_speed_limit()

    def _folders(self) -> Dict[str, str]:
        root = str(self.settings.settings.ensure_download_dir())
        return default_folders(root)

    def _folder_for(self, task: Task) -> str:
        if task.folder:
            os.makedirs(task.folder, exist_ok=True)
            return task.folder
        folders = self._folders()
        key = "audio" if task.audio_only else ("file" if task.kind == "file" else "video")
        if task.playlist:
            key = "playlist" if task.kind != "audio" else "audio"
        target = folders.get(key, folders["video"])
        if task.playlist:
            target = os.path.join(target, safe_name(task.playlist, "Playlist"))
        os.makedirs(target, exist_ok=True)
        task.folder = target
        return target

    def _emit_task(self, task: Task) -> None:
        try:
            self.task_updated.emit(task.id)
        except RuntimeError:
            pass

    def state(self) -> StateStore:
        return self.store

    # ------------------------------------------------------------ mutations
    def add_task(self, task: Task, start: bool = True) -> Task:
        task.status = QUEUED
        self.store.add_task(task)
        self.task_added.emit(task.id)
        self.log_message.emit(f"Added: {task.display_title}")
        log.info("task added %s (%s)", task.id, task.url)
        self.state_changed.emit()
        return task

    def add_tasks(self, tasks: List[Task]) -> None:
        for task in tasks:
            task.status = QUEUED
            self.store.add_task(task)
            self.task_added.emit(task.id)
        self.log_message.emit(f"Added {len(tasks)} item(s) to the queue")
        self.state_changed.emit()

    def remove_task(self, task_id: str, delete_file: bool = False) -> None:
        task = self.store.find_task(task_id)
        if not task:
            return
        if task.status in (RUNNING, QUEUED):
            self.cancel_task(task_id)
        if delete_file and task.output and os.path.isfile(task.output):
            try:
                os.remove(task.output)
            except OSError as exc:
                log.warning("could not delete %s: %s", task.output, exc)
        self.store.remove_task(task_id)
        self.task_removed.emit(task_id)
        self.state_changed.emit()

    def cancel_task(self, task_id: str) -> None:
        cancel = self._cancels.get(task_id)
        if cancel:
            cancel.set()
        task = self.store.find_task(task_id)
        if task and task.status in (QUEUED, SCHEDULED):
            task.status = CANCELLED
            task.speed = 0
            self._emit_task(task)
            self.store.save(force=True)

    def pause_task(self, task_id: str) -> None:
        task = self.store.find_task(task_id)
        if not task:
            return
        cancel = self._cancels.get(task_id)
        if cancel:
            cancel.set()
        if task.status in (QUEUED, RUNNING, "Analyzing"):
            task.status = PAUSED
            task.speed = 0
            self._emit_task(task)
            self.store.save(force=True)

    def resume_task(self, task_id: str) -> None:
        task = self.store.find_task(task_id)
        if not task or task.status not in (PAUSED, FAILED, CANCELLED):
            return
        task.status = QUEUED
        task.error = ""
        self._emit_task(task)
        self.store.save(force=True)
        self.state_changed.emit()

    def set_task_quality(self, task_id: str, quality: int) -> None:
        """Re-queue a task parked by QualityChoiceRequired with a new height."""
        task = self.store.find_task(task_id)
        if not task:
            return
        task.quality = int(quality)
        task.error = ""
        task.status = QUEUED
        self._emit_task(task)
        self.store.save(force=True)
        self.state_changed.emit()

    def retry_failed(self) -> int:
        count = 0
        for task in self.store.tasks:
            if task.status == FAILED:
                task.status = QUEUED
                task.error = ""
                count += 1
                self._emit_task(task)
        if count:
            self.store.save(force=True)
            self.state_changed.emit()
        return count

    def clear_finished(self) -> int:
        removed = self.store.clear_finished()
        self.state_changed.emit()
        return removed

    def pause_all(self) -> None:
        """Stop every download; the coordinator stops handing out new work."""
        self._paused = True
        for task in self.store.tasks:
            if task.status in (RUNNING, ANALYZING):
                self.pause_task(task.id)
        self.store.save(force=True)
        self.state_changed.emit()

    def resume_all(self) -> None:
        """Continue what “Stop all” paused — cancelled tasks stay cancelled."""
        self._paused = False
        for task in self.store.tasks:
            if task.status == PAUSED:
                task.status = QUEUED
                task.error = ""
                self._emit_task(task)
        self.store.save(force=True)
        self.state_changed.emit()

    def is_paused(self) -> bool:
        return self._paused

    def has_pending(self) -> bool:
        """True while any task still waits for, or runs in, the engine."""
        return any(
            task.status in (RUNNING, ANALYZING, QUEUED, SCHEDULED)
            for task in self.store.tasks
        )

    # ----------------------------------------------------------- coordinator
    def _coordinate(self) -> None:
        last_speed_emit = 0.0
        while self._running:
            try:
                self._tick()
                now = time.time()
                if now - last_speed_emit > 1.0:
                    last_speed_emit = now
                    total = sum(
                        t.speed for t in self.store.tasks if t.status == RUNNING
                    )
                    self.overall_speed.emit(total)
            except Exception as exc:  # noqa: BLE001 - coordinator must survive
                log.exception("coordinator error: %s", exc)
            time.sleep(0.6)

    def _tick(self) -> None:
        if self._paused:
            return
        with self._lock:
            active_by_queue: Dict[str, int] = {}
            for task in self.store.tasks:
                if task.status in (RUNNING, "Analyzing"):
                    active_by_queue[task.queue_id] = active_by_queue.get(task.queue_id, 0) + 1

            global_cap = max(1, int(self.settings.settings.concurrent_downloads))
            total_active = sum(active_by_queue.values())
            if total_active >= global_cap:
                return

            # "Download now" items jump the queue and ignore per-queue caps.
            immediate = [t for t in self.store.tasks if t.status == QUEUED and t.immediate]
            immediate.sort(key=lambda t: t.created)
            for task in immediate[: max(0, global_cap - total_active)]:
                self._launch(task)
                total_active += 1
            if total_active >= global_cap:
                return

            queues = sorted(self.store.queues, key=lambda q: (-q.priority, q.created))
            for queue in queues:
                if not queue.enabled or queue.paused:
                    continue
                capacity = max(0, int(queue.max_concurrent) - active_by_queue.get(queue.id, 0))
                if capacity <= 0:
                    continue
                pending = [
                    t for t in self.store.tasks
                    if t.queue_id == queue.id and t.status == QUEUED
                ]
                pending.sort(key=lambda t: t.created)
                for task in pending[:capacity]:
                    if total_active >= global_cap:
                        return
                    self._launch(task)
                    total_active += 1
                    active_by_queue[queue.id] = active_by_queue.get(queue.id, 0) + 1

    def _launch(self, task: Task) -> None:
        cancel = threading.Event()
        self._cancels[task.id] = cancel
        task.status = "Analyzing"
        task.started = time.time()
        task.progress = 0.0
        task.speed = 0.0
        task.error = ""
        self._emit_task(task)
        self.store.save()
        thread = threading.Thread(
            target=self._run_task, args=(task.id, cancel), daemon=True,
            name=f"dl-{task.id}",
        )
        self._threads[task.id] = thread
        thread.start()

    # ------------------------------------------------------------- execution
    def _run_task(self, task_id: str, cancel: threading.Event) -> None:
        task = self.store.find_task(task_id)
        if not task:
            return
        settings = self.settings.settings
        started = time.time()
        try:
            folder = self._folder_for(task)
            task.status = RUNNING
            self._emit_task(task)

            kind = self._resolve_kind(task, cancel)
            task.engine = kind

            if kind == "direct":
                output, checksum = self._run_direct(task, folder, cancel)
            else:
                output, checksum = self._run_media(task, folder, cancel)

            task.output = output
            task.checksum = checksum
            task.status = DONE
            task.progress = 100.0
            task.speed = 0.0
            task.finished = time.time()
            # The real size on disk, never the last progress tick: a merged
            # video+audio job reports the last stream, not the final file.
            if os.path.isfile(output):
                task.total = os.path.getsize(output)
            task.total = task.total or 0
            task.downloaded = task.total
            self.log_message.emit(
                f"Done: {task.display_title} · {human_size(task.total)} · "
                f"{time.time() - started:.0f}s"
            )
            if settings.notifications:
                self.notified.emit("Download complete", task.display_title)
            # One chime per file; a different one when the queue runs dry.
            if bool(getattr(settings, "play_sound", True)):
                if self.has_pending() or self._paused:
                    play_completion(True)
                else:
                    play_all_done(True)
        except QualityChoiceRequired as choice:
            # The site has no stream at the requested height and the user chose
            # “ask first”: park the task and let the UI list the heights.
            task.speed = 0.0
            task.progress = 0.0
            task.status = PAUSED
            task.error = str(choice)
            self.log_message.emit(f"{task.display_title}: {choice} "
                                  f"Available: {', '.join(f'{h}p' for h in choice.heights)}")
            self.quality_choice_required.emit(task.id, list(choice.heights), choice.requested)
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            task.speed = 0.0
            if cancel.is_set():
                task.status = PAUSED
                task.error = "Paused"
            else:
                task.status = FAILED
                task.error = str(exc) or exc.__class__.__name__
                self.log_message.emit(f"Failed: {task.display_title} — {task.error}")
                log.error("task %s failed: %s", task.id, task.error)
                if settings.notifications:
                    self.notified.emit("Download failed", task.display_title)
        finally:
            self._cancels.pop(task_id, None)
            self._threads.pop(task_id, None)
            self._emit_task(task)
            self.store.save(force=True)
            self.state_changed.emit()
            if settings.keep_history:
                self.store.prune_history(max(50, int(settings.history_limit)))

    def _resolve_kind(self, task: Task, cancel: threading.Event) -> str:
        if task.kind in ("file", "direct"):
            return "direct"
        if task.kind in ("video", "audio", "playlist_item"):
            return "media"
        # auto: a URL with a file extension is a direct file unless it is media
        # served by a site extractor.
        if _looks_like_file(task.url):
            try:
                probe = probe_url(task.url, self.settings.settings.proxy_list(), timeout=15)
                if probe.is_media or not probe.content_type.startswith("text/"):
                    if not task.title or task.title == task.url:
                        task.title = safe_name(probe.filename, "Download")
                    if probe.total:
                        task.total = probe.total
                    return "direct"
            except Exception as exc:  # noqa: BLE001
                log.info("direct probe failed for %s: %s", task.url, exc)
        return "media"

    def _run_direct(self, task: Task, folder: str, cancel: threading.Event) -> tuple[str, str]:
        settings = self.settings.settings
        name = task.filename or task.title or "download"
        if "%(" in name:
            name = "download"
        target = os.path.join(folder, safe_name(name, "download", 160))
        if os.path.isdir(target):
            target = os.path.join(folder, "download")
        downloader = DirectDownloader(
            task.url, target,
            connections=settings.multipart_connections if settings.multipart_enabled else 1,
            proxies=settings.proxy_list(),
            limiter=self._limiter,
            cancel=cancel,
            retries=max(1, settings.retry_count),
            retry_delay=max(1, settings.retry_delay),
        )

        def progress(done: int, total: int, speed: float) -> None:
            task.downloaded = done
            task.total = total or task.total
            task.speed = speed
            task.progress = (done / total * 100) if total else 0.0
            task.eta = ((total - done) / speed) if speed and total else 0.0
            self._emit_task(task)

        def status(message: str) -> None:
            self.log_message.emit(f"{task.display_title}: {message}")

        output = downloader.run(progress, status)
        if task.title in ("", task.url):
            task.title = os.path.basename(output)
        checksum = ""
        if settings.verify_integrity:
            ok, detail = verify_plain_file(output, task.total or None)
            if not ok:
                raise RuntimeError(detail)
            self.log_message.emit(f"{os.path.basename(output)}: {detail}")
        task.filename = os.path.basename(output)
        return output, checksum

    def _template_for(self, task: Task, quality: int, audio_only: bool) -> str:
        """Output name pattern.

        The quality marker is what keeps a 480p file from shadowing a new 1080p
        download of the same video: yt-dlp skips a file that already exists, so
        without it a re-download silently keeps the old, smaller one.
        """
        settings = self.settings.settings
        if task.filename and "%(" in task.filename:
            return task.filename
        pref = str(getattr(settings, "filename_template", "quality") or "quality")
        quality_tag = "" if (audio_only or pref == "plain") else " [%(height)sp]"
        if pref == "uploader" and not audio_only:
            base = f"%(uploader)s - %(title)s{quality_tag}.%(ext)s"
        else:
            base = f"%(title)s{quality_tag}.%(ext)s"
        if task.playlist and task.index:
            base = f"{task.index:03d} - {safe_name(task.title, 'video')}{quality_tag}.%(ext)s"
        return base

    def _parts_dir(self) -> str:
        """Scratch folder for fragments — never the download folder.

        A segmented download leaves ``.part`` and ``.part-FragN.part`` files
        behind while it runs; keeping them in a temp folder leaves the user's
        download folder holding only finished files.
        """
        configured = str(getattr(self.settings.settings, "temp_dir", "") or "")
        target = (os.path.expandvars(os.path.expanduser(configured)) if configured
                  else os.path.join(tempfile.gettempdir(), "cbnLoad-parts"))
        try:
            os.makedirs(target, exist_ok=True)
        except OSError as exc:
            log.warning("could not create the parts folder %s: %s", target, exc)
            return ""
        return target

    def _run_media(self, task: Task, folder: str, cancel: threading.Event) -> tuple[str, str]:
        settings = self.settings.settings
        ffmpeg_ok = bool(ffmpeg_path(settings.ffmpeg_dir))
        ffprobe_ok = bool(ffprobe_path(settings.ffmpeg_dir))
        audio_only = task.audio_only or settings.audio_only
        quality = int(task.quality or settings.default_quality)

        engine = YtDlpEngine(
            proxies=settings.proxy_list(),
            ffmpeg_dir=resolved_dir(settings.ffmpeg_dir),
            sink=lambda msg: self.log_message.emit(msg),
            cancel=cancel,
            speed_limit_kbps=0,     # global limiter is enforced in the direct engine
            media=MediaOptions.from_settings(settings),
            temp_dir=self._parts_dir(),
        )
        template = self._template_for(task, quality, audio_only)

        def progress(got: int, total: int, speed: float, pct: float) -> None:
            task.downloaded = got
            task.total = total or task.total
            task.speed = speed
            task.progress = pct
            task.eta = ((total - got) / speed) if speed and total else 0.0
            self._emit_task(task)

        def status(message: str) -> None:
            self.log_message.emit(f"{task.display_title}: {message}")

        def got_info(info: dict) -> None:
            if info.get("title"):
                task.title = info["title"]
            task.thumbnail = info.get("thumbnail") or task.thumbnail
            task.duration = float(info.get("duration") or 0)
            task.uploader = info.get("uploader") or ""
            task.description = info.get("description") or ""
            task.save_description = task.save_description or settings.save_description
            task.save_metadata = task.save_metadata or settings.save_metadata
            self._emit_task(task)

        output, info = engine.download(
            task.url, folder, quality=quality, audio_only=audio_only,
            subtitles=task.subtitles or settings.subtitles,
            audio_language=task.audio_language or settings.audio_language,
            outtmpl=template,
            merge_container=str(getattr(settings, "merge_container", "auto") or "auto"),
            quality_fallback=str(getattr(settings, "quality_fallback", "nearest") or "nearest"),
            on_progress=progress, on_status=status, on_info=got_info,
        )
        if not audio_only:
            if not ffmpeg_ok:
                self.log_message.emit("FFmpeg missing — merged formats may be unavailable")
            if settings.verify_integrity:
                if not ffprobe_ok:
                    self.log_message.emit("ffprobe missing — integrity check skipped")
                else:
                    ok, detail = verify_media(
                        output, require_audio=True, deep=settings.deep_verify,
                        ffmpeg_dir=settings.ffmpeg_dir,
                    )
                    if not ok:
                        try:
                            os.remove(output)
                        except OSError:
                            pass
                        raise RuntimeError(detail)
                    self.log_message.emit(f"{os.path.basename(output)}: {detail}")
        from .engines.ytdlp_engine import write_sidecars
        if task.save_description or task.save_metadata:
            written = write_sidecars(info, output, task.save_description,
                                     task.save_metadata)
            for path in written:
                self.log_message.emit(f"Saved {os.path.basename(path)}")
        task.filename = os.path.basename(output)
        return output, ""

    # -------------------------------------------------------------- shutdown
    def shutdown(self) -> None:
        self._running = False
        for cancel in list(self._cancels.values()):
            cancel.set()
        deadline = time.time() + 4.0
        for thread in list(self._threads.values()):
            thread.join(timeout=max(0.1, deadline - time.time()))
        self.store.save(force=True)
