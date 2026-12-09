"""Spotify links: read the song list, then let the media engine fetch it.

Spotify audio is sealed with DRM, so nothing here touches the stream. The
module reads the public metadata of a link — name, artists, duration, cover —
and turns every song into a YouTube search. The media engine downloads the
matching track from there. One track, an album, a playlist and an artist page
all go through the same reader.

The metadata comes from three places, in this order:

1. the embed page, which carries the track list as JSON and an anonymous
   access token;
2. Spotify's playlist service, which lists every song of a playlist — the
   embed page stops at 100;
3. the oEmbed answer, which carries only the link's own title.

The embed page is the one that matters for a playlist, and it is also the one
Spotify refuses to answer from some networks ("not available in your country").
When the app has a proxy configured, those requests go through it, and then the
full list arrives.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from ..netutil import USER_AGENT

SPOTIFY_HOSTS = {
    "open.spotify.com",
    "play.spotify.com",
    "spotify.com",
    "spotify.link",
    "spoti.fi",
}

#: Link kinds this module can read. Episodes are audio files on Spotify as well,
#: but they have no song to match on YouTube, so they are named and refused.
KINDS = ("track", "album", "playlist", "artist")

_PATH_RE = re.compile(
    r"/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?(track|album|playlist|artist)/([A-Za-z0-9]{16,})",
    re.IGNORECASE,
)
_URI_RE = re.compile(r"^spotify:(track|album|playlist|artist):([A-Za-z0-9]{16,})$", re.IGNORECASE)
_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.DOTALL
)

#: Spotify's own playlist service. It answers the full song list, past the 100
#: rows the embed page shows, when it is asked with the embed page's token.
_SPCLIENT_URL = "https://spclient.wg.spotify.com/playlist/v2/playlist/{spotify_id}"

#: How many song pages to read at the same time when a playlist is longer than
#: the embed page list. A page is small JSON, but five at a time keeps Spotify
#: from answering 429.
_MISSING_WORKERS = 5

_GEO_NOTE = (
    "Spotify did not send the song list for this link. Spotify blocks the "
    "embed page from some networks. Turn on the proxy in Settings → Network "
    "and try again, or paste the YouTube link."
)


class SpotifyError(RuntimeError):
    """A Spotify link that cannot be read, with a sentence to show the user."""


def is_spotify(url: str) -> bool:
    """True when the link belongs to Spotify."""
    text = (url or "").strip()
    if not text:
        return False
    if text.lower().startswith("spotify:"):
        return True
    host = _host(text)
    return any(host == h or host.endswith("." + h) for h in SPOTIFY_HOSTS)


def _host(url: str) -> str:
    from urllib.parse import urlparse
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def parse(url: str, proxies: Optional[dict] = None, timeout: float = 20.0) -> tuple[str, str]:
    """Return ``(kind, id)`` for a Spotify link.

    Short links (``spotify.link/xxxx``) are followed once to find the real one.
    """
    text = (url or "").strip()
    match = _URI_RE.match(text)
    if match:
        return match.group(1).lower(), match.group(2)
    match = _PATH_RE.search(text)
    if match:
        return match.group(1).lower(), match.group(2)
    host = _host(text)
    if host.endswith("spotify.link") or host.endswith("spoti.fi"):
        target = _follow_short_link(text, proxies, timeout)
        if target:
            match = _PATH_RE.search(target) or _URI_RE.match(target)
            if match:
                return match.group(1).lower(), match.group(2)
    raise SpotifyError("This Spotify link does not point at a track, album or playlist.")


def _session(proxies: Optional[dict] = None):
    import requests
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    })
    if proxies:
        session.proxies.update(proxies)
    return session


def _follow_short_link(url: str, proxies: Optional[dict], timeout: float) -> str:
    try:
        session = _session(proxies)
        resp = session.get(url, timeout=timeout, allow_redirects=True)
        return resp.url or ""
    except Exception:
        return ""


def _oembed(session, url: str, timeout: float) -> Dict[str, Any]:
    """Title and cover of the link itself. Works on every network we have seen."""
    try:
        resp = session.get(
            "https://open.spotify.com/oembed",
            params={"url": url}, timeout=timeout,
        )
        if resp.status_code == 200:
            return resp.json() or {}
    except Exception:
        pass
    return {}


def embed_entity(kind: str, spotify_id: str, proxies: Optional[dict] = None,
                 timeout: float = 20.0) -> Dict[str, Any]:
    """The embed page's own JSON object for this link.

    Raises :class:`SpotifyError` when the page is blocked or empty.
    """
    return embed_page(kind, spotify_id, proxies, timeout)["entity"]


def embed_page(kind: str, spotify_id: str, proxies: Optional[dict] = None,
               timeout: float = 20.0) -> Dict[str, Any]:
    """The embed page as ``{"entity": {...}, "token": "..."}``.

    The page also carries a short-lived anonymous access token. The playlist
    service accepts it, which is how the songs past row 100 are found.
    Raises :class:`SpotifyError` when the page is blocked or empty.
    """
    session = _session(proxies)
    page_url = f"https://open.spotify.com/embed/{kind}/{spotify_id}"
    try:
        resp = session.get(page_url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        raise SpotifyError(
            "Could not reach Spotify. Check the connection, or turn on the "
            "proxy in Settings → Network."
        ) from exc
    if resp.status_code == 451:
        raise SpotifyError(_GEO_NOTE)
    if resp.status_code == 404:
        raise SpotifyError("Spotify says this link does not exist. Check the address.")
    if resp.status_code != 200:
        raise SpotifyError(
            f"Spotify answered {resp.status_code} for this link. Try again, or "
            "turn on the proxy in Settings → Network."
        )
    match = _NEXT_DATA_RE.search(resp.text or "")
    if not match:
        raise SpotifyError(_GEO_NOTE)
    try:
        data = json.loads(match.group(1))
    except ValueError as exc:
        raise SpotifyError(_GEO_NOTE) from exc
    page = (data.get("props") or {}).get("pageProps") or {}
    if page.get("status") == 451:
        raise SpotifyError(_GEO_NOTE)
    state = page.get("state") or {}
    entity = ((state.get("data") or {}).get("entity")) or {}
    if not entity:
        raise SpotifyError(_GEO_NOTE)
    session_info = ((state.get("settings") or {}).get("session") or {})
    token = str(session_info.get("accessToken") or "")
    return {"entity": entity, "token": token}


def _cover_of(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("sources", "source", "images"):
            items = value.get(key)
            if isinstance(items, list) and items:
                first = items[0]
                if isinstance(first, dict):
                    return str(first.get("url") or "")
                if isinstance(first, str):
                    return first
        return str(value.get("url") or "")
    return ""


def _names(value: Any) -> str:
    """Artists arrive as a string, a list of names, or a list of objects."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts: List[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("title")
                if name:
                    parts.append(str(name))
        return ", ".join(p for p in parts if p)
    if isinstance(value, dict):
        return str(value.get("name") or "")
    return ""


def _milliseconds(value: Any) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    # The embed list reports milliseconds; a few payloads report seconds.
    return number / 1000.0 if number > 100000 else number


def _tracks_from_entity(entity: Dict[str, Any], fallback_cover: str = "") -> List[Dict[str, Any]]:
    cover = _cover_of(entity.get("coverArt")) or fallback_cover
    rows = (entity.get("trackList") or entity.get("tracklist")
            or entity.get("tracks") or [])
    tracks: List[Dict[str, Any]] = []
    if isinstance(rows, dict):
        rows = rows.get("items") or rows.get("entries") or []
    for row in rows:
        if not isinstance(row, dict):
            continue
        uri = str(row.get("uri") or "")
        artists = _names(row.get("subtitle") or row.get("artists")
                        or row.get("artistNames") or row.get("artist"))
        title = str(row.get("title") or row.get("name") or "").strip()
        if not title:
            continue
        if not artists:
            # The playlist embed puts "Artist" in the subtitle, but a few
            # payloads carry it inside the title as "Artist - Title".
            for sep in (" - ", " – ", " — "):
                if sep in title:
                    head, _, tail = title.partition(sep)
                    if head and tail:
                        artists, title = head.strip(), tail.strip()
                    break
        tracks.append({
            "title": title,
            "artists": artists,
            "duration": _milliseconds(row.get("duration") or row.get("durationMs")
                                      or row.get("duration_ms")),
            "cover": _cover_of(row.get("coverArt")) or cover,
            "spotify_id": uri.rsplit(":", 1)[-1] if uri.count(":") == 2 else "",
        })
    return tracks


def query_for(track: Dict[str, Any]) -> str:
    """The YouTube search that should land on this song."""
    artists = str(track.get("artists") or "").strip()
    title = str(track.get("title") or "").strip()
    # Keep artist names out of the way when they repeat in the title.
    if artists and artists.lower() not in title.lower():
        return f"{artists} {title}".strip()
    return title


def search_url(track: Dict[str, Any]) -> str:
    """A URL the media engine understands for one song.

    ``ytsearch1:`` makes yt-dlp take the first YouTube match; it downloads like
    any other link and reports the real title, uploader and size as it goes.
    """
    return "ytsearch1:" + european_query(query_for(track))


def european_query(text: str) -> str:
    """Trim a search string to what a search box accepts happily."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    return cleaned[:180]


def playlist_members(session, token: str, spotify_id: str,
                     timeout: float = 20.0) -> List[str]:
    """Every song id of a playlist, in the list's own order.

    The embed page stops at 100 rows. Spotify's playlist service does not, and
    it takes the anonymous token from that same page. An empty list means the
    service said no, and the caller keeps the 100 rows it already has.
    """
    if not token:
        return []
    url = _SPCLIENT_URL.format(spotify_id=spotify_id)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "app-platform": "WebPlayer",
    }
    try:
        resp = session.get(url, headers=headers, timeout=timeout)
        if resp.status_code != 200:
            return []
        data = resp.json() or {}
    except Exception:  # noqa: BLE001
        return []
    items = (data.get("contents") or {}).get("items") or []
    ids: List[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        uri = str(item.get("uri") or "")
        if uri.startswith("spotify:track:"):
            ids.append(uri.rsplit(":", 1)[-1])
    return ids


def _track_page_row(track_id: str, proxies: Optional[dict],
                    timeout: float) -> Optional[Dict[str, Any]]:
    """One song, read from its own embed page. ``None`` when the page fails."""
    try:
        entity = embed_entity("track", track_id, proxies, timeout)
    except Exception:  # noqa: BLE001
        return None
    rows = _tracks_from_entity(entity)
    row = rows[0] if rows else None
    if row is None:
        title = str(entity.get("name") or entity.get("title") or "").strip()
        if not title:
            return None
        row = {
            "title": title,
            # A track page carries the artists as a list of objects; a
            # playlist row carries them as the subtitle line.
            "artists": _names(entity.get("subtitle") or entity.get("artists")),
            "duration": _milliseconds(entity.get("duration")),
            "cover": _cover_of(entity.get("coverArt")),
        }
    row["spotify_id"] = track_id
    return row


def _whole_playlist(session, token: str, spotify_id: str,
                    tracks: List[Dict[str, Any]], cover: str,
                    proxies: Optional[dict], timeout: float,
                    limit: int) -> List[Dict[str, Any]]:
    """Put the songs that sit past the embed page's 100 rows in their place."""
    ids = playlist_members(session, token, spotify_id, timeout)
    if not ids:
        return tracks
    room = limit if limit and limit > 0 else len(ids)
    by_id = {t.get("spotify_id"): t for t in tracks if t.get("spotify_id")}
    missing = [i for i in ids if i not in by_id][:room]
    if missing:
        from concurrent.futures import ThreadPoolExecutor
        workers = max(1, min(_MISSING_WORKERS, len(missing)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(lambda tid: _track_page_row(tid, proxies, timeout),
                                 missing))
        for track_id, row in zip(missing, rows):
            if not row:
                continue
            if not row.get("cover"):
                row["cover"] = cover
            by_id[track_id] = row
    ordered = [by_id[i] for i in ids if i in by_id]
    known = set(ids)
    return ordered + [t for t in tracks if t.get("spotify_id") not in known]


def collection(url: str, proxies: Optional[dict] = None, timeout: float = 20.0,
               limit: int = 500) -> Dict[str, Any]:
    """Read a Spotify link into a plain dict.

    ``{"kind", "name", "cover", "tracks": [{title, artists, duration, cover}],
    "link"}``. Raises :class:`SpotifyError` with one sentence to show.
    """
    kind, spotify_id = parse(url, proxies, timeout)
    canonical = f"https://open.spotify.com/{kind}/{spotify_id}"
    session = _session(proxies)
    oembed = _oembed(session, canonical, timeout)
    name = str(oembed.get("title") or "").strip()
    cover = str(oembed.get("thumbnail_url") or "")

    try:
        page = embed_page(kind, spotify_id, proxies, timeout)
    except SpotifyError:
        # A single track can still be found from the oEmbed title alone; a
        # playlist cannot, because Spotify never lists its songs outside the
        # page we just failed to read.
        if kind != "track" or not name:
            raise
        return {
            "kind": kind,
            "name": name,
            "cover": cover,
            "span": "one song",
            "tracks": [{"title": name, "artists": "", "duration": 0.0,
                        "cover": cover, "spotify_id": spotify_id}],
            "link": canonical,
        }
    entity = page.get("entity") or {}
    token = str(page.get("token") or "")

    if not name:
        name = str(entity.get("name") or entity.get("title") or "").strip()
    if not cover:
        cover = _cover_of(entity.get("coverArt"))
    entity_kind = str(entity.get("type") or kind).lower()
    tracks = _tracks_from_entity(entity, cover)

    if not tracks and entity_kind == "track":
        title = str(entity.get("name") or entity.get("title") or name).strip()
        if title:
            tracks = [{"title": title, "artists": _names(entity.get("subtitle")),
                       "duration": _milliseconds(entity.get("duration")),
                       "cover": cover, "spotify_id": spotify_id}]

    if not tracks:
        raise SpotifyError(
            "This Spotify link holds no songs that can be downloaded. "
            "Try a single track, an album or a playlist."
        )

    if kind == "playlist":
        tracks = _whole_playlist(session, token, spotify_id, tracks, cover,
                                 proxies, timeout, limit)

    if limit and len(tracks) > limit:
        tracks = tracks[:limit]
    if not name:
        name = "Spotify"
    return {
        "kind": kind,
        "name": name,
        "cover": cover,
        "span": "one song" if len(tracks) == 1 else f"{len(tracks)} songs",
        "tracks": tracks,
        "link": canonical,
    }


def first_match(track: Dict[str, Any], proxies: Optional[dict] = None,
                timeout: float = 25.0) -> Dict[str, Any]:
    """Resolve one song to a real YouTube link, for the preview card.

    Returns ``{}`` when the search fails; the caller keeps the search query
    then, and the download still works.
    """
    query = european_query(query_for(track))
    if not query:
        return {}
    try:
        import yt_dlp
        opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,
            "socket_timeout": timeout,
        }
        if proxies:
            opts["proxy"] = proxies.get("https") or proxies.get("http") or ""
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{query}", download=False)
        entry = (info.get("entries") or [None])[0]
        if not entry:
            return {}
        url = entry.get("url") or entry.get("webpage_url") or ""
        if url and not str(url).startswith("http"):
            url = "https://www.youtube.com/watch?v=" + str(entry.get("id") or url)
        return {
            "url": url,
            "title": entry.get("title") or track.get("title") or "",
            "duration": entry.get("duration") or track.get("duration") or 0,
        }
    except Exception:
        return {}


def playlist_entries(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Turn a :func:`collection` into the rows the playlist picker shows."""
    rows: List[Dict[str, Any]] = []
    for index, track in enumerate(data.get("tracks") or [], start=1):
        rows.append({
            "title": query_for(track) or f"Track {index}",
            "url": search_url(track),
            "duration": int(track.get("duration") or 0),
            "uploader": str(track.get("artists") or "Spotify"),
            "index": index,
            "id": str(track.get("spotify_id") or ""),
            "thumbnail": str(track.get("cover") or ""),
            "audio_only": True,
        })
    return rows


__all__ = [
    "SPOTIFY_HOSTS", "SpotifyError", "is_spotify", "parse", "collection",
    "embed_entity", "embed_page", "playlist_members", "query_for", "search_url",
    "first_match",
    "playlist_entries",
]
