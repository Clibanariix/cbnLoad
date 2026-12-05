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


# Several small endpoints so one blocked host does not fail the whole test.
_TEST_TARGETS = (
    "https://api.ipify.org?format=json",
    "https://cloudflare.com/cdn-cgi/trace",
    "https://www.gstatic.com/generate_204",
)


def _socks_available() -> bool:
    try:
        import socks  # noqa: F401
        return True
    except Exception:
        return False


def _exit_ip(text: str) -> str:
    text = (text or "").strip()
    for line in text.splitlines():
        if line.startswith("ip="):
            return line[3:].strip()
    return text[:40]


def test_proxy(proxies: Optional[dict], timeout: float = 8.0) -> tuple[bool, str]:
    """Round-trip a tiny request through the proxy and report latency.

    Never raises: every failure mode comes back as a readable message, so a
    settings-page test can always re-enable its button.
    """
    target = str((proxies or {}).get("https") or (proxies or {}).get("http") or "")
    if target.lower().startswith("socks") and not _socks_available():
        return False, ("SOCKS proxies need the PySocks package — "
                       "run: pip install PySocks")
    last_error = ""
    for url in _TEST_TARGETS:
        started = time.time()
        try:
            resp = requests.get(url, proxies=proxies, timeout=timeout,
                                headers={"User-Agent": USER_AGENT},
                                allow_redirects=True)
            elapsed = (time.time() - started) * 1000
            if resp.status_code in (200, 204):
                if "ipify" in url:
                    try:
                        ip = resp.json().get("ip", "")
                    except ValueError:
                        ip = _exit_ip(resp.text)
                else:
                    ip = _exit_ip(resp.text)
                return True, f"Connected in {elapsed:.0f} ms · exit IP {ip or 'unknown'}"
            last_error = f"endpoint answered HTTP {resp.status_code}"
        except requests.exceptions.ProxyError as exc:
            return False, f"Proxy refused the connection: {_short(exc)}"
        except requests.exceptions.SSLError:
            return False, ("TLS handshake failed through the proxy — check the proxy "
                           "type (HTTP vs SOCKS5) and whether it supports HTTPS.")
        except requests.exceptions.Timeout:
            last_error = "timed out"
        except requests.exceptions.MissingSchema:
            return False, "The proxy address is invalid — fill host and port."
        except requests.exceptions.InvalidSchema as exc:
            return False, f"Unsupported proxy type: {_short(exc)}"
        except requests.exceptions.ConnectionError as exc:
            last_error = f"connection failed ({_short(exc)})"
        except Exception as exc:  # noqa: BLE001 - a test must never crash
            last_error = f"{exc.__class__.__name__}: {_short(exc)}"
    return False, f"Could not reach the test endpoints — {last_error or 'unknown error'}"


def _short(exc: BaseException, limit: int = 180) -> str:
    text = " ".join(str(exc).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
