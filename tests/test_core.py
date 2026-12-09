"""Core tests: persistence, themes, format choice, multipart engine, scheduler.

Run:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cbnload.engines.direct import DirectDownloader, probe_url  # noqa: E402
from cbnload.engines.ytdlp_engine import choose_format  # noqa: E402
from cbnload.models import (  # noqa: E402
    QUEUED, RUNNING, DownloadQueue, Schedule, Task, safe_name,
)
from cbnload.netutil import RateLimiter  # noqa: E402
from cbnload.scheduler import SchedulerService, next_occurrence  # noqa: E402
from cbnload.settings import Settings, SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402
from cbnload.themes import THEME_ORDER, THEMES, build_qss  # noqa: E402


# --------------------------------------------------------------- test server
PAYLOAD = os.urandom(1024 * 1024)


class _RangeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    support_ranges = True
    chunk = 8 * 1024
    delay = 0.003

    def log_message(self, *args):  # silence
        pass

    def _headers(self, status: int, length: int, start: int, end: int, total: int) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes" if self.support_ranges else "none")
        self.send_header("Content-Disposition", 'attachment; filename="payload.bin"')
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()

    def do_HEAD(self):  # noqa: N802
        self._headers(200, len(PAYLOAD), 0, len(PAYLOAD) - 1, len(PAYLOAD))

    def do_GET(self):  # noqa: N802
        total = len(PAYLOAD)
        header = self.headers.get("Range")
        if header and self.support_ranges:
            match = re.match(r"bytes=(\d+)-(\d*)", header)
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else total - 1
            end = min(end, total - 1)
            body = PAYLOAD[start:end + 1]
            self._headers(206, len(body), start, end, total)
        else:
            body = PAYLOAD
            self._headers(200, total, 0, total - 1, total)
        for offset in range(0, len(body), self.chunk):
            try:
                self.wfile.write(body[offset:offset + self.chunk])
                self.wfile.flush()
            except OSError:
                return
            time.sleep(self.delay)


class _NoRangeHandler(_RangeHandler):
    support_ranges = False


def _serve(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/file.bin"


# ------------------------------------------------------------------- tests
class SettingsTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            store = SettingsStore(path)
            store.settings.theme = "liberty"
            store.settings.speed_limit_kbps = 512
            store.settings.proxy.enabled = True
            store.settings.proxy.kind = "socks5"
            store.settings.proxy.port = 1080
            store.save_now()

            reloaded = SettingsStore(path)
            self.assertEqual(reloaded.settings.theme, "liberty")
            self.assertEqual(reloaded.settings.speed_limit_kbps, 512)
            self.assertTrue(reloaded.settings.proxy.enabled)
            self.assertEqual(reloaded.settings.proxy.kind, "socks5")
            self.assertEqual(reloaded.settings.proxy.port, 1080)

    def test_unknown_keys_ignored(self):
        settings = Settings.from_dict({"theme": "sky", "bogus": 12, "concurrent_downloads": "x"})
        self.assertEqual(settings.theme, "sky")
        self.assertEqual(settings.concurrent_downloads, 3)

    def test_proxy_url(self):
        settings = Settings()
        settings.proxy.enabled = True
        settings.proxy.host = "10.0.0.2"
        settings.proxy.port = 8080
        settings.proxy.username = "u"
        settings.proxy.password = "p"
        self.assertEqual(settings.proxy.url(), "http://u:p@10.0.0.2:8080")
        self.assertEqual(settings.proxy_list()["http"], "http://u:p@10.0.0.2:8080")


class StoreTests(unittest.TestCase):
    def test_persist_and_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            store = StateStore(path)
            queue = DownloadQueue(name="Night", max_concurrent=2, priority=7)
            store.add_queue(queue)
            task = Task(url="https://example.com/a.mp4", title="A", queue_id=queue.id,
                        status=RUNNING)
            store.add_task(task)
            store.save(force=True)

            again = StateStore(path)
            self.assertEqual(len(again.queues), 4)
            loaded = again.find_task(task.id)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.status, QUEUED)  # running resets after restart
            self.assertEqual(again.queue_name(queue.id), "Night")

    def test_corrupt_state_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text("{not json", encoding="utf-8")
            store = StateStore(path)
            self.assertEqual(len(store.queues), 3)

    def test_remove_last_queue_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = StateStore(Path(tmp) / "state.json")
            while len(store.queues) > 1:
                store.remove_queue(store.queues[-1].id)
            self.assertFalse(store.remove_queue(store.queues[0].id))


class ThemeTests(unittest.TestCase):
    def test_all_themes_build(self):
        for key in THEME_ORDER:
            theme = THEMES[key]
            qss = build_qss(theme)
            self.assertIn(theme.accent, qss)
            self.assertIn(theme.bg, qss)
            self.assertGreater(len(qss), 3000)


class FormatTests(unittest.TestCase):
    def test_split_streams_pick_mp4_when_compatible(self):
        info = {
            "formats": [
                {"format_id": "v1", "vcodec": "avc1.4d", "acodec": "none",
                 "height": 1080, "ext": "mp4", "fps": 30, "tbr": 4000},
                {"format_id": "a1", "vcodec": "none", "acodec": "mp4a.40.2",
                 "abr": 128, "ext": "m4a"},
            ]
        }
        selector, container, label, audio = choose_format(info, 1080)
        self.assertEqual(selector, "v1+a1")
        self.assertEqual(container, "mp4")
        self.assertEqual(label, "1080p")
        self.assertTrue(audio)

    def test_vp9_audio_uses_mkv(self):
        info = {
            "formats": [
                {"format_id": "v9", "vcodec": "vp9", "acodec": "none", "height": 720,
                 "ext": "webm"},
                {"format_id": "a2", "vcodec": "none", "acodec": "opus", "abr": 160,
                 "ext": "webm"},
            ]
        }
        _, container, _, _ = choose_format(info, 1080)
        self.assertEqual(container, "mkv")

    def test_height_cap_below_lowest_takes_smallest_present(self):
        """No format under the cap: take the smallest, never the largest."""
        info = {"formats": [
            {"format_id": "v", "vcodec": "avc1", "acodec": "mp4a", "height": 1080,
             "ext": "mp4"}]}
        selector, _container, label, _audio = choose_format(info, 360)
        self.assertEqual(selector, "v")
        self.assertEqual(label, "1080p")


class SafeNameTests(unittest.TestCase):
    def test_sanitizes(self):
        cleaned = safe_name('a/b:c*?"<>|d')
        self.assertFalse(any(ch in cleaned for ch in '<>:"/\\|?*'))
        self.assertEqual(safe_name("  ...  "), "Untitled")
        self.assertTrue(safe_name("CON").startswith("_"))


class DirectEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.url = _serve(_RangeHandler)
        cls.plain_server, cls.plain_url = _serve(_NoRangeHandler)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.plain_server.shutdown()

    def test_probe_reports_ranges_and_size(self):
        probe = probe_url(self.url)
        self.assertTrue(probe.ranges)
        self.assertEqual(probe.total, len(PAYLOAD))
        self.assertEqual(probe.filename, "payload.bin")

    def test_multipart_download_matches_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "payload.bin")
            progress = []
            downloader = DirectDownloader(self.url, target, connections=4)
            downloader.run(lambda done, total, speed: progress.append(done))
            self.assertTrue(os.path.isfile(target))
            with open(target, "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(),
                                 hashlib.sha256(PAYLOAD).hexdigest())
            self.assertFalse(os.path.exists(target + ".cbnload"))
            self.assertFalse(os.path.exists(target + ".cbnload.state"))
            self.assertGreaterEqual(len(progress), 1)

    def test_cancel_then_resume_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "resume.bin")
            cancel = threading.Event()
            limiter = RateLimiter(400 * 1024)
            downloader = DirectDownloader(self.url, target, connections=4,
                                          limiter=limiter, cancel=cancel)
            state: dict = {}

            def worker():
                try:
                    downloader.run()
                except Exception as exc:  # noqa: BLE001
                    state["error"] = str(exc)

            thread = threading.Thread(target=worker, daemon=True)
            thread.start()
            deadline = time.time() + 10
            while time.time() < deadline:
                if downloader._done_bytes > 200 * 1024:
                    break
                time.sleep(0.02)
            cancel.set()
            thread.join(timeout=8)
            self.assertFalse(thread.is_alive())
            self.assertFalse(os.path.exists(target))
            self.assertTrue(os.path.exists(target + ".cbnload.state"))

            with open(target + ".cbnload.state", "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            self.assertEqual(saved["total"], len(PAYLOAD))
            self.assertTrue(any(seg["done"] > 0 for seg in saved["segments"]))

            resumed_progress = []
            second = DirectDownloader(self.url, target, connections=4)
            second.run(lambda d, t, s: resumed_progress.append(d))
            with open(target, "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(),
                                 hashlib.sha256(PAYLOAD).hexdigest())

    def test_single_stream_without_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "plain.bin")
            downloader = DirectDownloader(self.plain_url, target, connections=1)
            downloader.run()
            with open(target, "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(),
                                 hashlib.sha256(PAYLOAD).hexdigest())


class SchedulerTests(unittest.TestCase):
    def test_repeat_rules(self):
        from datetime import datetime
        base = datetime(2026, 5, 8, 22, 0)          # Friday
        self.assertEqual(next_occurrence(base, "daily").day, 9)
        self.assertEqual(next_occurrence(base, "weekly").day, 15)
        weekday = next_occurrence(base, "weekdays")
        self.assertLess(weekday.weekday(), 5)
        self.assertIsNone(next_occurrence(base, "once"))

    def test_fires_due_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = StateStore(Path(tmp) / "state.json")
            fired = []
            service = SchedulerService(store, lambda task: fired.append(task))
            past = time.time() - 1
            store.add_schedule(Schedule(
                name="Now", at="2026-01-01T10:00", queue_id="default",
                task={"url": "https://example.com/x.mp4", "title": "x"},
                repeat="once", enabled=True, next_run=past,
            ))
            service._tick()
            self.assertEqual(len(fired), 1)
            self.assertEqual(fired[0].url, "https://example.com/x.mp4")
            self.assertFalse(store.schedules[0].enabled)  # one-shot disables itself


if __name__ == "__main__":
    unittest.main(verbosity=2)
