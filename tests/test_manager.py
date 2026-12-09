"""End-to-end test: queue coordination -> engine -> done state."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import cbnload.manager as manager_module  # noqa: E402
from cbnload.manager import DownloadManager  # noqa: E402
from cbnload.models import DONE, FAILED, PAUSED, QUEUED, DownloadQueue, Task  # noqa: E402
from cbnload.settings import SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402

from test_core import PAYLOAD, _serve, _RangeHandler  # noqa: E402


class ManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.server, cls.url = _serve(_RangeHandler)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _pump(self, app, seconds: float) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            app.processEvents()
            time.sleep(0.02)

    def test_direct_task_reaches_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SettingsStore(Path(tmp) / "settings.json")
            settings.settings.download_dir = tmp
            settings.settings.concurrent_downloads = 2
            settings.settings.verify_integrity = True
            settings.save_now()
            store = StateStore(Path(tmp) / "state.json")
            manager = DownloadManager(store, settings)
            try:
                task = Task(url=self.url, title="payload", kind="file",
                            folder=tmp, filename="payload.bin", immediate=True)
                manager.add_task(task)
                deadline = time.time() + 30
                while time.time() < deadline:
                    self.app.processEvents()
                    time.sleep(0.02)
                    if task.status in (DONE, FAILED):
                        break
                self.assertEqual(task.status, DONE, msg=task.error)
                self.assertTrue(os.path.isfile(task.output))
                with open(task.output, "rb") as fh:
                    self.assertEqual(hashlib.sha256(fh.read()).hexdigest(),
                                     hashlib.sha256(PAYLOAD).hexdigest())
                self.assertAlmostEqual(task.progress, 100.0, places=1)
            finally:
                manager.shutdown()

    def test_queue_cap_is_respected(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SettingsStore(Path(tmp) / "settings.json")
            settings.settings.download_dir = tmp
            store = StateStore(Path(tmp) / "state.json")
            store.add_queue(DownloadQueue(name="Single", id="single", max_concurrent=1))
            manager = DownloadManager(store, settings)
            try:
                tasks = [Task(url=self.url, title=f"t{i}", kind="file", folder=tmp,
                              filename=f"t{i}.bin", queue_id="single") for i in range(3)]
                manager.add_tasks(tasks)
                self._pump(self.app, 2.0)
                running = [t for t in tasks if t.status == "Running"]
                self.assertLessEqual(len(running), 1)
                deadline = time.time() + 60
                while time.time() < deadline:
                    self.app.processEvents()
                    time.sleep(0.02)
                    if all(t.status in (DONE, FAILED) for t in tasks):
                        break
                self.assertTrue(all(t.status == DONE for t in tasks),
                                msg=[t.error for t in tasks])
            finally:
                manager.shutdown()

    def test_stop_all_blocks_new_work_and_continue_releases_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SettingsStore(Path(tmp) / "settings.json")
            settings.settings.download_dir = tmp
            store = StateStore(Path(tmp) / "state.json")
            manager = DownloadManager(store, settings)
            try:
                manager.pause_all()
                task = Task(url=self.url, title="stopped", kind="file", folder=tmp,
                            filename="stopped.bin")
                task.status = QUEUED
                store.add_task(task)
                manager._tick()
                self.assertEqual(task.status, QUEUED, "a stopped app launched work")
                manager.pause_task(task.id)
                self.assertEqual(task.status, PAUSED)
                manager.resume_all()
                self.assertFalse(manager.is_paused())
                self.assertEqual(task.status, QUEUED)
                manager.pause_all()
            finally:
                manager.shutdown()

    def test_has_pending_follows_the_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SettingsStore(Path(tmp) / "settings.json")
            store = StateStore(Path(tmp) / "state.json")
            manager = DownloadManager(store, settings)
            try:
                done = Task(url=self.url, title="done", kind="file")
                done.status = DONE
                store.add_task(done)
                self.assertFalse(manager.has_pending())
                waiting = Task(url=self.url, title="waiting", kind="file")
                waiting.status = QUEUED
                store.add_task(waiting)
                self.assertTrue(manager.has_pending())
            finally:
                manager.shutdown()

    def test_the_last_file_uses_the_all_done_chime(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = SettingsStore(Path(tmp) / "settings.json")
            settings.settings.download_dir = tmp
            settings.settings.play_sound = True
            store = StateStore(Path(tmp) / "state.json")
            manager = DownloadManager(store, settings)
            try:
                task = Task(url=self.url, title="last", kind="file", folder=tmp,
                            filename="last.bin", immediate=True)
                with mock.patch.object(manager_module, "play_completion") as single, \
                        mock.patch.object(manager_module, "play_all_done") as final:
                    manager.add_task(task)
                    deadline = time.time() + 30
                    while time.time() < deadline:
                        self.app.processEvents()
                        time.sleep(0.02)
                        if task.status in (DONE, FAILED):
                            break
                    self.assertEqual(task.status, DONE, msg=task.error)
                    single.assert_not_called()
                    final.assert_called_once()
            finally:
                manager.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
