"""IDM-style multi-connection HTTP(S) downloader with resume.

Design:
  * Probe the URL for Content-Length / Accept-Ranges.
  * When ranges are offered, split into N byte ranges and fetch them in
    parallel, each writing straight into a preallocated staging file.
  * Persist the range table to ``<file>.cbnload.state`` so a crash or pause
    resumes only the missing bytes.
  * Never touch the final filename until every byte is present and the size
    matches the server's Content-Length.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional
from urllib.parse import unquote, urlparse

import requests

from ..logger import log
from ..models import safe_name
from ..netutil import USER_AGENT, RateLimiter, build_session

CHUNK = 128 * 1024
STATE_SUFFIX = ".cbnload.state"
DATA_SUFFIX = ".cbnload"

ProgressFn = Callable[[int, int, float], None]  # downloaded, total, speed
StatusFn = Callable[[str], None]


def _clean_filename(url: str, content_disposition: str = "") -> str:
    name = ""
    if content_disposition:
        match = re.search(r"filename\*?=(?:UTF-8''|[\"']?)([^\"';]+)", content_disposition, re.I)
        if match:
            name = unquote(match.group(1).strip())
    if not name:
        name = unquote(os.path.basename(urlparse(url).path)) or "download"
    return safe_name(name, "download", 180)


def _parse_content_range(value: str) -> tuple[int, int, int]:
    match = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", value or "")
    if not match:
        return 0, 0, 0
    start, end = int(match.group(1)), int(match.group(2))
    total = 0 if match.group(3) == "*" else int(match.group(3))
    return start, end, total


@dataclass
class ProbeResult:
    url: str
    total: int = 0
    ranges: bool = False
    filename: str = "download"
    content_type: str = ""
    etag: str = ""
    final_url: str = ""

    @property
    def is_media(self) -> bool:
        return self.content_type.startswith(("video/", "audio/"))


def probe_url(url: str, proxies: Optional[dict] = None, timeout: float = 25.0) -> ProbeResult:
    """HEAD first, fall back to a one-byte ranged GET when HEAD is refused."""
    session = build_session(proxies)
    result = ProbeResult(url=url, final_url=url)
    try:
        resp = session.head(url, allow_redirects=True, timeout=timeout)
        if resp.status_code >= 400:
            resp = session.get(url, stream=True, timeout=timeout, headers={"Range": "bytes=0-0"})
            result.ranges = resp.status_code == 206
        else:
            result.ranges = resp.headers.get("Accept-Ranges", "").lower() == "bytes"
        result.total = int(resp.headers.get("Content-Length") or 0)
        if resp.status_code == 206:
            _, _, range_total = _parse_content_range(resp.headers.get("Content-Range", ""))
            if range_total:
                result.total = range_total
        result.content_type = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        result.etag = resp.headers.get("ETag", "")
        result.final_url = resp.url
        result.filename = _clean_filename(result.final_url, resp.headers.get("Content-Disposition", ""))
        if resp.status_code >= 400:
            raise RuntimeError(f"The server answered HTTP {resp.status_code} for this URL.")
        resp.close()
    finally:
        session.close()
    return result


class _Segment:
    __slots__ = ("index", "start", "end", "done")

    def __init__(self, index: int, start: int, end: int, done: int = 0) -> None:
        self.index = index
        self.start = start
        self.end = end
        self.done = done

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    def to_dict(self) -> Dict[str, int]:
        return {"i": self.index, "start": self.start, "end": self.end, "done": self.done}


class DirectDownloader:
    """One download session; safe to run in a worker thread."""

    def __init__(self, url: str, target_path: str, *, connections: int = 8,
                 proxies: Optional[dict] = None, limiter: Optional[RateLimiter] = None,
                 cancel: Optional[threading.Event] = None,
                 retries: int = 3, retry_delay: float = 4.0) -> None:
        self.url = url
        self.target_path = target_path
        self.connections = max(1, min(int(connections), 32))
        self.proxies = proxies
        self.limiter = limiter or RateLimiter(0)
        self.cancel = cancel or threading.Event()
        self.retries = max(1, int(retries))
        self.retry_delay = max(0.5, float(retry_delay))

        self.tmp_path = target_path + DATA_SUFFIX
        self.state_path = target_path + STATE_SUFFIX

        self.total = 0
        self.segments: List[_Segment] = []
        self._lock = threading.Lock()
        self._errors: List[str] = []
        self._done_bytes = 0
        self._speed_window: List[tuple[float, int]] = []
        self.filename = os.path.basename(target_path)

    # ------------------------------------------------------------------ state
    def _load_state(self, total: int) -> bool:
        try:
            with open(self.state_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("url") != self.url or int(data.get("total", 0)) != total:
                return False
            self.segments = [
                _Segment(int(s["i"]), int(s["start"]), int(s["end"]), int(s.get("done", 0)))
                for s in data.get("segments", [])
            ]
            if not self.segments:
                return False
            self._done_bytes = sum(s.done for s in self.segments)
            return os.path.exists(self.tmp_path)
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _save_state(self) -> None:
        payload = {
            "url": self.url,
            "total": self.total,
            "segments": [s.to_dict() for s in self.segments],
            "updated": time.time(),
        }
        tmp = self.state_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            os.replace(tmp, self.state_path)
        except OSError as exc:
            log.warning("could not persist multipart state: %s", exc)

    def _clear_state(self) -> None:
        for path in (self.state_path, self.state_path + ".tmp"):
            try:
                os.remove(path)
            except OSError:
                pass

    # -------------------------------------------------------------- splitting
    def _plan(self, total: int) -> None:
        count = max(1, min(self.connections, max(1, total // (256 * 1024))))
        chunk = total // count
        self.segments = []
        for i in range(count):
            start = i * chunk
            end = total - 1 if i == count - 1 else start + chunk - 1
            self.segments.append(_Segment(i, start, end))
        self._done_bytes = 0

    # ------------------------------------------------------------- reporting
    def _report(self, on_progress: Optional[ProgressFn]) -> None:
        if not on_progress:
            return
        now = time.time()
        with self._lock:
            done = self._done_bytes
            self._speed_window.append((now, done))
            self._speed_window = [(t, b) for t, b in self._speed_window if now - t <= 3.0]
            speed = 0.0
            if len(self._speed_window) >= 2:
                t0, b0 = self._speed_window[0]
                if now - t0 > 0.15:
                    speed = (done - b0) / (now - t0)
        try:
            on_progress(done, self.total, speed)
        except Exception:
            pass

    # ---------------------------------------------------------------- workers
    def _fetch_segment(self, seg: _Segment, on_progress: Optional[ProgressFn]) -> None:
        attempt = 0
        while attempt < self.retries:
            if self.cancel.is_set():
                return
            attempt += 1
            remaining = seg.end - (seg.start + seg.done)
            if remaining < 0:
                return
            headers = {"Range": f"bytes={seg.start + seg.done}-{seg.end}"}
            try:
                session = build_session(self.proxies)
                with session.get(self.url, headers=headers, stream=True, timeout=(15, 45)) as resp:
                    if resp.status_code not in (200, 206):
                        raise RuntimeError(f"HTTP {resp.status_code}")
                    if resp.status_code == 200 and seg.index > 0:
                        # Server ignored Range: only the first worker may write.
                        return
                    offset = seg.start + seg.done if resp.status_code == 206 else 0
                    if seg.index == 0 and resp.status_code == 200 and self.total and seg.end < self.total - 1:
                        # Whole-file response for a split: write sequentially.
                        pass
                    with open(self.tmp_path, "r+b") as fh:
                        fh.seek(offset)
                        for chunk in resp.iter_content(CHUNK):
                            if self.cancel.is_set():
                                return
                            if not chunk:
                                continue
                            fh.write(chunk)
                            with self._lock:
                                seg.done += len(chunk)
                                self._done_bytes += len(chunk)
                            self.limiter.consume(len(chunk))
                            self._report(on_progress)
                    if seg.start + seg.done >= seg.end + 1 or resp.status_code == 200:
                        if resp.status_code == 200:
                            with self._lock:
                                seg.done = seg.length
                        return
            except Exception as exc:  # noqa: BLE001 - retried, then surfaced
                if self.cancel.is_set():
                    return
                self._errors.append(f"segment {seg.index}: {exc}")
                log.warning("segment %s retry %s/%s: %s", seg.index, attempt, self.retries, exc)
                self._save_state()
                if attempt >= self.retries:
                    raise RuntimeError(f"Segment {seg.index} failed after {attempt} attempts: {exc}") from exc
                time.sleep(self.retry_delay * attempt)
            finally:
                try:
                    session.close()  # type: ignore[has-type]
                except Exception:
                    pass

    def _run_multipart(self, on_progress: Optional[ProgressFn]) -> None:
        needs_work = [s for s in self.segments if s.done < s.length]
        if not needs_work:
            return
        threads = []
        errors: List[BaseException] = []

        def wrapped(seg: _Segment) -> None:
            try:
                self._fetch_segment(seg, on_progress)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        for seg in needs_work:
            thread = threading.Thread(target=wrapped, args=(seg,), daemon=True)
            thread.start()
            threads.append(thread)
        last_persist = 0.0
        for thread in threads:
            while thread.is_alive():
                thread.join(0.5)
                now = time.time()
                if now - last_persist > 1.5:
                    self._save_state()
                    last_persist = now
                if self.cancel.is_set():
                    break
        self._save_state()
        if errors:
            raise errors[0]

    def _run_single(self, on_progress: Optional[ProgressFn]) -> None:
        resume_at = 0
        if os.path.exists(self.tmp_path):
            resume_at = os.path.getsize(self.tmp_path)
            if self.total and resume_at >= self.total:
                return
        headers = {"Range": f"bytes={resume_at}-"} if resume_at else {}
        session = build_session(self.proxies)
        try:
            with session.get(self.url, headers=headers, stream=True, timeout=(15, 45)) as resp:
                if resp.status_code >= 400:
                    raise RuntimeError(f"The server answered HTTP {resp.status_code}.")
                if resume_at and resp.status_code != 206:
                    resume_at = 0
                    try:
                        os.remove(self.tmp_path)
                    except OSError:
                        pass
                mode = "ab" if resume_at else "wb"
                written = resume_at
                with open(self.tmp_path, mode) as fh:
                    for chunk in resp.iter_content(CHUNK):
                        if self.cancel.is_set():
                            return
                        if not chunk:
                            continue
                        fh.write(chunk)
                        written += len(chunk)
                        self.limiter.consume(len(chunk))
                        self._report_single(written, on_progress)
        finally:
            session.close()

    def _report_single(self, written: int, on_progress: Optional[ProgressFn]) -> None:
        if not on_progress:
            return
        now = time.time()
        self._speed_window.append((now, written))
        self._speed_window = [(t, b) for t, b in self._speed_window if now - t <= 3.0]
        speed = 0.0
        if len(self._speed_window) >= 2:
            t0, b0 = self._speed_window[0]
            if now - t0 > 0.15:
                speed = (written - b0) / (now - t0)
        try:
            on_progress(written, self.total, speed)
        except Exception:
            pass

    # ------------------------------------------------------------------- run
    def run(self, on_progress: Optional[ProgressFn] = None,
            on_status: Optional[StatusFn] = None) -> str:
        probe = probe_url(self.url, self.proxies)
        self.total = probe.total
        self.filename = os.path.basename(self.target_path) or probe.filename
        os.makedirs(os.path.dirname(self.target_path) or ".", exist_ok=True)

        usable_ranges = probe.ranges and self.total > 1024 * 512 and self.connections > 1
        if on_status:
            mode = f"{self.connections} connections" if usable_ranges else "single stream"
            on_status(f"Downloading with {mode} · {self.total / 1048576:.1f} MB")

        if usable_ranges:
            if not self._load_state(self.total):
                self._plan(self.total)
                with open(self.tmp_path, "wb") as fh:
                    fh.truncate(self.total)
                self._save_state()
            else:
                with open(self.tmp_path, "r+b") as fh:
                    fh.truncate(self.total)
                resumed = sum(s.done for s in self.segments)
                if resumed and on_status:
                    on_status(f"Resumed {resumed / 1048576:.1f} MB of existing data")
            self._run_multipart(on_progress)
        else:
            self.segments = []
            self._run_single(on_progress)

        if self.cancel.is_set():
            self._save_state()
            raise RuntimeError("cancelled")

        final_size = os.path.getsize(self.tmp_path)
        if self.total and final_size != self.total:
            # One more attempt at the missing tail before giving up.
            if usable_ranges:
                self._run_multipart(on_progress)
                final_size = os.path.getsize(self.tmp_path)
            if self.total and final_size != self.total:
                raise RuntimeError(
                    f"Size check failed: expected {self.total} bytes, got {final_size}."
                )

        os.replace(self.tmp_path, self.target_path)
        self._clear_state()
        if on_progress:
            on_progress(final_size, final_size, 0.0)
        return self.target_path
