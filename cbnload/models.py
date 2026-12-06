"""Data models for downloads, queues and schedules."""
from __future__ import annotations

import os
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# Task status values
QUEUED = "Queued"
RUNNING = "Running"
PAUSED = "Paused"
DONE = "Done"
FAILED = "Failed"
CANCELLED = "Cancelled"
SCHEDULED = "Scheduled"
ANALYZING = "Analyzing"

ACTIVE_STATUSES = (QUEUED, RUNNING, ANALYZING)

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(value: str, fallback: str = "Untitled", limit: int = 140) -> str:
    value = _UNSAFE.sub("_", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip(" .")
    # Windows reserved device names
    if value.split(".")[0].upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        value = "_" + value
    return value[:limit].strip(" .") or fallback


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def human_size(num: float | int | None) -> str:
    if not num or num < 0:
        return "—"
    num = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


def human_speed(bps: float | int | None) -> str:
    if not bps or bps <= 0:
        return "—"
    return human_size(bps) + "/s"


def human_eta(seconds: float | int | None) -> str:
    if seconds is None or seconds <= 0 or seconds > 86400 * 7:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m"


@dataclass
class Task:
    url: str
    title: str = ""
    kind: str = "auto"                  # auto | video | audio | file | playlist_item
    queue_id: str = "default"
    folder: str = ""
    filename: str = ""
    quality: int = 1080
    audio_only: bool = False
    subtitles: str = "off"
    audio_language: str = "original"
    save_description: bool = False
    save_metadata: bool = False
    immediate: bool = False

    id: str = field(default_factory=new_id)
    status: str = QUEUED
    progress: float = 0.0
    downloaded: int = 0
    total: int = 0
    speed: float = 0.0
    eta: float = 0.0
    error: str = ""
    output: str = ""
    engine: str = ""
    playlist: str = ""
    index: int = 0
    thumbnail: str = ""
    duration: float = 0.0
    uploader: str = ""
    description: str = ""
    checksum: str = ""
    created: float = field(default_factory=time.time)
    started: float = 0.0
    finished: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Task":
        known = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
        clean = {k: v for k, v in (raw or {}).items() if k in known}
        return cls(**clean)

    @property
    def display_title(self) -> str:
        return self.title or self.url

    def target_dir(self, fallback: str) -> str:
        folder = self.folder or fallback
        os.makedirs(folder, exist_ok=True)
        return folder

    def out_template(self, fallback_name: str, fallback_ext: str = "%(ext)s") -> str:
        name = self.filename or fallback_name
        if "%(" not in name and "." not in name:
            name = f"{name}.{fallback_ext}"
        return os.path.join(self.target_dir(""), name) if self.folder else name


@dataclass
class DownloadQueue:
    name: str = "Default"
    id: str = field(default_factory=new_id)
    max_concurrent: int = 3
    priority: int = 5
    paused: bool = False
    enabled: bool = True
    created: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "DownloadQueue":
        known = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in (raw or {}).items() if k in known})


@dataclass
class Schedule:
    name: str = "Scheduled batch"
    at: str = ""                         # ISO local datetime
    queue_id: str = "default"
    task: Dict[str, Any] = field(default_factory=dict)
    repeat: str = "once"                 # once | daily | weekdays
    enabled: bool = True
    id: str = field(default_factory=new_id)
    last_run: float = 0.0
    next_run: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Schedule":
        known = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in (raw or {}).items() if k in known})


DEFAULT_QUEUES: List[DownloadQueue] = [
    DownloadQueue(name="Default", id="default", max_concurrent=3, priority=5),
    DownloadQueue(name="Priority", id="priority", max_concurrent=5, priority=9),
    DownloadQueue(name="Night Queue", id="night", max_concurrent=2, priority=2),
]


def default_folders(root: str) -> Dict[str, str]:
    return {
        "video": os.path.join(root, "Video"),
        "audio": os.path.join(root, "Audio"),
        "file": os.path.join(root, "Files"),
        "playlist": os.path.join(root, "Playlists"),
    }
