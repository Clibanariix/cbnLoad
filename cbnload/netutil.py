"""Shared networking helpers: token-bucket throttle, UA, proxy probe."""
from __future__ import annotations

import threading
import time
from typing import Optional

import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 cbnLoad/2.0"
)


class RateLimiter:
    """Byte-bucket shared by every active connection of one download.

    A limit of 0 means unlimited (consume() returns immediately).
    """

    def __init__(self, bytes_per_second: float = 0) -> None:
        self.rate = max(0.0, float(bytes_per_second))
        self._lock = threading.Lock()
        self._allowance = self.rate
        self._stamp = time.monotonic()

    def configure(self, bytes_per_second: float) -> None:
        with self._lock:
            self.rate = max(0.0, float(bytes_per_second))
            self._allowance = min(self._allowance, self.rate) if self.rate else 0.0
            self._stamp = time.monotonic()

    def consume(self, amount: int) -> None:
        if self.rate <= 0 or amount <= 0:
            return
        with self._lock:
            now = time.monotonic()
            self._allowance = min(self.rate, self._allowance + (now - self._stamp) * self.rate)
            self._stamp = now
            self._allowance -= amount
            if self._allowance < 0:
                wait = -self._allowance / self.rate
            else:
                wait = 0.0
        if wait > 0:
            time.sleep(wait)


def build_session(proxies: Optional[dict] = None, timeout: float = 30.0) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
        "Connection": "keep-alive",
    })
    if proxies:
        session.proxies.update(proxies)
    session.request_timeout = timeout  # type: ignore[attr-defined]
    return session


def test_proxy(proxies: Optional[dict], timeout: float = 8.0) -> tuple[bool, str]:
    """Round-trip a tiny request through the proxy and report latency."""
    url = "https://api.ipify.org?format=json"
    started = time.time()
    try:
        resp = requests.get(url, proxies=proxies, timeout=timeout,
                            headers={"User-Agent": USER_AGENT})
        elapsed = (time.time() - started) * 1000
        if resp.status_code == 200:
            ip = ""
            try:
                ip = resp.json().get("ip", "")
            except ValueError:
                ip = resp.text.strip()[:40]
            return True, f"Connected in {elapsed:.0f} ms · exit IP {ip or 'unknown'}"
        return False, f"Proxy answered HTTP {resp.status_code}"
    except requests.exceptions.ProxyError as exc:
        return False, f"Proxy refused the connection: {exc}"
    except requests.exceptions.Timeout:
        return False, "Proxy connection timed out."
    except requests.exceptions.RequestException as exc:
        return False, f"Proxy test failed: {exc}"
