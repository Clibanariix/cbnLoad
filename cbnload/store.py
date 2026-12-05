"""State persistence: queues, download tasks and schedules in one atomic file."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

from .logger import log
from .models import (
    ACTIVE_STATUSES, DONE, DEFAULT_QUEUES, FAILED, QUEUED, RUNNING,
    DownloadQueue, Schedule, Task,
)
from .paths import STATE_FILE


class StateStore:
    """Holds the live lists and writes them to disk without partial writes."""

    def __init__(self, path: Path = STATE_FILE) -> None:
        self.path = path
        self._lock = threading.RLock()
        self.queues: List[DownloadQueue] = []
        self.tasks: List[Task] = []
        self.schedules: List[Schedule] = []
        self._dirty = False
        self._last_save = 0.0
        self.load()

    # ------------------------------------------------------------------ load
    def load(self) -> None:
        data: Dict[str, Any] = {}
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    data = json.load(fh) or {}
            except (OSError, json.JSONDecodeError) as exc:
                log.error("state file unreadable (%s) — starting fresh", exc)
                try:
                    shutil.copy2(self.path, self.path.with_suffix(".corrupt.json"))
                except OSError:
                    pass
                data = {}
        queues = [DownloadQueue.from_dict(q) for q in data.get("queues", []) if isinstance(q, dict)]
        self.queues = queues or [DownloadQueue.from_dict(q.to_dict()) for q in DEFAULT_QUEUES]
        tasks = [Task.from_dict(t) for t in data.get("tasks", []) if isinstance(t, dict)]
        for task in tasks:
            # A hard shutdown must never leave a permanently locked item.
            if task.status in (RUNNING, "Analyzing"):
                task.status = QUEUED
                task.speed = 0.0
        self.tasks = tasks
        self.schedules = [Schedule.from_dict(s) for s in data.get("schedules", []) if isinstance(s, dict)]
        self._recover_schedule_times()

    def _recover_schedule_times(self) -> None:
        try:
            from datetime import datetime
            for sched in self.schedules:
                if not sched.at:
                    continue
                try:
                    dt = datetime.fromisoformat(sched.at)
                except ValueError:
                    continue
                sched.next_run = dt.timestamp()
        except Exception:
            pass

    # ------------------------------------------------------------------ save
    def save(self, force: bool = False) -> None:
        with self._lock:
            now = time.time()
            if not force and now - self._last_save < 0.35:
                self._dirty = True
                return
            self._dirty = False
            self._last_save = now
            payload = {
                "version": 2,
                "saved": now,
                "queues": [q.to_dict() for q in self.queues],
                "tasks": [t.to_dict() for t in self.tasks],
                "schedules": [s.to_dict() for s in self.schedules],
            }
            tmp = self.path.with_suffix(".json.tmp")
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except OSError as exc:
                log.error("could not persist state: %s", exc)

    # ---------------------------------------------------------------- queues
    def get_queue(self, queue_id: str) -> DownloadQueue | None:
        for q in self.queues:
            if q.id == queue_id:
                return q
        return self.queues[0] if self.queues else None

    def queue_name(self, queue_id: str) -> str:
        q = self.get_queue(queue_id)
        return q.name if q else "—"

    def add_queue(self, queue: DownloadQueue) -> None:
        with self._lock:
            self.queues.append(queue)
        self.save(force=True)

    def remove_queue(self, queue_id: str) -> bool:
        with self._lock:
            target = self.get_queue(queue_id)
            if target is None or len(self.queues) <= 1:
                return False
            self.queues = [q for q in self.queues if q.id != queue_id]
            fallback = self.queues[0].id
            for task in self.tasks:
                if task.queue_id == queue_id:
                    task.queue_id = fallback
        self.save(force=True)
        return True

    # ----------------------------------------------------------------- tasks
    def add_task(self, task: Task) -> None:
        with self._lock:
            self.tasks.append(task)
        self.save(force=True)

    def find_task(self, task_id: str) -> Task | None:
        for task in self.tasks:
            if task.id == task_id:
                return task
        return None

    def remove_task(self, task_id: str) -> None:
        with self._lock:
            self.tasks = [t for t in self.tasks if t.id != task_id]
        self.save(force=True)

    def queue_tasks(self, queue_id: str) -> List[Task]:
        return [t for t in self.tasks if t.queue_id == queue_id and t.status in ACTIVE_STATUSES]

    def prune_history(self, limit: int) -> None:
        with self._lock:
            finished = [t for t in self.tasks if t.status in (DONE, FAILED, "Cancelled")]
            if len(finished) <= limit:
                return
            doomed = {t.id for t in finished[: len(finished) - limit]}
            self.tasks = [t for t in self.tasks if t.id not in doomed]
        self.save(force=True)

    def clear_finished(self) -> int:
        with self._lock:
            before = len(self.tasks)
            self.tasks = [t for t in self.tasks if t.status in ACTIVE_STATUSES]
            removed = before - len(self.tasks)
        self.save(force=True)
        return removed

    # ------------------------------------------------------------- schedules
    def add_schedule(self, sched: Schedule) -> None:
        with self._lock:
            self.schedules.append(sched)
        self.save(force=True)

    def remove_schedule(self, sched_id: str) -> None:
        with self._lock:
            self.schedules = [s for s in self.schedules if s.id != sched_id]
        self.save(force=True)

    def get_schedule(self, sched_id: str) -> Schedule | None:
        for sched in self.schedules:
            if sched.id == sched_id:
                return sched
        return None
