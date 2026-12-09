"""Uninstaller: confirm, close cbnLoad, remove shortcuts, files and registry.

Built as its own small exe and copied into the install folder, so Windows'
"Apps & features" can remove cbnLoad without an administrator prompt.

    uninstall.exe            ask (with a checkbox-free Yes/No dialog)
    uninstall.exe /S         silent, keeps %APPDATA%\\cbnLoad settings
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "cbnLoad"


def _message(text: str, title: str, kind: int) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, title, kind)


def _desktop() -> Path:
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


def _start_menu() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _unregister() -> None:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Uninstall\cbnLoad")
    except OSError:
        pass


def _stop_app() -> None:
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         f"Get-Process -Name '{APP_NAME}' -ErrorAction SilentlyContinue | "
         f"Stop-Process -Force -ErrorAction SilentlyContinue"],
        creationflags=0x08000000, check=False,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    silent = "/S" in argv or "--silent" in argv
    folder = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    manifest = {}
    if (folder / "install.json").exists():
        try:
            manifest = json.loads((folder / "install.json").read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    if not silent:
        answer = _message(
            f"{APP_NAME} حذف شود؟\n\nپوشه‌ی نصب: {folder}\n\n"
            "تنظیمات و تاریخچه‌ی دانلود در %APPDATA%\\cbnLoad باقی می‌مانند.",
            f"حذف {APP_NAME}", 0x00000004 | 0x00000020 | 0x00000100)
        if answer != 6:          # IDYES
            return 0

    _stop_app()

    for link in (_desktop() / f"{APP_NAME}.lnk",
                 _start_menu() / APP_NAME / f"{APP_NAME}.lnk",
                 _start_menu() / f"{APP_NAME}.lnk"):
        try:
            link.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        shutil_rmtree_empty(_start_menu() / APP_NAME)
    except Exception:
        pass

    _unregister()
    _schedule_removal(folder)
    if not silent:
        _message(f"{APP_NAME} حذف شد.", f"حذف {APP_NAME}", 0x00000040)
    return 0


def _schedule_removal(folder: Path) -> None:
    """Delete the install folder after this exe has exited.

    The uninstaller lives inside the tree it removes, so the deletion has to
    happen in a detached shell once the file handle is gone. ``timeout`` needs a
    console, hence the ping-based wait, and the loop retries while the
    bootloader is still cleaning up its temporary copy.
    """
    temp = Path(os.environ.get("TEMP") or str(Path.home())) / "cbnload-uninstall.cmd"
    target = str(folder)
    temp.write_text(
        "@echo off\r\n"
        "ping -n 3 127.0.0.1 >nul\r\n"
        "for /l %%i in (1,1,12) do (\r\n"
        f'  if not exist "{target}" goto done\r\n'
        f'  rmdir /s /q "{target}" 2>nul\r\n'
        "  ping -n 2 127.0.0.1 >nul\r\n"
        ")\r\n"
        ":done\r\n"
        'del "%~f0"\r\n',
        encoding="utf-8",
    )
    subprocess.Popen(
        ["cmd.exe", "/c", "start", "/min", "", str(temp)],
        creationflags=0x08000000,  # CREATE_NO_WINDOW
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def shutil_rmtree_empty(path: Path) -> None:
    try:
        path.rmdir()
    except OSError:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
