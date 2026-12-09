"""Application settings: typed defaults, atomic JSON persistence."""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List

from .paths import SETTINGS_FILE, default_download_dir


@dataclass
class ProxyConfig:
    enabled: bool = False
    kind: str = "http"          # http | socks5 | system
    host: str = "127.0.0.1"
    port: int = 8080
    username: str = ""
    password: str = ""

    def url(self) -> str:
        auth = ""
        if self.username:
            auth = self.username
            if self.password:
                auth += ":" + self.password
            auth += "@"
        scheme = "socks5h" if self.kind == "socks5" else "http"
        return f"{scheme}://{auth}{self.host}:{self.port}"

    @property
    def uses_system(self) -> bool:
        return self.kind == "system"


@dataclass
class Settings:
    # Appearance
    theme: str = "mocha"
    language: str = "fa"                 # fa | en

    # Storage
    download_dir: str = field(default_factory=lambda: str(default_download_dir()))
    temp_dir: str = ""

    # Download engine
    concurrent_downloads: int = 3
    speed_limit_kbps: int = 0          # 0 = unlimited
    multipart_enabled: bool = True
    multipart_connections: int = 8
    retry_count: int = 3
    retry_delay: int = 4               # seconds, multiplied by attempt
    auto_resume: bool = True
    retry_failed_on_start: bool = False
    verify_integrity: bool = True
    deep_verify: bool = False
    save_description: bool = False
    save_metadata: bool = False
    default_quality: int = 1080
    # What to do when the site has no stream at the chosen height.
    # nearest: download the closest height · ask: pause and list the heights
    quality_fallback: str = "nearest"
    audio_only: bool = False
    subtitles: str = "off"             # see engines.SUBTITLE_LANGUAGES
    audio_language: str = "original"   # original | off | <language code>
    font_family: str = "Segoe UI"
    # aurora | waves | grid | orbits | stars | rain | ripples | nebula | snow |
    # bokeh | petals | silk | constellation | haze | off
    bg_animation: str = "aurora"
    ui_animations: bool = True         # click / press / page-transition feedback
    filename_template: str = "quality"  # plain | quality | uploader
    merge_container: str = "auto"      # auto | mp4 | mkv
    playlist_folder: bool = True
    max_playlist_items: int = 500

    # Media extractor (YouTube and friends)
    # Auto scans every Firefox-family profile (Zen, Firefox, LibreWolf…) and
    # uses the one with a live YouTube session.
    cookies_browser: str = "Auto"      # Auto | Off | Chrome | Edge | Firefox | Zen | …
    cookies_file: str = ""             # optional Netscape cookies.txt
    js_runtime: str = "auto"           # auto | off
    impersonate: bool = True           # uses curl-cffi when installed

    # Network
    proxy: ProxyConfig = field(default_factory=ProxyConfig)

    # Behaviour
    start_minimized: bool = False
    close_to_tray: bool = True
    notifications: bool = True
    play_sound: bool = True
    keep_history: bool = True
    history_limit: int = 500
    ffmpeg_dir: str = ""

    # Internal
    config_version: int = 4
    window_geometry: str = ""
    last_page: str = "home"

    # non persisted
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    # ---------------------------------------------------------------- helpers
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for f in fields(self):
            if f.name.startswith("_"):
                continue
            value = getattr(self, f.name)
            data[f.name] = asdict(value) if isinstance(value, ProxyConfig) else value
        return data

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Settings":
        inst = cls()
        try:
            raw_version = int((raw or {}).get("config_version", 0) or 0)
        except (TypeError, ValueError):
            raw_version = 0
        known = {f.name for f in fields(cls) if not f.name.startswith("_")}
        for key, value in (raw or {}).items():
            if key not in known:
                continue
            if key == "proxy" and isinstance(value, dict):
                proxy = ProxyConfig()
                for pk in vars(proxy):
                    if pk in value:
                        setattr(proxy, pk, value[pk])
                inst.proxy = proxy
            elif isinstance(getattr(inst, key), bool):
                if isinstance(value, bool):
                    setattr(inst, key, value)
            elif isinstance(getattr(inst, key), int):
                if isinstance(value, bool):
                    continue
                try:
                    setattr(inst, key, int(value))
                except (TypeError, ValueError):
                    continue
            elif isinstance(getattr(inst, key), str):
                if isinstance(value, (str, int, float)):
                    setattr(inst, key, str(value))
            else:
                try:
                    setattr(inst, key, value)
                except Exception:
                    pass
        # v4: the shipped typeface moved from the monospace default to a
        # normal UI face. Only untouched profiles are migrated — a font the
        # user picked on purpose stays put.
        if raw_version < 4 and inst.font_family in ("", "JetBrains Mono"):
            inst.font_family = "Segoe UI"
        inst.config_version = 4
        return inst

    def proxy_list(self) -> Dict[str, str] | None:
        if not self.proxy.enabled:
            return None
        if self.proxy.uses_system:
            from .netutil import system_proxy
            return system_proxy()[0]
        if not self.proxy.host:
            return None
        url = self.proxy.url()
        return {"http": url, "https": url}

    def ensure_download_dir(self) -> Path:
        target = Path(os.path.expandvars(self.download_dir)).expanduser()
        target.mkdir(parents=True, exist_ok=True)
        return target


class SettingsStore:
    """Thread-safe settings holder with debounced atomic saves."""

    def __init__(self, path: Path = SETTINGS_FILE) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._save_timer: threading.Timer | None = None
        self.settings = self.load()

    def load(self) -> Settings:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                return Settings.from_dict(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return Settings()

    def save_now(self) -> None:
        with self._lock:
            data = self.settings.to_dict()
            tmp = self.path.with_suffix(".json.tmp")
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def save(self, delay: float = 0.4) -> None:
        with self._lock:
            if self._save_timer is not None:
                self._save_timer.cancel()
            self._save_timer = threading.Timer(delay, self.save_now)
            self._save_timer.daemon = True
            self._save_timer.start()
