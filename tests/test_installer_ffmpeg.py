"""The setup offers FFmpeg, and the app must find what the setup wrote."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from cbnload import tools
from installer import ffmpeg_step


class FindTests(unittest.TestCase):
    def test_the_setup_sees_ffmpeg_inside_the_install_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            bin_dir = target / "ffmpeg" / "bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "ffmpeg.exe").write_bytes(b"stub")
            self.assertEqual(ffmpeg_step.find_ffmpeg(target), bin_dir / "ffmpeg.exe")

    def test_an_empty_folder_is_never_reported_as_a_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            found = ffmpeg_step.find_ffmpeg(target)
            if found is not None:          # this machine may have FFmpeg elsewhere
                self.assertFalse(str(found).startswith(str(target)))

    def test_the_app_looks_in_its_own_ffmpeg_folder(self) -> None:
        expected = os.path.normpath(
            os.path.join(os.path.dirname(os.path.dirname(tools.__file__)),
                         "ffmpeg", "bin"))
        candidates = [os.path.normpath(item) for item in tools._candidates("")]
        self.assertIn(expected, candidates)

    def test_a_configured_folder_still_wins(self) -> None:
        candidates = tools._candidates(r"D:\tools\ffmpeg\bin")
        self.assertEqual(os.path.normpath(candidates[0]),
                         os.path.normpath(r"D:\tools\ffmpeg\bin"))


if __name__ == "__main__":
    unittest.main()
