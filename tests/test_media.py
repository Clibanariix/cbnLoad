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

from PySide6.QtWidgets import QApplication  # noqa: E402

from cbnload.engines.ytdlp_engine import (  # noqa: E402
    MediaOptions, QualityChoiceRequired, _friendly, _height, _move_into_folder,
    available_heights, choose_format, write_sidecars,
)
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
        cls.app = QApplication.instance() or QApplication([])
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

    def test_quality_cap_ignores_heightless_master(self):
        """A 240p request must never fall through to the 1080p master."""
        info = {"formats": [
            {"format_id": "master", "vcodec": "avc1", "acodec": "none",
             "height": None, "tbr": 4200},
            {"format_id": "v240", "vcodec": "avc1", "acodec": "none",
             "height": 240, "tbr": 380},
            {"format_id": "a128", "vcodec": "none", "acodec": "mp4a",
             "abr": 128},
        ]}
        selector, _container, label, _audio = choose_format(info, 240, "original")
        self.assertEqual(selector, "v240+a128")
        self.assertEqual(label, "240p")

    def test_formats_without_codecs_still_have_heights(self):
        """Pornhub answers without vcodec/acodec: the height cap must survive."""
        info = {"formats": [
            {"format_id": "240p", "height": 240, "ext": "mp4", "protocol": "https"},
            {"format_id": "480p", "height": 480, "ext": "mp4", "protocol": "https"},
            {"format_id": "1080p", "height": 1080, "ext": "mp4", "protocol": "https"},
        ]}
        selector, _container, label, audio = choose_format(info, 360, "original", "nearest")
        self.assertEqual(selector, "240p")
        self.assertEqual(label, "240p")
        self.assertTrue(audio)
        self.assertEqual(available_heights(info), [240, 480, 1080])

    def test_direct_stream_wins_over_hls_at_the_same_height(self):
        """A stitched m3u8 broke mid-transfer → no moov atom. Take the whole file."""
        info = {"formats": [
            {"format_id": "480p", "height": 480, "ext": "mp4", "protocol": "https"},
            {"format_id": "hls-1935", "height": 480, "ext": "mp4",
             "protocol": "m3u8_native", "tbr": 1935.6,
             "vcodec": "avc1.64001f", "acodec": "mp4a.40.2"},
        ]}
        selector, _container, label, audio = choose_format(info, 480, "original")
        self.assertEqual(selector, "480p")
        self.assertEqual(label, "480p")
        self.assertTrue(audio)

    def test_hls_is_still_used_when_it_is_the_only_stream(self):
        info = {"formats": [
            {"format_id": "hls-825", "height": 240, "ext": "mp4",
             "protocol": "m3u8_native", "vcodec": "avc1", "acodec": "mp4a"},
        ]}
        selector, _container, _label, _audio = choose_format(info, 240, "original")
        self.assertEqual(selector, "hls-825")

    def test_unreadable_container_error_is_explained(self):
        exc = RuntimeError(
            "[mov,mp4 @ 0x1] moov atom not found\nsample.mp4: Invalid data found "
            "when processing input")
        message = str(_friendly(exc, MediaOptions()))
        self.assertIn("incomplete or unreadable", message)
        self.assertNotIn("moov", message)

    def test_quality_below_lowest_uses_lowest_not_best(self):
        """If the site has nothing under the cap, take the smallest, not the best."""
        info = {"formats": [
            {"format_id": "v1080", "vcodec": "avc1", "acodec": "none", "height": 1080},
            {"format_id": "v480", "vcodec": "avc1", "acodec": "none", "height": 480},
            {"format_id": "a1", "vcodec": "none", "acodec": "mp4a", "abr": 96},
        ]}
        selector, _container, label, _audio = choose_format(info, 240, "original")
        self.assertEqual(selector, "v480+a1")
        self.assertEqual(label, "480p")

    def test_missing_quality_takes_the_closest_height(self):
        """480p requested, only 560p/1080p offered: land on 560p, not 1080p."""
        info = {"formats": [
            {"format_id": "v1080", "vcodec": "avc1", "acodec": "none", "height": 1080},
            {"format_id": "v560", "vcodec": "avc1", "acodec": "none", "height": 560},
            {"format_id": "a1", "vcodec": "none", "acodec": "mp4a", "abr": 96},
        ]}
        selector, _container, label, _audio = choose_format(info, 480, "original", "nearest")
        self.assertEqual(selector, "v560+a1")
        self.assertEqual(label, "560p")

    def test_ask_mode_lists_available_heights(self):
        info = {"formats": [
            {"format_id": "v1080", "vcodec": "avc1", "acodec": "none", "height": 1080},
            {"format_id": "v560", "vcodec": "avc1", "acodec": "none", "height": 560},
            {"format_id": "a1", "vcodec": "none", "acodec": "mp4a", "abr": 96},
        ]}
        with self.assertRaises(QualityChoiceRequired) as raised:
            choose_format(info, 480, "original", "ask")
        self.assertEqual(raised.exception.heights, [560, 1080])
        self.assertEqual(raised.exception.requested, 480)

    def test_exact_height_is_never_downgraded(self):
        info = {"formats": [
            {"format_id": "v1080", "vcodec": "avc1", "acodec": "none", "height": 1080},
            {"format_id": "v720", "vcodec": "avc1", "acodec": "none", "height": 720},
            {"format_id": "a1", "vcodec": "none", "acodec": "mp4a", "abr": 96},
        ]}
        selector, _container, label, _audio = choose_format(info, 1080, "original")
        self.assertEqual(selector, "v1080+a1")
        self.assertEqual(label, "1080p")

    def test_height_reads_resolution_label(self):
        self.assertEqual(_height({"resolution": "720p"}), 720)
        self.assertEqual(_height({"format_note": "1080p60"}), 1080)
        self.assertEqual(_height({"height": 480, "resolution": "720p"}), 480)
        self.assertEqual(_height({}), 0)

    def test_verify_generated_media(self):
        self.assertTrue(self.have_video, "ffmpeg with libx264 is required for this test")
        ok, detail = verify_media(self.video, require_audio=True, deep=True)
        self.assertTrue(ok, msg=detail)

    def test_finished_file_is_moved_out_of_scratch(self):
        """Fragments stay in scratch; only the finished file reaches the folder."""
        with tempfile.TemporaryDirectory() as scratch, \
                tempfile.TemporaryDirectory() as target:
            video = os.path.join(scratch, "Clip [480p].mp4")
            Path(video).write_bytes(b"\x00" * 32)
            Path(os.path.join(scratch, "Clip [480p].en.srt")).write_text("1\n", encoding="utf-8")
            Path(os.path.join(scratch, "Clip [480p].mp4.part")).write_bytes(b"\x00" * 8)
            moved = _move_into_folder(video, target)
            self.assertEqual(os.path.dirname(moved), target)
            self.assertFalse(os.path.exists(video))
            self.assertEqual(sorted(os.listdir(target)),
                             ["Clip [480p].en.srt", "Clip [480p].mp4"])
            self.assertTrue(os.path.exists(os.path.join(scratch, "Clip [480p].mp4.part")))

    def test_parts_folder_is_outside_the_download_folder(self):
        """Fragments must never be written next to the finished files."""
        settings = SettingsStore(Path(self.tmp.name) / "s.json")
        store = StateStore(Path(self.tmp.name) / "st.json")
        manager = DownloadManager(store, settings)
        try:
            parts = manager._parts_dir()
            self.assertTrue(parts)
            self.assertTrue(os.path.isdir(parts))
            self.assertNotEqual(os.path.normcase(parts),
                                 os.path.normcase(settings.settings.download_dir))
        finally:
            manager.shutdown()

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
