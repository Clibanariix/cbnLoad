"""FFmpeg/ffprobe discovery and post-download integrity checks."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from typing import Optional, Tuple

from .logger import log

_DEFAULT_FFMPEG = (
    r"C:\Users\Admin\AppData\Local\Microsoft\WinGet\Packages"
    r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
)


def _bundle_dirs() -> list[str]:
    """FFmpeg that the setup wrote inside the app folder (no admin rights)."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [os.path.join(base, "ffmpeg", "bin"), os.path.join(base, "ffmpeg")]


def _candidates(configured: str) -> list[str]:
    out: list[str] = []
    if configured:
        out.append(configured)
    out.extend(_bundle_dirs())
    out.append(_DEFAULT_FFMPEG)
    for root in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("LOCALAPPDATA", "")):
        if root:
            out.append(os.path.join(root, "ffmpeg", "bin"))
    return out


def find_tool(name: str, configured_dir: str = "") -> Optional[str]:
    for folder in _candidates(configured_dir):
        if not folder:
            continue
        for exe in (name + ".exe", name):
            candidate = os.path.join(folder, exe)
            if os.path.isfile(candidate):
                return candidate
    found = shutil.which(name)
    if found and os.path.isfile(found):
        return found
    return None


def ffmpeg_path(configured_dir: str = "") -> Optional[str]:
    return find_tool("ffmpeg", configured_dir)


def ffprobe_path(configured_dir: str = "") -> Optional[str]:
    return find_tool("ffprobe", configured_dir)


def resolved_dir(configured_dir: str = "") -> str:
    exe = ffmpeg_path(configured_dir)
    return os.path.dirname(exe) if exe else configured_dir


def tools_ready(configured_dir: str = "") -> Tuple[bool, bool]:
    return bool(ffmpeg_path(configured_dir)), bool(ffprobe_path(configured_dir))


def _run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        check=False, timeout=timeout, creationflags=creationflags,
    )


def verify_media(path: str, require_audio: bool = True, deep: bool = False,
                 ffmpeg_dir: str = "") -> Tuple[bool, str]:
    """Container + stream check; optionally decode the whole file."""
    if not os.path.isfile(path):
        return False, "The final media file was not found."
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        return False, f"Cannot read the output file: {exc}"
    if size < 256:
        return False, f"Output file is suspiciously small ({size} bytes)."

    probe = ffprobe_path(ffmpeg_dir)
    if not probe:
        return False, "ffprobe.exe was not found, so integrity could not be verified."

    cmd = [probe, "-v", "error", "-count_packets",
           "-show_entries", "format=duration,size:stream=codec_type,nb_read_packets",
           "-of", "json", path]
    try:
        result = _run(cmd, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Could not run ffprobe: {exc}"
    if result.returncode != 0:
        raw = (result.stderr or "ffprobe error").strip()
        lowered = raw.lower()
        if "moov atom not found" in lowered or "invalid data found" in lowered:
            return False, ("The downloaded media is incomplete or unreadable (no "
                           "container header). The site's segmented stream broke "
                           "while it was being stitched together — retry, and pick "
                           "a different quality if it repeats.")
        return False, "Container check failed: " + raw[:300]
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return False, "ffprobe returned invalid verification data."

    streams = data.get("streams") or []
    video = [s for s in streams if s.get("codec_type") == "video"]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if not video:
        return False, "No video stream was found in the downloaded file."
    if require_audio and not audio:
        return False, "The downloaded file has no audio stream."
    for stream in video + (audio if require_audio else []):
        packets = stream.get("nb_read_packets")
        if packets is not None:
            try:
                if int(packets) <= 0:
                    return False, "The media stream contains no readable packets."
            except (TypeError, ValueError):
                return False, "Could not verify the media packet count."

    if deep:
        ffmpeg = ffmpeg_path(ffmpeg_dir)
        if not ffmpeg:
            return False, "ffmpeg was not found for the full media check."
        cmd = [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-xerror",
               "-threads", "2", "-i", path, "-map", "0:v:0", "-map", "0:a?",
               "-f", "null", "-"]
        try:
            decoded = _run(cmd, timeout=7200)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"Could not run the deep decode check: {exc}"
        if decoded.returncode != 0:
            return False, "Full decode check failed: " + (decoded.stderr or "").strip()[-350:]

    suffix = " · full decode passed" if deep else " · packet check passed"
    return True, f"Verified ({size / (1024 * 1024):.1f} MB){suffix}"


def sha256_file(path: str, chunk: int = 1024 * 1024, cancel=None) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            if cancel is not None and cancel.is_set():
                raise RuntimeError("cancelled")
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def verify_plain_file(path: str, expected_size: int | None = None) -> Tuple[bool, str]:
    if not os.path.isfile(path):
        return False, "The downloaded file is missing."
    size = os.path.getsize(path)
    if size == 0:
        return False, "The downloaded file is empty."
    if expected_size and size != expected_size:
        return False, f"Size mismatch: expected {expected_size} bytes, found {size}."
    return True, f"Verified ({size / (1024 * 1024):.1f} MB)"
