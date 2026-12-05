"""Schedule service: fires saved tasks at their wall-clock time.

Runs in a daemon thread so it keeps working while the window is hidden in
the tray. Every launch re-arms entries whose time has already passed by
rolling them forward according to their repeat rule.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Callable, List, Optional

from .logger import log
from .models import QUEUED, Task
from .store import StateStore

Tick = Callable[[], None]


def next_occurrence(base: datetime, repeat: str) -> Optional[datetime]:
    if repeat == "daily":
        return base + timedelta(days=1)
    if repeat == "weekdays":
        candidate = base + timedelta(days=1)
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        return candidate
    if repeat == "weekly":
        return base + timedelta(days=7)
    return None


class SchedulerService:
    def __init__(self, store: StateStore, on_fire: Callable[[Task], None]) -> None:
        self.store = store
        self.on_fire = on_fire
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="scheduler")
        self._last_fired: dict[str, float] = {}

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ loop
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001
                log.exception("scheduler tick failed: %s", exc)
            self._stop.wait(1.0)

    def _tick(self) -> None:
        now = time.time()
        changed = False
        for sched in list(self.store.schedules):
            if not sched.enabled or not sched.next_run:
                continue
            # 2-second tolerance keeps a sleeping laptop from skipping a job.
            if now + 1.0 >= sched.next_run and sched.next_run > sched.last_run:
                sched.last_run = now
                changed = True
                payload = dict(sched.task or {})
                if payload.get("url"):
                    task = Task.from_dict(payload)
                    task.queue_id = sched.queue_id or task.queue_id
                    task.status = QUEUED
                    task.created = now
                    log.info("schedule '%s' firing: %s", sched.name, task.url)
                    try:
                        self.on_fire(task)
                    except Exception as exc:  # noqa: BLE001
                        log.error("schedule '%s' could not start: %s", sched.name, exc)
                try:
                    base = datetime.fromtimestamp(sched.next_run)
                except (OverflowError, OSError, ValueError):
                    base = datetime.now()
                upcoming = next_occurrence(base, sched.repeat)
                if upcoming is None:
                    sched.enabled = False
                    sched.next_run = 0.0
                else:
                    # Skip occurrences that already passed while the app was off.
                    while upcoming.timestamp() <= now:
                        following = next_occurrence(upcoming, sched.repeat)
                        if following is None:
                            break
                        upcoming = following
                    sched.next_run = upcoming.timestamp()
                    sched.at = upcoming.isoformat(timespec="minutes")
        if changed:
            self.store.save(force=True)
