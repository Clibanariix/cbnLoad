"""Download engines: direct (HTTP range) and yt-dlp."""
from __future__ import annotations

from ..dnsfix import install as _install_dns_guard
from .direct import DirectDownloader, probe_url
from .ytdlp_engine import (
    AUDIO_LANGUAGES, COOKIE_BROWSERS, SUBTITLE_LANGUAGES, MediaOptions,
    QualityChoiceRequired, YtDlpEngine, audio_only_site, available_heights,
    cookie_label, js_runtime_status, normalize_language, probe_media,
    subtitle_codes,
)

__all__ = [
    "DirectDownloader", "probe_url", "YtDlpEngine", "probe_media",
    "MediaOptions", "COOKIE_BROWSERS", "js_runtime_status",
    "SUBTITLE_LANGUAGES", "AUDIO_LANGUAGES", "normalize_language",
    "subtitle_codes", "QualityChoiceRequired", "available_heights",
    "cookie_label", "audio_only_site",
]

# A censored DNS cannot break the extractors if the real answer is served
# in-process; every engine import installs the guard once.
_install_dns_guard()

