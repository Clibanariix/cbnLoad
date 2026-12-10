"""Put FFmpeg next to the app, but only after the user ticks the box.

The setup has no administrator rights, so FFmpeg never goes into Program Files.
``winget`` is tried first; when it is missing or fails, the official gyan.dev
zip is downloaded and only ``ffmpeg.exe``, ``ffprobe.exe`` and the licence
files are kept.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Optional

CREATE_NO_WINDOW = 0x08000000
WINGET_ID = "Gyan.FFmpeg"
DOWNLOAD_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
KEEP = ("ffmpeg.exe", "ffprobe.exe")
LICENCE_PREFIXES = ("license", "copying", "readme.txt")

Progress = Optional[Callable[[float, str], None]]


def _emit(progress: Progress, fraction: float, text: str) -> None:
    if progress is None:
        return
    try:
        progress(max(0.0, min(1.0, fraction)), text)
    except Exception:  # a closed window must not break the copy
        pass


def winget_packages() -> list[Path]:
    """Folders where winget unpacks a package, highest priority first."""
    out: list[Path] = []
    for root in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles")):
        if not root:
            continue
        folder = Path(root) / "Microsoft" / "WinGet" / "Packages"
        if folder.is_dir():
            out.append(folder)
    return out


def find_winget_ffmpeg() -> Optional[Path]:
    for packages in winget_packages():
        try:
            matches = sorted(packages.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
        except OSError:
            continue
        if matches:
            return matches[-1]
    links = os.environ.get("LOCALAPPDATA")
    if links:
        linked = Path(links) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
        if linked.is_file():
            return linked
    return None


def find_ffmpeg(target: Optional[Path] = None) -> Optional[Path]:
    """The same places the app looks: its own folder, then the system."""
    if target is not None:
        for candidate in (Path(target) / "ffmpeg" / "bin" / "ffmpeg.exe",
                          Path(target) / "ffmpeg.exe"):
            if candidate.is_file():
                return candidate
    found = shutil.which("ffmpeg")
    if found and Path(found).is_file():
        return Path(found)
    for root in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if not root:
            continue
        candidate = Path(root) / "ffmpeg" / "bin" / "ffmpeg.exe"
        if candidate.is_file():
            return candidate
    return find_winget_ffmpeg()


def _copy_licences(folder: Path, dest: Path) -> None:
    """Keep the FFmpeg licence text next to the binaries that ship with it."""
    seen = 0
    for parent in (folder, folder.parent, folder.parent.parent):
        try:
            entries = list(parent.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file() or seen >= 4:
                continue
            name = entry.name.lower()
            if not name.startswith(LICENCE_PREFIXES):
                continue
            target = dest / entry.name
            if target.exists():
                continue
            try:
                shutil.copy2(entry, target)
                seen += 1
            except OSError:
                pass


def _copy_binaries(source: Path, target: Path) -> bool:
    dest = Path(target) / "ffmpeg" / "bin"
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    copied = 0
    for name in KEEP:
        origin = source.with_name(name)
        if not origin.is_file():
            continue
        try:
            shutil.copy2(origin, dest / name)
            copied += 1
        except OSError:
            return False
    _copy_licences(source.parent, dest)
    return copied > 0 and (dest / "ffmpeg.exe").is_file()


def _try_winget(progress: Progress) -> Optional[Path]:
    exe = shutil.which("winget")
    if not exe:
        return None
    _emit(progress, 0.06, "نصب FFmpeg با winget…")
    try:
        subprocess.run(
            [exe, "install", "--id", WINGET_ID, "--exact", "--silent",
             "--accept-package-agreements", "--accept-source-agreements",
             "--disable-interactivity"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=1200, creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return find_winget_ffmpeg()


def _download_bundle(progress: Progress) -> Optional[tuple[Path, Path]]:
    """Fetch the official zip; returns (temp folder, ffmpeg.exe) or None."""
    temp = Path(tempfile.mkdtemp(prefix="cbnload-ffmpeg-"))
    archive = temp / "ffmpeg.zip"
    try:
        request = urllib.request.Request(
            DOWNLOAD_URL, headers={"User-Agent": "cbnLoad-setup"})
        _emit(progress, 0.10, "دانلود FFmpeg…")
        with urllib.request.urlopen(request, timeout=90) as response:
            total = int(response.headers.get("Content-Length") or 0)
            read = 0
            with open(archive, "wb") as sink:
                while True:
                    block = response.read(1024 * 256)
                    if not block:
                        break
                    sink.write(block)
                    read += len(block)
                    if total:
                        _emit(progress, 0.10 + 0.80 * read / total, "دانلود FFmpeg…")

        unpacked = temp / "unpacked"
        unpacked.mkdir()
        _emit(progress, 0.90, "باز کردن FFmpeg…")
        with zipfile.ZipFile(archive) as payload:
            for member in payload.infolist():
                if member.is_dir():
                    continue
                name = member.filename.replace("\\", "/")
                base = name.rsplit("/", 1)[-1]
                lowered = base.lower()
                if lowered not in KEEP and not lowered.startswith(LICENCE_PREFIXES):
                    continue
                with payload.open(member) as source, open(unpacked / base, "wb") as sink:
                    shutil.copyfileobj(source, sink, 1024 * 512)
        exe = unpacked / "ffmpeg.exe"
        return (temp, exe) if exe.is_file() else None
    except (OSError, ValueError, zipfile.BadZipFile):
        shutil.rmtree(temp, ignore_errors=True)
        return None


def install_ffmpeg(target: Path, progress: Progress = None) -> tuple[bool, str]:
    """Install FFmpeg into ``<target>/ffmpeg/bin``.

    ``False`` comes with a short reason: ``"download"`` when the network
    refused the file, ``"copy"`` when the file could not be written.
    """
    target = Path(target)
    if find_ffmpeg(target) is not None:
        _emit(progress, 1.0, "FFmpeg")
        return True, ""

    source = _try_winget(progress)
    if source is not None:
        _emit(progress, 0.80, "کپی FFmpeg…")
        if _copy_binaries(source, target):
            _emit(progress, 1.0, "FFmpeg")
            return True, ""
        return False, "copy"

    bundle = _download_bundle(progress)
    if bundle is None:
        return False, "download"
    temp, exe = bundle
    try:
        _emit(progress, 0.94, "کپی FFmpeg…")
        if not _copy_binaries(exe, target):
            return False, "copy"
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    _emit(progress, 1.0, "FFmpeg")
    return True, ""
