"""Build the v4 app: one lean folder instead of a 100 MB self-unpacking exe.

    python tools/build_app.py

``dist/v4/app/cbnLoad/cbnLoad.exe`` starts almost instantly because nothing has
to be unpacked into %TEMP% on every launch (that is what onefile does), and the
installer ships the folder as a compressed payload.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cbnload import VERSION  # noqa: E402

SEP = ";" if os.name == "nt" else ":"
APP_DIST = ROOT / "dist" / "v4" / "app"
NAME = "cbnLoad"

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({a[0]}, {a[1]}, {a[2]}, 0),
    prodvers=({a[0]}, {a[1]}, {a[2]}, 0),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'cbnLoad'),
      StringStruct('FileDescription', 'cbnLoad media downloader'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'cbnLoad'),
      StringStruct('LegalCopyright', 'cbnLoad'),
      StringStruct('OriginalFilename', 'cbnLoad.exe'),
      StringStruct('ProductName', 'cbnLoad'),
      StringStruct('ProductVersion', '{v}')
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""

# Qt modules and stdlib corners this app never imports. Dropping them keeps the
# payload small without touching what the UI actually loads.
EXCLUDES = (
    # numpy arrives through a library's optional import; nothing here uses it,
    # and it costs ~23 MB. secretstorage is yt-dlp's Linux keyring backend.
    "numpy", "secretstorage",
    "tkinter", "unittest", "pydoc", "pdb", "doctest", "lib2to3", "distutils",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
    "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtPositioning", "PySide6.QtSerialPort", "PySide6.QtSensors",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtDesigner",
)

PRUNE = (
    # Software OpenGL is only needed by QtQuick/OpenGL, both excluded above.
    "PySide6/opengl32sw.dll",
    "PySide6/translations",
    "PySide6/qml",
    "PySide6/plugins/sqldrivers",
    "PySide6/plugins/multimedia",
    "PySide6/plugins/generic",
    "PySide6/plugins/networkinformation",
    "PySide6/plugins/tls",
)


def write_version_file(destination: pathlib.Path) -> pathlib.Path:
    parts = [int(p) for p in VERSION.split(".")[:3]]
    parts += [0] * (3 - len(parts))
    destination.write_text(
        VERSION_INFO.format(a=parts, v=VERSION), encoding="utf-8")
    return destination


def build() -> pathlib.Path:
    try:
        import PyInstaller.__main__ as pyinstaller
    except ImportError:
        raise SystemExit("PyInstaller is missing — run: pip install pyinstaller")

    icon = ROOT / "cbnload" / "assets" / "logo.ico"
    assets = ROOT / "cbnload" / "assets"
    version_file = write_version_file(ROOT / "build" / "version_info.txt")

    args = [
        str(ROOT / "run.py"),
        "--name", NAME,
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--noupx",
        "--distpath", str(APP_DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller4"),
        "--specpath", str(ROOT / "build"),
        "--version-file", str(version_file),
        # yt-dlp discovers extractors lazily, curl_cffi ships native libraries.
        "--collect-submodules", "yt_dlp",
        "--collect-all", "curl_cffi",
        "--hidden-import", "socks",
        "--add-data", f"{assets}{SEP}cbnload/assets",
    ]
    for module in EXCLUDES:
        args += ["--exclude-module", module]
    if icon.exists():
        args += ["--icon", str(icon)]

    print("pyinstaller", " ".join(args[:8]), "…")
    pyinstaller.run(args)

    folder = APP_DIST / NAME
    internal = folder / "_internal"
    for relative in PRUNE:
        target = internal / relative
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink(missing_ok=True)
    # Optional Pillow codecs: the app only ever decodes PNG/ICO itself.
    for pattern in ("PIL/_avif*", "PIL/_webp*"):
        for stray in internal.glob(pattern):
            stray.unlink(missing_ok=True)
    for stray in internal.glob("numpy.libs/*"):
        stray.unlink(missing_ok=True)

    exe = folder / f"{NAME}.exe"
    if not exe.exists():
        raise SystemExit("build finished but cbnLoad.exe is missing")
    size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
    print(f"built {folder} · {size / (1024 * 1024):.1f} MB · exe "
          f"{exe.stat().st_size / (1024 * 1024):.1f} MB")
    return folder


if __name__ == "__main__":
    build()
