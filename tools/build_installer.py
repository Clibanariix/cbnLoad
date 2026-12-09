"""Build the single-file Windows installer.

    python tools/build_installer.py

Steps: build the lean app folder, build the uninstaller, pack both into
``payload.zip`` (LZMA), then freeze the animated setup around it.

Output: ``dist/v4/cbnLoad-Setup-<version>.exe`` — one file to hand to people,
which installs anywhere they choose and registers itself in Apps & features.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from installer import SETUP_VERSION  # noqa: E402
from tools import build_app  # noqa: E402

SEP = ";" if os.name == "nt" else ":"
WORK = ROOT / "build" / "v4"
DIST = ROOT / "dist" / "v4"
NAME = "cbnLoad"


def _pyinstaller() -> "object":
    import PyInstaller.__main__ as pyinstaller
    return pyinstaller


def build_uninstaller() -> pathlib.Path:
    target = WORK / "bin" / "uninstall.exe"
    icon = ROOT / "cbnload" / "assets" / "logo.ico"
    args = [
        str(ROOT / "installer" / "uninstall.py"),
        "--name", "uninstall",
        "--onefile", "--windowed", "--noconfirm", "--clean",
        "--distpath", str(WORK / "bin"),
        "--workpath", str(ROOT / "build" / "pyinstaller-uninstall"),
        "--specpath", str(ROOT / "build"),
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
    ]
    if icon.exists():
        args += ["--icon", str(icon)]
    _pyinstaller().run(args)
    if not target.exists():
        raise SystemExit("uninstaller build failed")
    print(f"uninstaller {target.stat().st_size / (1024 * 1024):.1f} MB")
    return target


def build_payload(app_folder: pathlib.Path, uninstaller: pathlib.Path) -> pathlib.Path:
    payload = WORK / "payload.zip"
    payload.parent.mkdir(parents=True, exist_ok=True)
    print("packing payload …")
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_LZMA) as archive:
        for path in sorted(app_folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(app_folder).as_posix())
        archive.write(uninstaller, "uninstall.exe")
    print(f"payload {payload.stat().st_size / (1024 * 1024):.1f} MB")
    return payload


def build_setup(payload: pathlib.Path) -> pathlib.Path:
    assets = WORK / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for name in ("logo.png", "logo.ico", "complete.wav", "all_done.wav"):
        source = ROOT / "cbnload" / "assets" / name
        if source.exists():
            shutil.copy2(source, assets / name)

    icon = assets / "logo.ico"
    exe_name = f"cbnLoad-Setup-{SETUP_VERSION}"
    args = [
        str(ROOT / "installer" / "app.py"),
        "--name", exe_name,
        "--onefile", "--windowed", "--noconfirm", "--clean", "--noupx",
        "--distpath", str(DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller-setup"),
        "--specpath", str(ROOT / "build"),
        "--add-data", f"{payload}{SEP}.",
        "--add-data", f"{assets}{SEP}assets",
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "numpy",
        "--exclude-module", "yt_dlp",
        "--exclude-module", "requests",
        "--exclude-module", "PIL",
        "--exclude-module", "PySide6.QtNetwork",
        "--exclude-module", "PySide6.QtSvg",
        "--exclude-module", "PySide6.QtPrintSupport",
        "--version-file", str(_setup_version_file()),
    ]
    if icon.exists():
        args += ["--icon", str(icon)]
    print("building setup …")
    _pyinstaller().run(args)

    target = DIST / f"{exe_name}.exe"
    if not target.exists():
        raise SystemExit("setup build failed")
    print(f"setup {target} · {target.stat().st_size / (1024 * 1024):.1f} MB")
    return target


def _setup_version_file() -> pathlib.Path:
    build_app.VERSION = SETUP_VERSION
    return build_app.write_version_file(ROOT / "build" / "setup_version_info.txt")


def main() -> int:
    app_folder = build_app.build()
    uninstaller = build_uninstaller()
    payload = build_payload(app_folder, uninstaller)
    target = build_setup(payload)
    print(f"\\nready: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
