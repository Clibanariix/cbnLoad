"""Build a standalone Windows executable with PyInstaller.

    python tools/build_exe.py

Produces ``dist/exe/cbnLoad.exe`` (one file, no console window). FFmpeg is not
bundled: the app auto-detects it, or you point Settings -> Tools at it.
"""
from __future__ import annotations

import os
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
SEP = ";" if os.name == "nt" else ":"


def main() -> int:
    try:
        import PyInstaller.__main__ as pyinstaller
    except ImportError:
        print("PyInstaller is missing — run: pip install pyinstaller", file=sys.stderr)
        return 1

    # --name keeps a running cbnLoad.exe from blocking the build: build a
    # second binary under another name and the old one can be replaced later.
    name = "cbnLoad"
    dist = ROOT / "dist" / "exe"
    for index, value in enumerate(sys.argv[1:]):
        if value == "--name" and index + 2 <= len(sys.argv[1:]):
            name = sys.argv[1:][index + 1]
        elif value.startswith("--name="):
            name = value.split("=", 1)[1]
        elif value == "--distpath" and index + 2 <= len(sys.argv[1:]):
            dist = ROOT / sys.argv[1:][index + 1]
        elif value.startswith("--distpath="):
            dist = ROOT / value.split("=", 1)[1]

    icon = ROOT / "cbnload" / "assets" / "logo.ico"
    assets = ROOT / "cbnload" / "assets"
    args = [
        str(ROOT / "run.py"),
        "--name", name,
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--distpath", str(dist),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        # Every site extractor and its data files must survive the freeze.
        "--collect-submodules", "yt_dlp",
        "--collect-all", "curl_cffi",
        "--hidden-import", "socks",
    ]
    if icon.exists():
        args += ["--icon", str(icon)]
    if assets.exists():
        args += ["--add-data", f"{assets}{SEP}cbnload/assets"]

    print("pyinstaller", " ".join(args))
    pyinstaller.run(args)
    target = dist / (f"{name}.exe" if os.name == "nt" else name)
    if not target.exists():
        print("build finished but the executable is missing", file=sys.stderr)
        return 2
    print(f"built {target} · {target.stat().st_size / (1024 * 1024):.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
