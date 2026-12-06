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
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional

import yt_dlp

from ..logger import log
from ..models import safe_name
from .challenge import install as _install_challenge

_install_challenge()

ProgressFn = Callable[[int, int, float, float], None]

# Label -> language code. The code (not the label) is what gets stored, so the
# choice survives a language switch and never depends on translated text.
SUBTITLE_LANGUAGES = [
    ("Off", "off"),
    ("Original audio language", "original"),
    ("English", "en"),
    ("Persian", "fa"),
    ("Arabic", "ar"),
    ("Turkish", "tr"),
    ("Spanish", "es"),
    ("French", "fr"),
    ("German", "de"),
    ("Italian", "it"),
    ("Portuguese", "pt"),
    ("Russian", "ru"),
    ("Chinese", "zh"),
    ("Japanese", "ja"),
    ("Korean", "ko"),
    ("Hindi", "hi"),
    ("Dutch", "nl"),
    ("Ukrainian", "uk"),
    ("All available", "all"),
]

AUDIO_LANGUAGES = [
    ("Original audio language", "original"),
    ("English", "en"),
    ("Persian", "fa"),
    ("Arabic", "ar"),
    ("Turkish", "tr"),
    ("Spanish", "es"),
    ("French", "fr"),
    ("German", "de"),
    ("Italian", "it"),
    ("Portuguese", "pt"),
    ("Russian", "ru"),
    ("Chinese", "zh"),
    ("Japanese", "ja"),
    ("Korean", "ko"),
    ("Hindi", "hi"),
]

# Legacy values written by earlier builds.
_LEGACY_LANGS = {"Off": "off", "English": "en", "Persian": "fa"}

_AUDIO_FORMATS = ("mp3", "m4a", "opus", "flac", "wav")


def normalize_language(value: str, default: str = "off") -> str:
    """Accept a code or a legacy label and return the code."""
    text = str(value or "").strip()
    if not text:
        return default
    if text in _LEGACY_LANGS:
        return _LEGACY_LANGS[text]
    lowered = text.lower()
    for _label, code in SUBTITLE_LANGUAGES:
        if lowered == code:
            return code
    return default


def subtitle_codes(value: str, info_language: str = "") -> List[str]:
    """Resolve a stored choice into yt-dlp ``subtitleslangs`` entries."""
    code = normalize_language(value, "off")
    if code == "off":
        return []
    if code == "all":
        return ["all"]
    if code == "original":
        base = (info_language or "").split("-")[0].lower()
        return [base] if base else ["en"]
    return [code, code + "-*", code + "_*"]


def _fmt_langs(codes: List[str]) -> List[str]:
    """yt-dlp matches exact codes or regex; ``en-*`` needs ``regex:``."""
    out: List[str] = []
    for code in codes:
        if code in ("all",) or code.isalpha() and len(code) <= 3:
            out.append(code)
        else:
            out.append("regex:" + code.replace("*", ".*"))
    # A bare code is also allowed to match regional variants.
    expanded: List[str] = []
    for code in out:
        expanded.append(code)
        if code.isalpha() and len(code) <= 3 and code != "all":
            expanded.append("regex:" + code + "-.*")
    return list(dict.fromkeys(expanded))


def _original_language(info: Dict[str, Any]) -> str:
    """Best guess at the language the video was actually recorded in."""
    for key in ("language", "original_language", "default_audio_language"):
        value = info.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    counted: Dict[str, int] = {}
    for fmt in info.get("formats") or []:
        lang = fmt.get("language")
        if isinstance(lang, str) and lang.strip():
            key = lang.strip().lower()
            counted[key] = counted.get(key, 0) + 1
    if counted:
        return max(counted.items(), key=lambda item: item[1])[0]
    return ""

_BROWSER_KEYS = {
    "chrome": "chrome", "edge": "edge", "firefox": "firefox", "brave": "brave",
    "chromium": "chromium", "opera": "opera", "vivaldi": "vivaldi", "safari": "safari",
}

COOKIE_BROWSERS = ["Off", "Chrome", "Edge", "Firefox", "Brave", "Chromium", "Opera", "Vivaldi"]

# Some sites hand out a media URL that only answers to a request carrying the
# page's own Referer/Origin. Supplying them is a normal-request fix, nothing
# more exotic than what a browser sends.
_SITE_HEADERS: Dict[str, Dict[str, str]] = {
    "pornhub.com": {
        "Referer": "https://www.pornhub.com/",
        "Origin": "https://www.pornhub.com",
        "Accept-Language": "en-US,en;q=0.9",
    },
    "pornhubpremium.com": {
        "Referer": "https://www.pornhubpremium.com/",
        "Origin": "https://www.pornhubpremium.com",
    },
    "xhcdn.com": {
        "Referer": "https://www.pornhub.com/",
        "Origin": "https://www.pornhub.com",
    },
    "phncdn.com": {
        "Referer": "https://www.pornhub.com/",
        "Origin": "https://www.pornhub.com",
    },
    "xvideos.com": {
        "Referer": "https://www.xvideos.com/",
    },
}

_BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


def _site_headers(url: str) -> Dict[str, str]:
    host = ""
    try:
        from urllib.parse import urlparse
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return {}
    for needle, headers in _SITE_HEADERS.items():
        if host.endswith(needle) or needle in host:
            merged = {"User-Agent": _BROWSER_UA}
            merged.update(headers)
            return merged
    return {}


@dataclass(frozen=True)
class MediaOptions:
    """Extractor knobs that come from the settings page."""

    cookies_browser: str = "Off"
    cookies_file: str = ""
    js_runtime: str = "auto"
    impersonate: bool = True

    @classmethod
    def from_settings(cls, settings: Any) -> "MediaOptions":
        return cls(
            cookies_browser=str(getattr(settings, "cookies_browser", "Off") or "Off"),
            cookies_file=str(getattr(settings, "cookies_file", "") or ""),
            js_runtime=str(getattr(settings, "js_runtime", "auto") or "auto"),
            impersonate=bool(getattr(settings, "impersonate", True)),
        )

    @property
    def uses_cookies(self) -> bool:
        return bool(self.cookies_file) or self.cookies_browser not in ("", "Off")


@lru_cache(maxsize=1)
def js_runtimes() -> Dict[str, Dict[str, str]]:
    """Locate a JS runtime so yt-dlp can solve YouTube's signatures."""
    found: Dict[str, Dict[str, str]] = {}
    for name in ("deno", "node", "bun"):
        path = shutil.which(name)
        if path:
            found[name] = {"path": path}
    return found


def js_runtime_status() -> tuple[bool, str]:
    found = js_runtimes()
    if found:
        return True, "JavaScript runtime: " + ", ".join(sorted(found))
    return False, ("No JavaScript runtime found — install Deno or Node for full "
                   "YouTube support (some formats need it).")


@lru_cache(maxsize=1)
def impersonation_available() -> bool:
    try:
        import curl_cffi  # noqa: F401
        return True
    except Exception:
        return False


@lru_cache(maxsize=1)
def _impersonate_target():
    """yt-dlp wants an ImpersonateTarget object, not the CLI's string."""
    from yt_dlp.networking.impersonate import ImpersonateTarget
    return ImpersonateTarget("chrome")


def _friendly(exc: Exception, media: MediaOptions) -> RuntimeError:
    """Turn yt-dlp's raw message into something a person can act on."""
    text = str(exc)
    lowered = text.lower()
    if "sign in to confirm" in lowered or "not a bot" in lowered:
        if media.uses_cookies:
            message = ("The site rejected the saved cookies. Open Settings → Media, "
                       "re-pick the browser you are logged in with (or point to a fresh "
                       "cookies.txt) and retry.")
        else:
            message = ("YouTube asked for a sign-in check. Open Settings → Media and set "
                       "“Cookies from browser” to the browser where you are logged into "
                       "YouTube, then retry.")
        return RuntimeError(message)
    if "failed to load cookies" in lowered or "could not copy" in lowered \
            or "cookie" in lowered and "permission" in lowered:
        return RuntimeError("Could not read cookies from that browser (it may be running "
                           "or locked). Close the browser and retry, or export a "
                           "cookies.txt and pick it under Settings → Media.")
    if "private video" in lowered or "members-only" in lowered:
        return RuntimeError("This video is private or members-only; it needs an account "
                           "with access (use cookies from browser).")
    if "video unavailable" in lowered or "has been removed" in lowered:
        return RuntimeError("The site says this video is unavailable (removed, region "
                           "locked or wrong URL).")
    if "unsupported url" in lowered:
        return RuntimeError("This site is not supported by the media engine — add it as "
                           "a direct file link instead.")
    if "unable to download webpage" in lowered and "410" in text:
        return RuntimeError("The page responded 410 Gone — the link is dead or the video "
                           "was removed.")
    if "phantomjs" in lowered or "phantom" in lowered:
        return RuntimeError("This site put up a JavaScript bot check. cbnLoad solves it "
                           "with its built-in engine — update the app and retry, or pick "
                           "the browser you are signed in with under Settings → Media.")
    if "ffmpeg" in lowered and "not" in lowered:
        return RuntimeError("FFmpeg is required to merge this format. Set the FFmpeg "
                           "folder in Settings → Tools.")
    if "http error 403" in lowered:
        return RuntimeError("The server refused the media request (HTTP 403). Retry, and "
                           "if it repeats enable cookies from browser.")
    return RuntimeError(text.strip() or exc.__class__.__name__)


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


def _audio_preference(audio_language: str, info: Dict[str, Any]) -> str:
    code = str(audio_language or "original").strip().lower()
    if code in ("", "original", "auto", "default"):
        return _original_language(info)
    return code.split("-")[0]


def _pick_audio(audios: List[Dict[str, Any]], wanted: str) -> Dict[str, Any]:
    """Prefer the track the user asked for, then the original recording.

    YouTube serves *dubbed* audio tracks as ordinary audio formats. Sorting by
    bitrate alone picks a translation whenever the dub happens to be encoded a
    little higher, which is exactly how a request for the English original came
    back in Japanese.
    """

    def base(fmt: Dict[str, Any]) -> str:
        value = fmt.get("language")
        return value.split("-")[0].lower() if isinstance(value, str) else ""

    def note(fmt: Dict[str, Any]) -> str:
        return " ".join(str(fmt.get("format_note") or "").lower().split())

    def original_rank(fmt: Dict[str, Any]) -> int:
        text = note(fmt)
        if "original" in text or "default" in text:
            return 2
        if fmt.get("is_original") or fmt.get("original"):
            return 2
        return 1 if base(fmt) == wanted else 0

    return max(
        audios,
        key=lambda f: (
            1 if wanted and base(f) == wanted else 0,
            original_rank(f),
            float(f.get("abr") or 0),
            float(f.get("tbr") or 0),
            1 if f.get("ext") == "m4a" else 0,
        ),
    )


def choose_format(info: Dict[str, Any], max_height: int,
                  audio_language: str = "original") -> tuple[str, Optional[str], str, bool]:
    """Return (format_selector, merge_container, label, expect_audio)."""
    formats = [f for f in (info.get("formats") or []) if f.get("format_id")]
    videos = [f for f in formats if _has_video(f)]
    audios = [f for f in formats if _has_audio(f) and not _has_video(f)]
    wanted_audio = _audio_preference(audio_language, info)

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
        best_audio = _pick_audio(audios, wanted_audio)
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


def _base_opts(proxies: Optional[dict], ffmpeg_dir: str, sink,
               media: Optional[MediaOptions] = None) -> Dict[str, Any]:
    media = media or MediaOptions()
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

    # Cookies are the supported way to pass an existing signed-in session.
    cookies_file = os.path.expandvars(os.path.expanduser(media.cookies_file))
    if cookies_file and os.path.isfile(cookies_file):
        opts["cookiefile"] = cookies_file
    elif media.cookies_browser not in ("", "Off", "off"):
        browser = _BROWSER_KEYS.get(media.cookies_browser.strip().lower())
        if browser:
            opts["cookiesfrombrowser"] = (browser,)

    if media.js_runtime != "off":
        runtimes = js_runtimes()
        if runtimes:
            opts["js_runtimes"] = runtimes

    if media.impersonate and impersonation_available():
        try:
            opts["impersonate"] = _impersonate_target()
        except Exception:
            pass
    return opts


def probe_media(url: str, proxies: Optional[dict] = None, ffmpeg_dir: str = "",
                sink=None, media: Optional[MediaOptions] = None) -> Dict[str, Any]:
    """Read metadata and formats without downloading."""
    media = media or MediaOptions()
    opts = _base_opts(proxies, ffmpeg_dir, sink, media)
    opts.update({"skip_download": True, "noplaylist": True})
    headers = _site_headers(url)
    if headers:
        opts["http_headers"] = headers
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001 - re-raised with a useful message
        raise _friendly(exc, media) from exc
    if not isinstance(info, dict):
        raise RuntimeError("The site returned no media information.")
    if info.get("entries"):
        entries = [e for e in info.get("entries") or [] if e]
        if not entries:
            raise RuntimeError("This collection contains no downloadable videos.")
        info = entries[0]
    return info


def probe_playlist(url: str, proxies: Optional[dict] = None, ffmpeg_dir: str = "",
                   sink=None, limit: int = 500,
                   media: Optional[MediaOptions] = None) -> Dict[str, Any]:
    media = media or MediaOptions()
    opts = _base_opts(proxies, ffmpeg_dir, sink, media)
    opts.update({
        "extract_flat": "in_playlist",
        "skip_download": True,
        "noplaylist": False,
        "ignoreerrors": True,
        "playlistend": limit,
    })
    headers = _site_headers(url)
    if headers:
        opts["http_headers"] = headers
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc, media) from exc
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
    video_id = entry.get("id")
    if video_id and "youtube" in extractor:
        return "https://www.youtube.com/watch?v=" + str(video_id)
    # Flat playlist entries often carry the bare id in ``url``.
    for key in ("url", "id"):
        value = entry.get(key)
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{11}", value.strip()):
            return "https://www.youtube.com/watch?v=" + value.strip()
    return None


def playlist_entries(info: Dict[str, Any]) -> List[Dict[str, Any]]:
    clean: List[Dict[str, Any]] = []
    for entry in info.get("entries") or []:
        if not entry:
            continue
        url = _entry_url(entry)
        if not url:
            continue
        video_id = entry.get("id") if isinstance(entry.get("id"), str) else ""
        thumb = entry.get("thumbnail") or ""
        if not thumb:
            thumbs = entry.get("thumbnails") or []
            if thumbs:
                thumb = (thumbs[-1] or {}).get("url") or ""
        if not thumb and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id or ""):
            thumb = f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"
        clean.append({
            "title": entry.get("title") or f"Video {len(clean) + 1}",
            "url": url,
            "duration": entry.get("duration") or 0,
            "uploader": entry.get("uploader") or entry.get("channel") or "",
            "index": len(clean) + 1,
            "id": video_id,
            "thumbnail": thumb,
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
                 speed_limit_kbps: int = 0,
                 media: Optional[MediaOptions] = None) -> None:
        self.proxies = proxies
        self.ffmpeg_dir = ffmpeg_dir
        self.sink = sink
        self.cancel = cancel or threading.Event()
        self.speed_limit = max(0, int(speed_limit_kbps)) * 1024
        self.media = media or MediaOptions()

    def download(self, url: str, folder: str, quality: int = 1080,
                 audio_only: bool = False, audio_format: str = "mp3",
                 subtitles: str = "off", audio_language: str = "original",
                 outtmpl: str = "%(title)s.%(ext)s",
                 merge_container: str = "auto",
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

        opts = _base_opts(self.proxies, self.ffmpeg_dir, self.sink, self.media)
        headers = _site_headers(url)
        if headers:
            opts["http_headers"] = headers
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
        try:
            with yt_dlp.YoutubeDL({**opts, "skip_download": True}) as probe:
                info = probe.extract_info(url, download=False)
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc, self.media) from exc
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
            wanted = _audio_preference(audio_language, info)
            audio_formats = [f for f in (info.get("formats") or [])
                             if _has_audio(f) and not _has_video(f)]
            if audio_formats:
                best = _pick_audio(audio_formats, wanted)
                opts["format"] = f"{best['format_id']}/bestaudio/best"
            else:
                opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format if audio_format in _AUDIO_FORMATS else "mp3",
                "preferredquality": "0",
            }]
            label = f"audio · {audio_format}"
        else:
            try:
                selector, container, label, _ = choose_format(info, quality, audio_language)
            except RuntimeError:
                # Direct media URLs and some extractors expose a single stream
                # with no format table; let yt-dlp pick its own best.
                selector, container, label = "bestvideo*+bestaudio/best", None, "best available"
            opts["format"] = selector
            if merge_container in ("mp4", "mkv"):
                container = merge_container
            if container:
                opts["merge_output_format"] = container

        langs = _fmt_langs(subtitle_codes(subtitles, _original_language(info)))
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
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                result = ydl.extract_info(url, download=True)
                if result and result.get("entries"):
                    entries = [e for e in result.get("entries") or [] if e]
                    result = entries[0] if entries else result
                final = _find_output(result or info, ydl, hooks, folder, started)
        except yt_dlp.utils.DownloadCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc, self.media) from exc
        if not final:
            raise RuntimeError("yt-dlp finished but the output file could not be located.")
        status("Download complete")
        return final, (result or info)
