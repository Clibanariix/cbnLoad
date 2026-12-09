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

# Browsers yt-dlp reads itself live here; the Firefox-lookalikes (Zen, LibreWolf,
# Waterfox, Floorp) share Firefox's cookie database and are read by
# ``cbnload.cookies`` instead.
COOKIE_BROWSERS = [
    "Auto", "Off", "Chrome", "Edge", "Firefox", "Brave", "Chromium", "Opera",
    "Vivaldi", "Zen", "LibreWolf", "Waterfox", "Floorp",
]

_COOKIE_LABELS = {
    "Auto": "Auto-detect (recommended)",
    "Off": "Off",
    "LibreWolf": "LibreWolf",
}


def cookie_label(key: str) -> str:
    return _COOKIE_LABELS.get(str(key or ""), str(key or ""))


# curl_cffi / proxy / firewall failures all look like this in yt-dlp's output.
_TRANSPORT_HINTS = (
    "curl: (55)", "curl: (56)", "curl: (35)", "curl: (16)",
    "failed sending data", "transporterror", "failed to perform",
    "unable to download api page", "connection reset by peer",
    "eof occurred in violation of protocol",
)


def _is_transport_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(hint in text for hint in _TRANSPORT_HINTS)


def _extract_info(opts: Dict[str, Any], url: str, download: bool = False, sink=None):
    """Run yt-dlp, retrying once without impersonation if the transport broke.

    curl_cffi's browser impersonation changes the TLS/HTTP2 fingerprint, and a
    VPN, proxy or strict firewall can kill exactly that handshake — yt-dlp then
    reports ``Unable to download API page: curl: (55) Failed sending data to
    the peer``. Plain networking usually gets through, so the same request is
    repeated once without impersonation instead of failing the download.
    """
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=download)
    except Exception as exc:  # noqa: BLE001
        if "impersonate" not in opts or not _is_transport_error(exc):
            raise
        if sink:
            try:
                sink("The connection dropped — retrying without browser impersonation…")
            except Exception:
                pass
        retry = dict(opts)
        retry.pop("impersonate", None)
        with yt_dlp.YoutubeDL(retry) as ydl:
            return ydl.extract_info(url, download=download)


class QualityChoiceRequired(RuntimeError):
    """Raised when the site has no format at the requested height and the
    user asked to pick from the available ones before downloading."""

    def __init__(self, requested: int, heights: List[int]) -> None:
        super().__init__(
            f"{requested}p is not available for this video.")
        self.requested = int(requested or 0)
        self.heights = sorted({int(h) for h in heights if h})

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


#: Sites that only ever publish sound. Asking them for a video height finds
#: nothing, so the download asks for the audio stream and converts it once.
_AUDIO_ONLY_HOSTS = ("soundcloud.com", "soundcloud.app.goo.gl")


def audio_only_site(url: str) -> bool:
    """True for a music site whose links carry no video."""
    try:
        from urllib.parse import urlparse
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return any(host == h or host.endswith("." + h) for h in _AUDIO_ONLY_HOSTS)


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
def _default_parts_dir() -> str:
    """Scratch folder for in-progress fragments (kept out of the downloads)."""
    import tempfile

    path = os.path.join(tempfile.gettempdir(), "cbnLoad-parts")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return ""
    return path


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
                       "YouTube (Auto-detect usually finds it), then retry.")
        return RuntimeError(message)
    if "dpapi" in lowered or "failed to decrypt" in lowered:
        return RuntimeError(
            "Chrome, Edge and Brave encrypt their cookies with a key no outside "
            "program may read (App-Bound Encryption), so those profiles cannot be "
            "used directly. Pick Firefox, Zen, LibreWolf or Waterfox under Settings "
            "→ Media, or export a cookies.txt with a browser extension and point "
            "cbnLoad at it.")
    if "413" in text and "entity too large" in lowered:
        return RuntimeError(
            "YouTube rejected the request as too large — the cookie file carried "
            "a whole browser profile. cbnLoad trims it to the YouTube session"
            " automatically; re-pick the browser under Settings → Media and retry.")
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
    if "moov atom not found" in lowered or "invalid data found when processing input" in lowered \
            or "invalid data found" in lowered:
        return RuntimeError(
            "The media the site sent back is incomplete or unreadable — a segmented "
            "(HLS) stream broke while it was being stitched, so the file has no "
            "container header. Retry the download; if it repeats at this height, "
            "pick a different quality or turn off “Browser impersonation” under "
            "Settings → Media.")
    if "ffmpeg" in lowered and "not" in lowered:
        return RuntimeError("FFmpeg is required to merge this format. Set the FFmpeg "
                           "folder in Settings → Tools.")
    if "http error 403" in lowered:
        return RuntimeError("The server refused the media request (HTTP 403). Retry, and "
                           "if it repeats enable cookies from browser.")
    if _is_transport_error(exc):
        return RuntimeError(
            "The connection was cut mid-request (curl 55). cbnLoad already retried "
            "without browser impersonation, so the usual culprits are a VPN/proxy "
            "that drops the POST or a flaky TLS path. Toggle the proxy (or switch "
            "it to “System proxy”) and retry; turning off “Browser impersonation” "
            "under Settings → Media also helps.")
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
    """yt-dlp semantics: a *missing* codec is unknown, not “no video”.

    Pornhub (and other HLS extractors) answer without ``vcodec``/``acodec``
    whenever the playlist cannot be read. Reading that as “not a video” made
    every offered height disappear, so a 360p request fell through to the
    site's best stream and pulled 600 MB for a ten-minute clip.
    """
    codec = fmt.get("vcodec")
    if codec == "none":
        return False
    if codec:
        return True
    audio = fmt.get("acodec")
    return not (audio and audio != "none")


def _has_audio(fmt: Dict[str, Any]) -> bool:
    codec = fmt.get("acodec")
    if codec == "none":
        return False
    if codec:
        return True
    video = fmt.get("vcodec")
    return not (video and video != "none")


def _height(fmt: Dict[str, Any]) -> int:
    """Best-effort pixel height, including formats that only carry a label.

    Some extractors leave ``height`` empty and put the size in ``resolution``
    (``"1080p"``) or ``format_note`` (``"720p60"``). Reading those keeps a
    stream from looking like a heightless “master” file.
    """
    try:
        value = int(fmt.get("height") or 0)
        if value > 0:
            return value
    except (TypeError, ValueError):
        pass
    for key in ("resolution", "format_note"):
        match = re.search(r"(\d{3,4})\s*p", str(fmt.get(key) or ""), re.IGNORECASE)
        if match:
            return int(match.group(1))
    return 0


def _is_hls(fmt: Dict[str, Any]) -> bool:
    """True for segmented playlists yt-dlp has to stitch together itself."""
    protocol = str(fmt.get("protocol") or "").lower()
    return protocol.startswith("m3u8") or protocol in ("hls", "hls_native")


def _score(fmt: Dict[str, Any]) -> tuple:
    """Best stream at a height, prefering the one the site hands over whole.

    Sites that publish the same height twice (a plain ``https`` MP4 *and* an
    ``m3u8_native`` playlist — Pornhub does exactly this) used to be scored on
    bitrate alone, so the HLS variant always won. When the playlist or one of
    its fragments breaks mid-transfer the stitched file has no ``moov`` atom
    and ffmpeg answers “Invalid data found when processing input”. The direct
    file has a known size, resumes cleanly and cannot be half-stitched, so it
    wins the tie even at a lower nominal bitrate.
    """
    return (
        _height(fmt),
        0 if _is_hls(fmt) else 1,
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


def available_heights(info: Dict[str, Any]) -> List[int]:
    """Every distinct video height the site offers, smallest first."""
    return sorted({
        _height(f) for f in (info.get("formats") or [])
        if f.get("format_id") and _has_video(f) and _height(f)
    })


def choose_format(info: Dict[str, Any], max_height: int,
                  audio_language: str = "original",
                  fallback: str = "nearest") -> tuple[str, Optional[str], str, bool]:
    """Return (format_selector, merge_container, label, expect_audio).

    ``fallback`` decides what happens when the site has no stream at exactly
    the requested height: ``nearest`` downloads the closest one, ``ask`` raises
    :class:`QualityChoiceRequired` so the UI can show the available heights.
    """
    formats = [f for f in (info.get("formats") or []) if f.get("format_id")]
    videos = [f for f in formats if _has_video(f)]
    audios = [f for f in formats if _has_audio(f) and not _has_video(f)]
    wanted_audio = _audio_preference(audio_language, info)

    # Formats without a height are usually the site's adaptive/master stream.
    # Letting them through silently defeats the user's cap (a request for 240p
    # ended up pulling the 1080p master), so they only count when the site gives
    # us no heights at all.
    known = [f for f in videos if _height(f)]
    low = max(1, int(max_height or 0))
    if known:
        heights = sorted({_height(f) for f in known})
        exact = [f for f in known if _height(f) == low]
        if exact:
            within = exact
        elif str(fallback or "nearest").lower() == "ask":
            raise QualityChoiceRequired(low, heights)
        else:
            # Closest height to the request, never the best-available: a 480p
            # request on a video that only has 560p/1080p must land on 560p.
            closest = min(heights, key=lambda h: (abs(h - low), h))
            within = [f for f in known if _height(f) == closest]
    else:
        # No height metadata anywhere (direct MP4/HLS links): nothing to cap.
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
        # A full profile export is ~240 KB of Google cookies; YouTube answers
        # that request with 413 / curl 55 instead of the video.
        from ..cookies import prune_file
        opts["cookiefile"] = prune_file(cookies_file)
    elif media.cookies_browser not in ("", "Off", "off"):
        browser = _BROWSER_KEYS.get(media.cookies_browser.strip().lower())
        if browser:
            opts["cookiesfrombrowser"] = (browser,)
        else:
            # Zen and friends: yt-dlp has no reader for them, so export the
            # profile's cookies to a Netscape file first.
            from ..cookies import resolve as resolve_cookies
            path, _message = resolve_cookies(media.cookies_browser)
            if path:
                opts["cookiefile"] = path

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
        info = _extract_info(opts, url, sink=sink)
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
        info = _extract_info(opts, url, sink=sink)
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
    """``ydl`` may be None when the download ran through the retry helper."""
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
    if ydl is not None:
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
                        and "-Frag" not in os.path.basename(path)
                        and not path.endswith((".part", ".ytdl", ".tmp", ".txt", ".json"))):
                    return path
            except OSError:
                continue
    except OSError:
        pass
    return None


def _unique_path(folder: str, name: str) -> str:
    target = os.path.join(folder, name)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(name)
    for index in range(2, 1000):
        candidate = os.path.join(folder, f"{stem} ({index}){ext}")
        if not os.path.exists(candidate):
            return candidate
    return target


def _move_into_folder(final: str, folder: str) -> str:
    """Move the finished media (and its subtitle files) out of scratch."""
    name = os.path.basename(final)
    target = _unique_path(folder, name)
    try:
        shutil.move(final, target)
    except (OSError, shutil.Error) as exc:
        log.warning("could not move %s into %s: %s", final, folder, exc)
        return final
    stem, _ = os.path.splitext(final)
    for extra in glob.glob(glob.escape(stem) + ".*"):
        if extra == final or not os.path.isfile(extra):
            continue
        if extra.endswith((".part", ".ytdl", ".tmp")) or "-Frag" in os.path.basename(extra):
            continue
        try:
            shutil.move(extra, _unique_path(folder, os.path.basename(extra)))
        except (OSError, shutil.Error) as exc:
            log.warning("could not move %s: %s", extra, exc)
    return target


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
                 media: Optional[MediaOptions] = None,
                 temp_dir: str = "") -> None:
        self.proxies = proxies
        self.ffmpeg_dir = ffmpeg_dir
        self.sink = sink
        self.cancel = cancel or threading.Event()
        self.speed_limit = max(0, int(speed_limit_kbps)) * 1024
        self.media = media or MediaOptions()
        self.temp_dir = temp_dir

    def download(self, url: str, folder: str, quality: int = 1080,
                 audio_only: bool = False, audio_format: str = "mp3",
                 subtitles: str = "off", audio_language: str = "original",
                 outtmpl: str = "%(title)s.%(ext)s",
                 merge_container: str = "auto",
                 quality_fallback: str = "nearest",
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

        # Download into the scratch folder and move the finished file over.
        # yt-dlp keeps ``.part``/``.part-FragN.part``/``.ytdl`` files next to the
        # output it was told to write, so pointing it at the download folder put
        # every fragment in front of the user. Working in scratch keeps the
        # download folder holding only finished files; resume still works
        # because the partial data stays in scratch between runs.
        work = self.temp_dir or _default_parts_dir()
        if work:
            try:
                os.makedirs(work, exist_ok=True)
            except OSError:
                work = ""
        work = work or folder

        opts = _base_opts(self.proxies, self.ffmpeg_dir, self.sink, self.media)
        headers = _site_headers(url)
        if headers:
            opts["http_headers"] = headers
        opts.update({
            "outtmpl": os.path.join(work, outtmpl),
            # Half-finished fragments belong in a scratch folder, not next to the
            # finished files: a segmented download used to drop dozens of
            # ``.part``/``.part-FragN.part`` files into the download folder.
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
            info = _extract_info({**opts, "skip_download": True}, url,
                                 sink=self.sink)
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
                selector, container, label, _ = choose_format(
                    info, quality, audio_language, quality_fallback)
            except QualityChoiceRequired:
                raise                     # the UI asks the user; never guess
            except RuntimeError:
                # Only formats with no video stream at all reach this (direct
                # media links): let yt-dlp pick, never ignore a size the user
                # chose for a real video.
                if any(_has_video(f) for f in (info.get("formats") or [])):
                    raise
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
            result = _extract_info(opts, url, download=True, sink=self.sink)
            if result and result.get("entries"):
                entries = [e for e in result.get("entries") or [] if e]
                result = entries[0] if entries else result
            final = _find_output(result or info, None, hooks, work, started)
        except yt_dlp.utils.DownloadCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _friendly(exc, self.media) from exc
        if not final:
            raise RuntimeError("yt-dlp finished but the output file could not be located.")
        if os.path.normcase(os.path.dirname(os.path.abspath(final))) != \
                os.path.normcase(os.path.abspath(folder)):
            final = _move_into_folder(final, folder)
        status("Download complete")
        return final, (result or info)
