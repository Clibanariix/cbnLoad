"""Browser cookie discovery for signed-in media downloads.

yt-dlp can read Chrome, Edge and Firefox cookies by itself, but the Firefox
family has more members than yt-dlp knows about — Zen, LibreWolf, Waterfox,
Floorp all store an ordinary Firefox ``cookies.sqlite`` with plain values. This
module finds those profiles, copies the database (browsers keep it locked),
pulls the Google/YouTube rows and writes a Netscape ``cookies.txt`` that the
engine can feed to yt-dlp.

Nothing leaves the machine: the file is written to the temp folder and only
ever read by the download engine.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

# Browser key -> folders (relative to %APPDATA%) that may hold profiles.
_FIREFOX_ROOTS: dict[str, tuple[str, ...]] = {
    "firefox": ("Mozilla/Firefox",),
    "zen": ("zen", "Zen"),
    "librewolf": ("librewolf", "LibreWolf"),
    "waterfox": ("Waterfox",),
    "floorp": ("Floorp",),
}
_FIREFOX_FAMILY = tuple(_FIREFOX_ROOTS)

_COOKIE_DOMAINS = ("youtube.com", "google.com", "googlevideo.com", "ytimg.com")

# A signed-in YouTube session always carries one of these.
_LOGIN_NAMES = {
    "SID", "__Secure-1PSID", "__Secure-3PSID", "SAPISID", "APISID", "SSID",
    "HSID", "LOGIN_INFO", "__Secure-1PAPISID", "__Secure-3PAPISID",
}

# The cookies YouTube actually reads. A whole Zen/Chrome profile hands over
# 300+ Google cookies (~240 KB); sent on the youtubei POST they overflow the
# request and YouTube answers "413 Request Entity Too Large" (or curl 55 when
# a browser fingerprint is applied), which looks exactly like a broken site.
# Trimming to this set keeps the session and the request small.
_YOUTUBE_COOKIES = {
    "SID", "HSID", "SSID", "APISID", "SAPISID", "SIDCC",
    "__Secure-1PSID", "__Secure-3PSID", "__Secure-1PAPISID",
    "__Secure-3PAPISID", "__Secure-1PSIDTS", "__Secure-3PSIDTS",
    "__Secure-1PSIDCC", "__Secure-3PSIDCC", "__Secure-ROLLOUT_TOKEN",
    "LOGIN_INFO", "PREF", "YSC", "CONSENT", "SOCS",
    "VISITOR_INFO1_LIVE", "VISITOR_INFO1_LIVE__k", "VISITOR_PRIVATE_DATA",
    "__Secure-YEC", "__Secure-YENID",
}

_GOOGLE_HOSTS = ("youtube.com", "google.com", "googlevideo.com", "ytimg.com",
                 "googleusercontent.com", "ggpht.com")


def _google_host(host: str) -> bool:
    name = str(host or "").lower().lstrip(".")
    return any(name == h or name.endswith("." + h) for h in _GOOGLE_HOSTS)


def _keep_line(line: str) -> bool:
    """Drop Google cookies YouTube never looks at; keep every other site."""
    parts = line.split("\t")
    if len(parts) < 7:
        return False
    host, name = parts[0], parts[5]
    if not _google_host(host):
        return True
    return name in _YOUTUBE_COOKIES


def _fix_expiry(line: str) -> str:
    """Some profiles store expiry in milliseconds; Netscape wants seconds."""
    parts = line.split("\t")
    if len(parts) >= 7 and parts[4].isdigit() and int(parts[4]) > 10 ** 11:
        parts[4] = str(int(parts[4]) // 1000)
        return "\t".join(parts)
    return line


def prune_file(path: str) -> str:
    """Trim an oversized cookies.txt to the YouTube session it needs.

    Returns the path to use: a trimmed copy when something had to go, the
    original otherwise. Non-Google rows are always kept, so a file exported
    for other sites keeps working.
    """
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return path
    lines = text.splitlines()
    kept = ["# Netscape HTTP Cookie File", "# Trimmed by cbnLoad."]
    dropped = 0
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        if _keep_line(line):
            kept.append(_fix_expiry(line))
        else:
            dropped += 1
    if not dropped:
        return path
    target = Path(path).with_name(Path(path).stem + "-trimmed.txt")
    try:
        target.write_text("\n".join(kept) + "\n", encoding="utf-8")
    except OSError:
        return path
    return str(target)

_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, str]] = {}


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def _profiles(root: Path, depth: int = 3) -> List[Path]:
    """Every ``cookies.sqlite`` under a browser folder."""
    found: List[Path] = []
    if not root.exists():
        return found
    base_depth = len(root.parts)
    for current, dirs, files in os.walk(root):
        here = Path(current)
        if len(here.parts) - base_depth > depth:
            dirs[:] = []
            continue
        if "cookies.sqlite" in files:
            found.append(here / "cookies.sqlite")
    return found


def _family_roots(key: str) -> List[Path]:
    folders = _FIREFOX_ROOTS.get(key.lower(), ())
    base = _appdata()
    return [base / folder for folder in folders]


def _login_score(db: Path) -> Tuple[int, float]:
    """How signed-in the profile is, plus how recently it was used."""
    try:
        copy = Path(tempfile.mkstemp(prefix="cbnload-ck-", suffix=".sqlite")[1])
    except OSError:
        return 0, 0.0
    try:
        shutil.copy2(db, copy)
        connection = sqlite3.connect(f"file:{copy}?mode=ro", uri=True, timeout=3)
        try:
            rows = connection.execute(
                "select name from moz_cookies where host like '%youtube.com'"
                " or host like '%google.com'"
            ).fetchall()
        finally:
            connection.close()
        score = sum(1 for (name,) in rows if str(name) in _LOGIN_NAMES)
        return score, db.stat().st_mtime
    except (OSError, sqlite3.Error):
        return 0, 0.0
    finally:
        try:
            os.unlink(copy)
        except OSError:
            pass


def _write_netscape(db: Path, target: Path) -> int:
    """Copy the Google/YouTube rows of one profile into a cookies.txt."""
    handle_fd, temp_name = tempfile.mkstemp(prefix="cbnload-db-", suffix=".sqlite")
    os.close(handle_fd)
    temp_db = Path(temp_name)
    try:
        shutil.copy2(db, temp_db)
        connection = sqlite3.connect(f"file:{temp_db}?mode=ro", uri=True, timeout=3)
        try:
            rows = connection.execute(
                "select host, path, isSecure, expiry, name, value from moz_cookies"
                " where host like '%youtube.com' or host like '%google.com'"
                " or host like '%googlevideo.com' or host like '%ytimg.com'"
            ).fetchall()
        finally:
            connection.close()
    finally:
        try:
            os.unlink(temp_db)
        except OSError:
            pass

    lines = [
        "# Netscape HTTP Cookie File",
        "# Written by cbnLoad from a local browser profile.",
        "",
    ]
    now = time.time()
    count = 0
    for host, path, secure, expiry, name, value in rows:
        host = str(host or "")
        if not host:
            continue
        expiry = int(expiry or 0)
        if expiry and expiry < now:
            continue            # already-expired session cookies are noise
        if name not in _YOUTUBE_COOKIES:
            continue            # YouTube ignores it; the header only gets fatter
        if expiry > 10 ** 11:
            expiry //= 1000     # milliseconds -> seconds
        flag = "TRUE" if host.startswith(".") else "FALSE"
        lines.append("\t".join((
            host, flag, str(path or "/"),
            "TRUE" if secure else "FALSE",
            str(expiry or 0), str(name or ""), str(value or ""),
        )))
        count += 1
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return count


def candidates(choice: str = "auto") -> List[Tuple[str, Path]]:
    """(browser key, cookies.sqlite) pairs worth looking at."""
    key = str(choice or "auto").strip().lower()
    keys: Iterable[str] = _FIREFOX_FAMILY if key in ("", "auto") else (key,)
    found: List[Tuple[str, Path]] = []
    seen: set[str] = set()
    for name in keys:
        for root in _family_roots(name):
            for db in _profiles(root):
                # Windows folder names are case-insensitive, so ``zen`` and
                # ``Zen`` resolve to the same profile — count it once.
                key = str(db).lower()
                if key in seen:
                    continue
                seen.add(key)
                found.append((name, db))
    return found


def resolve(choice: str = "auto") -> Tuple[Optional[str], str]:
    """Path to a fresh cookies.txt plus a one-line human status.

    ``choice`` is a browser key (``zen``, ``firefox`` …) or ``auto`` to scan the
    whole Firefox family and use the profile with the strongest Google session.
    Returns ``(None, message)`` when nothing usable is installed.
    """
    key = str(choice or "auto").strip().lower()
    if key in ("", "off", "none"):
        return None, "Cookies are off."
    options = candidates(key)
    if not options:
        label = "a Firefox-family profile" if key == "auto" else key.capitalize()
        return None, (f"No {label} cookies found. Open the browser, sign in to "
                      "YouTube, then look again.")

    scored = sorted(((_login_score(db), name, db) for name, db in options),
                    key=lambda item: (item[0][0], item[0][1]), reverse=True)
    (score, mtime), name, db = scored[0]
    if score <= 0:
        return None, (f"The {name.capitalize()} profile has no YouTube sign-in. "
                      "Log in to YouTube in that browser and look again.")

    stamp = max(mtime, os.path.getmtime(db))
    with _LOCK:
        cached = _CACHE.get(key)
        target = Path(tempfile.gettempdir()) / "cbnload-cookies" / f"{key}.txt"
        if cached and cached[0] >= stamp and Path(cached[1]).is_file():
            return cached[1], f"Cookies ready · {name.capitalize()} profile."
        try:
            count = _write_netscape(db, target)
        except (OSError, sqlite3.Error) as exc:
            return None, f"Could not read {name.capitalize()} cookies: {exc}"
        if count <= 0:
            return None, (f"No Google cookies in the {name.capitalize()} profile. "
                          "Sign in to YouTube there first.")
        _CACHE[key] = (stamp, str(target))
        return str(target), f"Cookies ready · {name.capitalize()} profile · {count} rows."


def describe() -> str:
    """Short summary of what is installed, for the settings page."""
    parts: List[str] = []
    for name in _FIREFOX_FAMILY:
        found = sum(len(_profiles(root)) for root in _family_roots(name))
        if found:
            parts.append(f"{name.capitalize()} ({found})")
    return ", ".join(parts)


def youtube_url() -> str:
    return "https://www.youtube.com/"
