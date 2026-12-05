"""yt-dlp driven media downloads.

Handles format selection, audio extraction, subtitles, playlists sideload
and the description/metadata sidecar files. Every failure is surfaced with
the extractor's own message instead of a generic error.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import yt_dlp

from ..logger import log
from ..models import safe_name

ProgressFn = Callable[[int, int, float, float], None]

_SUBTITLE_LANGS = {"English": ["en", "en-US", "en-GB"], "Persian": ["fa", "fa-IR"]}
_AUDIO_FORMATS = ("mp3", "m4a", "opus", "flac", "wav")


class _Logger:
    def __init__(self, sink: Optional[Callable[[str], None]] = None) -> None:
        self.sink = sink

    def debug(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        if self.sink:
            self.sink(f"yt-dlp warning: {message}")

    def error(self, message: str) -> None:
        if self.sink:
            self.sink(f"yt-dlp error: {message}")


def _has_video(fmt: Dict[str, Any]) -> bool:
    return bool(fmt.get("vcodec") and fmt.get("vcodec") != "none")


def _has_audio(fmt: Dict[str, Any]) -> bool:
    return bool(fmt.get("acodec") and fmt.get("acodec") != "none")


def _height(fmt: Dict[str, Any]) -> int:
    try:
        return int(fmt.get("height") or 0)
    except (TypeError, ValueError):
        return 0


def _score(fmt: Dict[str, Any]) -> tuple:
    return (
        _height(fmt),
        float(fmt.get("fps") or 0),
        float(fmt.get("tbr") or 0),
        1 if fmt.get("ext") == "mp4" else 0,
    )


def choose_format(info: Dict[str, Any], max_height: int) -> tuple[str, Optional[str], str, bool]:
    """Return (format_selector, merge_container, label, expect_audio)."""
    formats = [f for f in (info.get("formats") or []) if f.get("format_id")]
    videos = [f for f in formats if _has_video(f)]
    audios = [f for f in formats if _has_audio(f) and not _has_video(f)]

    within = [f for f in videos if not _height(f) or _height(f) <= max_height]
    if not within:
        heights = [_height(f) for f in videos if _height(f)]
        if heights:
            raise RuntimeError(
                f"No video format at or below {max_height}p. Lowest available is {min(heights)}p."
            )
        within = videos

    video_only = [f for f in within if not _has_audio(f)]
    if video_only and audios:
        best_video = max(video_only, key=_score)
        best_audio = max(
            audios,
            key=lambda f: (float(f.get("abr") or 0), float(f.get("tbr") or 0),
                           1 if f.get("ext") == "m4a" else 0),
        )
        v_ext = (best_video.get("ext") or "").lower()
        a_ext = (best_audio.get("ext") or "").lower()
        v_codec = (best_video.get("vcodec") or "").lower()
        a_codec = (best_audio.get("acodec") or "").lower()
        mp4_video = ("avc1", "h264", "av01", "hev1", "hvc1", "mp4v", "vp09")
        mp4_audio = ("mp4a", "aac", "alac", "ac-3", "ec-3", "mp3")
        compatible = (v_ext == "mp4" and a_ext == "m4a"
                      and v_codec.startswith(mp4_video) and a_codec.startswith(mp4_audio))
        container = "mp4" if compatible else "mkv"
        label = f"{_height(best_video)}p"
        return f"{best_video['format_id']}+{best_audio['format_id']}", container, label, True

    progressive = [f for f in within if _has_audio(f)]
    if progressive:
        best = max(progressive, key=_score)
        label = f"{_height(best)}p" if _height(best) else "unknown resolution"
        return str(best["format_id"]), None, label, True

    if within:
        best = max(within, key=_score)
        label = f"{_height(best)}p video-only" if _height(best) else "video-only"
        return str(best["format_id"]), None, label, False

    raise RuntimeError("The site did not expose a usable video format for this URL.")


def _base_opts(proxies: Optional[dict], ffmpeg_dir: str, sink) -> Dict[str, Any]:
    opts: Dict[str, Any] = {
        "quiet": True,
        "no_warnings": False,
        "nocheckcertificate": False,
        "logger": _Logger(sink),
        "socket_timeout": 30,
        "extractor_retries": 5,
        "retries": 15,
        "fragment_retries": 25,
        "file_access_retries": 10,
        "noprogress": True,
        "ignoreerrors": False,
        "geo_bypass": True,
        "noplaylist": True,
    }
    if proxies:
        opts["proxy"] = proxies.get("https") or proxies.get("http")
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    return opts


def probe_media(url: str, proxies: Optional[dict] = None, ffmpeg_dir: str = "",
                sink=None) -> Dict[str, Any]:
    """Read metadata and formats without downloading."""
    opts = _base_opts(proxies, ffmpeg_dir, sink)
    opts.update({"skip_download": True, "noplaylist": True})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not isinstance(info, dict):
        raise RuntimeError("The site returned no media information.")
    if info.get("entries"):
        entries = [e for e in info.get("entries") or [] if e]
        if not entries:
            raise RuntimeError("This collection contains no downloadable videos.")
        info = entries[0]
    return info


def probe_playlist(url: str, proxies: Optional[dict] = None, ffmpeg_dir: str = "",
                   sink=None, limit: int = 500) -> Dict[str, Any]:
    opts = _base_opts(proxies, ffmpeg_dir, sink)
    opts.update({
        "extract_flat": True,
        "skip_download": True,
        "noplaylist": False,
        "ignoreerrors": True,
        "playlistend": limit,
    })
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not isinstance(info, dict):
        raise RuntimeError("The site returned no collection information.")
    return info


def _entry_url(entry: Dict[str, Any]) -> Optional[str]:
    for key in ("webpage_url", "original_url", "url"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            value = value.strip()
            if value.startswith("http://") or value.startswith("https://"):
                return value
            if value.startswith("//"):
                return "https:" + value
    extractor = str(entry.get("ie_key") or entry.get("extractor_key") or "").lower()
    if entry.get("id") and "youtube" in extractor:
        return "https://www.youtube.com/watch?v=" + str(entry["id"])
    return None


def playlist_entries(info: Dict[str, Any]) -> List[Dict[str, Any]]:
    clean: List[Dict[str, Any]] = []
    for entry in info.get("entries") or []:
        if not entry:
            continue
        url = _entry_url(entry)
        if not url:
            continue
        clean.append({
            "title": entry.get("title") or f"Video {len(clean) + 1}",
            "url": url,
            "duration": entry.get("duration") or 0,
            "uploader": entry.get("uploader") or entry.get("channel") or "",
            "index": len(clean) + 1,
        })
    return clean


def _find_output(info: Dict[str, Any], ydl, hooks: List[str], folder: str,
                 since: float) -> Optional[str]:
    candidates: List[str] = []
    for path in reversed(hooks):
        if path and path not in candidates:
            candidates.append(path)
    for key in ("filepath", "_filename"):
        path = (info or {}).get(key)
        if path and path not in candidates:
            candidates.append(path)
    for item in (info or {}).get("requested_downloads") or []:
        if isinstance(item, dict) and item.get("filepath"):
            candidates.append(item["filepath"])
    try:
        prepared = ydl.prepare_filename(info)
        candidates.append(prepared)
        stem, _ = os.path.splitext(prepared)
        for ext in (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".mp3", ".m4a", ".opus", ".flac"):
            candidates.append(stem + ext)
    except Exception:
        pass
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    try:
        for path in glob.glob(os.path.join(folder, "*")):
            try:
                if (os.path.isfile(path) and os.path.getmtime(path) >= since - 2
                        and not path.endswith((".part", ".ytdl", ".tmp", ".txt", ".json"))):
                    return path
            except OSError:
                continue
    except OSError:
        pass
    return None


def write_sidecars(info: Dict[str, Any], media_path: str, save_description: bool,
                   save_metadata: bool, skip_tags: bool = False) -> List[str]:
    written: List[str] = []
    stem, _ = os.path.splitext(media_path)
    if save_description:
        description = (info.get("description") or "").strip()
        if description:
            path = stem + ".description.txt"
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(info.get("title", "") + "\n")
                    fh.write("=" * min(80, max(8, len(info.get("title", "")))) + "\n\n")
                    fh.write(description + "\n")
                written.append(path)
            except OSError as exc:
                log.warning("could not write description: %s", exc)
    if save_metadata:
        meta = {
            "title": info.get("title"),
            "description": info.get("description"),
            "upload_date": info.get("upload_date"),
            "timestamp": info.get("timestamp"),
            "release_date": info.get("release_date"),
            "tags": info.get("tags") or [],
            "categories": info.get("categories") or [],
            "uploader": info.get("uploader"),
            "channel": info.get("channel"),
            "duration": info.get("duration"),
            "webpage_url": info.get("webpage_url") or info.get("original_url"),
            "extractor": info.get("extractor"),
            "thumbnail": info.get("thumbnail"),
            "view_count": info.get("view_count"),
            "like_count": info.get("like_count"),
        }
        path = stem + ".metadata.json"
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, indent=2)
            written.append(path)
        except OSError as exc:
            log.warning("could not write metadata: %s", exc)
    return written


class YtDlpEngine:
    """Executes a single media download with progress reporting."""

    def __init__(self, proxies: Optional[dict] = None, ffmpeg_dir: str = "",
                 sink: Optional[Callable[[str], None]] = None,
                 cancel: Optional[threading.Event] = None,
                 speed_limit_kbps: int = 0) -> None:
        self.proxies = proxies
        self.ffmpeg_dir = ffmpeg_dir
        self.sink = sink
        self.cancel = cancel or threading.Event()
        self.speed_limit = max(0, int(speed_limit_kbps)) * 1024

    def download(self, url: str, folder: str, quality: int = 1080,
                 audio_only: bool = False, audio_format: str = "mp3",
                 subtitles: str = "Off", outtmpl: str = "%(title)s.%(ext)s",
                 on_progress: Optional[ProgressFn] = None,
                 on_status: Optional[Callable[[str], None]] = None,
                 on_info: Optional[Callable[[Dict[str, Any]], None]] = None) -> tuple[str, Dict[str, Any]]:
        os.makedirs(folder, exist_ok=True)
        started = time.time()
        hooks: List[str] = []
        info_holder: Dict[str, Any] = {}

        def status(message: str) -> None:
            if on_status:
                try:
                    on_status(message)
                except Exception:
                    pass

        def progress_hook(data: Dict[str, Any]) -> None:
            if self.cancel.is_set():
                raise yt_dlp.utils.DownloadCancelled("cancelled by user")
            if data.get("status") == "downloading":
                got = data.get("downloaded_bytes") or 0
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                speed = data.get("speed") or 0
                pct = min(99.9, got / total * 100) if total else 0.0
                if on_progress:
                    try:
                        on_progress(int(got), int(total), float(speed), pct)
                    except Exception:
                        pass
            elif data.get("status") == "finished":
                status("Merging and finalizing…")

        def post_hook(path: str) -> None:
            if isinstance(path, str) and path not in hooks:
                hooks.append(path)

        opts = _base_opts(self.proxies, self.ffmpeg_dir, self.sink)
        opts.update({
            "outtmpl": os.path.join(folder, outtmpl),
            "continuedl": True,
            "nopart": False,
            "overwrites": False,
            "progress_hooks": [progress_hook],
            "post_hooks": [post_hook],
            "fixup": "detect_or_warn",
            "concurrent_fragment_downloads": 4,
        })
        if self.speed_limit:
            opts["ratelimit"] = self.speed_limit

        status("Reading media information…")
        with yt_dlp.YoutubeDL({**opts, "skip_download": True}) as probe:
            info = probe.extract_info(url, download=False)
        if not isinstance(info, dict):
            raise RuntimeError("The site returned no media information.")
        if info.get("entries"):
            entries = [e for e in info.get("entries") or [] if e]
            if not entries:
                raise RuntimeError("This URL is a collection with no downloadable videos.")
            info = entries[0]
        info_holder = info
        if on_info:
            try:
                on_info(info)
            except Exception:
                pass

        if audio_only:
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format if audio_format in _AUDIO_FORMATS else "mp3",
                "preferredquality": "0",
            }]
            label = f"audio · {audio_format}"
        else:
            try:
                selector, container, label, _ = choose_format(info, quality)
            except RuntimeError:
                # Direct media URLs and some extractors expose a single stream
                # with no format table; let yt-dlp pick its own best.
                selector, container, label = "bestvideo*+bestaudio/best", None, "best available"
            opts["format"] = selector
            if container:
                opts["merge_output_format"] = container

        langs = _SUBTITLE_LANGS.get(subtitles or "Off", [])
        if langs and not audio_only:
            opts.update({
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": langs,
                "subtitlesformat": "srt/best",
                "postprocessors": opts.get("postprocessors", []) + [
                    {"key": "FFmpegSubtitlesConvertor", "format": "srt"}
                ],
            })

        status(f"Downloading · {label}")
        with yt_dlp.YoutubeDL(opts) as ydl:
            result = ydl.extract_info(url, download=True)
            if result and result.get("entries"):
                entries = [e for e in result.get("entries") or [] if e]
                result = entries[0] if entries else result
            final = _find_output(result or info, ydl, hooks, folder, started)
        if not final:
            raise RuntimeError("yt-dlp finished but the output file could not be located.")
        status("Download complete")
        return final, (result or info)
