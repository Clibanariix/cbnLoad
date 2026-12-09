"""What the setup actually does on disk, kept out of the widgets.

Per-user install (no administrator prompt): files land in the chosen folder,
shortcuts and the Add/Remove Programs entry are created for the current user
only, and an uninstaller is written next to the program.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "cbnLoad"
PUBLISHER = "cbnLoad"
REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\cbnLoad"
CREATE_NO_WINDOW = 0x08000000


def default_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Programs" / APP_NAME


def payload_path() -> Path:
    from . import base_dir
    return Path(base_dir()) / "payload.zip"


def _run(*args: str) -> None:
    subprocess.run(args, check=False, creationflags=CREATE_NO_WINDOW,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_shortcut(link: Path, target: Path, workdir: Path, icon: Path,
                  description: str) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}');"
        "$s.TargetPath = '{target}';"
        "$s.WorkingDirectory = '{work}';"
        "$s.IconLocation = '{icon}';"
        "$s.Description = '{desc}';"
        "$s.Save()"
    ).format(link=link, target=target, work=str(workdir), icon=icon,
             desc=description.replace("'", "''"))
    _run("powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle",
         "Hidden", "-Command", script)


def desktop_dir() -> Path:
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        value, _ = winreg.QueryValueEx(key, "Desktop")
        winreg.CloseKey(key)
        return Path(os.path.expandvars(value))
    except Exception:
        return Path.home() / "Desktop"


def start_menu_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def register_install(target: Path, version: str, size_kb: int) -> None:
    import winreg
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH)
    values = {
        "DisplayName": f"{APP_NAME} {version}",
        "DisplayVersion": version,
        "Publisher": PUBLISHER,
        "InstallLocation": str(target),
        "DisplayIcon": str(target / f"{APP_NAME}.exe"),
        "UninstallString": f'"{target / "uninstall.exe"}"',
        "QuietUninstallString": f'"{target / "uninstall.exe"}" /S',
        "NoModify": 1,
        "NoRepair": 1,
        "EstimatedSize": int(size_kb),
    }
    for name, value in values.items():
        winreg.SetValueEx(key, name, 0,
                          winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ,
                          value)
    winreg.CloseKey(key)


def unregister_install() -> None:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_PATH)
    except OSError:
        pass


def app_running(target: Path) -> bool:
    """True when the exe in this folder is already open (files would be locked)."""
    exe = target / f"{APP_NAME}.exe"
    if not exe.exists():
        return False
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             f"Get-Process -Name '{APP_NAME}' -ErrorAction SilentlyContinue | "
             f"Where-Object {{ $_.Path -eq '{exe}' }} | Measure-Object | "
             f"Select-Object -ExpandProperty Count"],
            capture_output=True, text=True, creationflags=CREATE_NO_WINDOW,
        ).stdout.strip()
        return out not in ("", "0")
    except Exception:
        return False


@dataclass
class Plan:
    target: Path
    version: str
    desktop_shortcut: bool = True
    start_menu_shortcut: bool = True
    launch_after: bool = True
    steps: list[str] = field(default_factory=list)


class InstallError(RuntimeError):
    pass


def install(plan: Plan, progress=None, step=None) -> int:
    """Run the plan. ``progress`` gets (fraction, current file), ``step`` an index."""
    target = plan.target
    payload = payload_path()
    if not payload.exists():
        raise InstallError("payload.zip is missing from the setup")

    def note(index: int) -> None:
        if step:
            step(index)

    note(0)
    target.mkdir(parents=True, exist_ok=True)

    note(1)
    with zipfile.ZipFile(payload) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        total = sum(max(1, m.file_size) for m in members) or 1
        done = 0
        for member in members:
            name = member.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                continue
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(destination, "wb") as sink:
                shutil.copyfileobj(source, sink, 1024 * 512)
            done += max(1, member.file_size)
            if progress:
                progress(min(1.0, done / total * 0.86), name)

    exe = target / f"{APP_NAME}.exe"
    icon = target / "assets" / "logo.ico"
    if not icon.exists():
        icon = target / f"{APP_NAME}.exe"

    note(2)
    if plan.desktop_shortcut:
        make_shortcut(desktop_dir() / f"{APP_NAME}.lnk", exe, target, icon,
                      "cbnLoad — media downloader")
        if progress:
            progress(0.90, "desktop shortcut")
    if plan.start_menu_shortcut:
        make_shortcut(start_menu_dir() / APP_NAME / f"{APP_NAME}.lnk", exe, target,
                      icon, "cbnLoad — media downloader")
        if progress:
            progress(0.94, "start menu shortcut")

    # uninstall.exe ships inside the payload, so it is already in place.
    note(3)
    size_kb = sum(f.stat().st_size for f in target.rglob("*") if f.is_file()) // 1024
    register_install(target, plan.version, size_kb)

    manifest = {
        "version": plan.version,
        "installed_to": str(target),
        "desktop_shortcut": plan.desktop_shortcut,
        "start_menu_shortcut": plan.start_menu_shortcut,
    }
    (target / "install.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    if progress:
        progress(1.0, "done")
    return 0


def launch(target: Path) -> None:
    exe = target / f"{APP_NAME}.exe"
    if not exe.exists():
        return
    try:
        subprocess.Popen([str(exe)], cwd=str(target), close_fds=True,
                         creationflags=CREATE_NO_WINDOW)
    except Exception:
        pass
