"""End-to-end test: queue coordination -> engine -> done state."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from cbnload.manager import DownloadManager  # noqa: E402
from cbnload.models import DONE, FAILED, DownloadQueue, Task  # noqa: E402
from cbnload.settings import SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402

from test_core import PAYLOAD, _serve, _RangeHandler  # noqa: E402


class ManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
