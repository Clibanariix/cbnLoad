"""Media pipeline test: real MP4 through yt-dlp + ffprobe + sidecar files."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from cbnload.engines.ytdlp_engine import write_sidecars  # noqa: E402
from cbnload.manager import DownloadManager  # noqa: E402
from cbnload.models import DONE, FAILED, Task  # noqa: E402
from cbnload.settings import SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402
from cbnload.tools import ffmpeg_path, verify_media  # noqa: E402


def _make_video(path: str) -> bool:
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        return False
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0 and os.path.isfile(path)


class SidecarTests(unittest.TestCase):
    def test_description_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = os.path.join(tmp, "clip.mp4")
            Path(media).write_bytes(b"\x00" * 1024)
            info = {
                "title": "Clip title", "description": "A long description.",
                "upload_date": "20250102", "tags": ["a", "b"],
                "uploader": "someone", "duration": 12,
                "webpage_url": "https://example.com/watch",
            }
            written = write_sidecars(info, media, True, True)
            self.assertEqual(len(written), 2)
            text = Path(media).with_suffix(".description.txt").read_text(encoding="utf-8")
            self.assertIn("Clip title", text)
            self.assertIn("A long description.", text)
            meta = json.loads(Path(media).with_suffix(".metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["tags"], ["a", "b"])
            self.assertEqual(meta["upload_date"], "20250102")


class MediaEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.tmp.name, "sample.mp4")
        cls.have_video = _make_video(cls.video)
        if not cls.have_video:
            return
        handler = partial(SimpleHTTPRequestHandler, directory=cls.tmp.name)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.server.RequestHandlerClass.log_message = lambda *a, **k: None
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/sample.mp4"

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "have_video", False):
            cls.server.shutdown()
        cls.tmp.cleanup()

    def test_verify_generated_media(self):
        self.assertTrue(self.have_video, "ffmpeg with libx264 is required for this test")
        ok, detail = verify_media(self.video, require_audio=True, deep=True)
        self.assertTrue(ok, msg=detail)

    def test_media_task_downloads_and_verifies(self):
        if not self.have_video:
            self.skipTest("ffmpeg unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = os.path.join(tmp, "Video")
            os.makedirs(out_dir, exist_ok=True)
            settings = SettingsStore(Path(tmp) / "settings.json")
            settings.settings.download_dir = tmp
            settings.settings.verify_integrity = True
            settings.settings.save_description = True
            settings.settings.save_metadata = True
            settings.save_now()
            store = StateStore(Path(tmp) / "state.json")
            manager = DownloadManager(store, settings)
            try:
                task = Task(url=self.url, title="sample", kind="video", folder=out_dir,
                            quality=360, save_description=True, save_metadata=True,
                            immediate=True)
                manager.add_task(task)
                deadline = time.time() + 90
                while time.time() < deadline:
                    self.app.processEvents()
                    time.sleep(0.03)
                    if task.status in (DONE, FAILED):
                        break
                self.assertEqual(task.status, DONE, msg=task.error)
                self.assertTrue(os.path.isfile(task.output))
                ok, detail = verify_media(task.output, require_audio=True)
                self.assertTrue(ok, msg=detail)
                stem = os.path.splitext(task.output)[0]
                self.assertTrue(os.path.isfile(stem + ".metadata.json"))
            finally:
                manager.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
