"""Solve JavaScript bot-checks without PhantomJS.

yt-dlp's PornHub extractor falls back to a headless *PhantomJS* browser when the
site returns its JavaScript challenge. PhantomJS has been dead for years and
nobody ships it, so every visitor to that page got "PhantomJS not found".

This module replaces that wrapper with an in-process JavaScript engine:
PySide6 already bundles JavaScriptCore (QJSEngine), so the page's own scripts
can be evaluated with a small DOM shim, the cookies they set are read back and
handed to the extractor's cookie jar. No download, no installer, no Node.

If Qt's JS engine is somehow unavailable the solver degrades to an installed
Node/Bun runtime, and only then raises a readable error.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from typing import Iterable, List, Tuple

from ..logger import log

# Markers the PornHub extractor uses to detect the challenge page.
CHALLENGE_PATTERNS = (
    r'<body\b[^>]+onload=["\']go\(\)',
    r'document\.cookie\s*=\s*["\']RNKEY=',
    r'document\.location\.reload\(true\)',
)

_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
_SRC_ATTR_RE = re.compile(r'\bsrc\s*=\s*["\']([^"\']+)["\']', re.I)

# A tiny DOM so obfuscated challenge code can run unmodified. Everything the
# script never touches resolves to a chainable no-op.
_HARNESS = r"""
(function () {
  var __cookies = [];
  var __jar = {};

  // Only the leading ``name=value`` is a cookie; the rest are attributes
  // (path/domain/expires) and must not be handed to the cookie jar.
  function pair(text) {
    var head = String(text).split(';')[0];
    var i = head.indexOf('=');
    if (i <= 0) { return []; }
    return [head.slice(0, i).trim(), head.slice(i + 1).trim()];
  }

  var noop = function () { return document; };
  var target = {
    get cookie() {
      return Object.keys(__jar).map(function (k) { return k + '=' + __jar[k]; }).join('; ');
    },
    set cookie(value) {
      var p = pair(value);
      if (p.length === 2 && p[1]) {
        __jar[p[0]] = p[1];
        __cookies.push([p[0], p[1]]);
      }
    },
    readyState: 'complete',
    referrer: 'https://www.pornhub.com/',
    write: function () { return true; },
    writeln: function () { return true; },
    getElementById: function () { return null; },
    getElementsByTagName: function () { return []; },
    querySelector: function () { return null; },
    querySelectorAll: function () { return []; },
    createElement: function () { return document; },
    addEventListener: function () { return true; },
    removeEventListener: function () { return true; }
  };

  var document = new Proxy(target, {
    get: function (t, k) { return (k in t) ? t[k] : noop; },
    set: function (t, k, v) { t[k] = v; return true; }
  });

  var location = {
    href: __URL__, protocol: 'https:', host: __HOST__,
    hostname: __HOST__, pathname: '/', search: '', hash: '',
    reload: function () { return true; },
    replace: function () { return true; },
    assign: function () { return true; },
    toString: function () { return __URL__; }
  };

  var navigator = {
    userAgent: __UA__, appName: 'Netscape', appVersion: __UA__,
    platform: 'Win32', language: 'en-US',
    languages: ['en-US', 'en'], hardwareConcurrency: 8,
    cookieEnabled: true, webdriver: undefined, plugins: [],
    maxTouchPoints: 0
  };

  var screen = {
    width: 1920, height: 1080, availWidth: 1920, availHeight: 1040,
    colorDepth: 24, pixelDepth: 24
  };

  var storage = {
    _data: {},
    getItem: function (k) { return (k in this._data) ? this._data[k] : null; },
    setItem: function (k, v) { this._data[k] = String(v); },
    removeItem: function (k) { delete this._data[k]; }
  };

  var timers = [];
  function setTimeout(fn) { if (typeof fn === 'function') { timers.push(fn); } return 1; }
  function setInterval() { return 1; }
  function clearTimeout() { return true; }
  function clearInterval() { return true; }

  var exports = {
    document: document, location: location, navigator: navigator,
    screen: screen, localStorage: storage, sessionStorage: storage,
    setTimeout: setTimeout, setInterval: setInterval,
    clearTimeout: clearTimeout, clearInterval: clearInterval,
    console: { log: function () {}, warn: function () {}, error: function () {},
               info: function () {}, debug: function () {} },
    atob: function (s) { return __ATOB__ ? __ATOB__(s) : s; },
    btoa: function (s) { return __BTOA__ ? __BTOA__(s) : s; }
  };

  var window = exports;
  window.window = window;
  window.self = window;
  window.top = window;
  window.parent = window;
  window.document = document;
  window.location = location;
  window.navigator = navigator;
  window.__cookiesout = function () { return JSON.stringify(__cookies); };

  __SCRIPTS__
  timers.forEach(function (fn) { try { fn(); } catch (e) {} });

  return JSON.stringify(__cookies);
})();
"""


def _js_literal(value: str) -> str:
    return json.dumps(value or "")


def challenge_page(html: str) -> bool:
    return any(re.search(pattern, html or "", re.I) for pattern in CHALLENGE_PATTERNS)


def _inline_scripts(html: str) -> List[str]:
    scripts: List[str] = []
    for match in _SCRIPT_RE.finditer(html or ""):
        attrs, body = match.group(1) or "", match.group(2) or ""
        if _SRC_ATTR_RE.search(attrs):
            continue          # external file: cannot be fetched, not needed
        body = body.strip()
        if body:
            scripts.append(body)
    return scripts


def _build_source(html: str, url: str, user_agent: str) -> str:
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "www.pornhub.com")
    scripts = _inline_scripts(html)
    # The page's own code has to run inside the harness scope, so it is pasted
    # in rather than turned into a Function (which would lose ``document``).
    body = "\n".join(
        "try {(function(){\n%s\n})();} catch (__e) {}" % code for code in scripts
    )
    source = _HARNESS.replace("__SCRIPTS__", body)
    source = source.replace("__URL__", _js_literal(url))
    source = source.replace("__HOST__", _js_literal(host))
    source = source.replace("__UA__", _js_literal(user_agent))
    # atob/btoa exist inside Qt's engine already; keep the shim simple.
    source = source.replace("__ATOB__", "atob").replace("__BTOA__", "btoa")
    return source


def _run_qtjs(source: str) -> List[Tuple[str, str]]:
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine

    app = QCoreApplication.instance()          # required before QJSEngine
    if app is None:
        return []
    engine = QJSEngine()
    result = engine.evaluate(source)
    if result.isError():
        log.warning("challenge JS error: %s", result.toString())
        return []
    raw = result.toString()
    return _parse_cookies(raw)


def _run_node(source: str) -> List[Tuple[str, str]]:
    for name in ("node", "bun"):
        exe = shutil.which(name)
        if not exe:
            continue
        try:
            proc = subprocess.run(
                [exe, "-e", source], capture_output=True, timeout=20,
                text=True, encoding="utf-8", errors="replace",
            )
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("challenge runtime %s failed: %s", name, exc)
            continue
        if proc.returncode == 0 and proc.stdout.strip():
            return _parse_cookies(proc.stdout.strip().splitlines()[-1])
    return []


def _parse_cookies(raw: str) -> List[Tuple[str, str]]:
    try:
        data = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    cookies: List[Tuple[str, str]] = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            name, value = str(item[0]).strip(), str(item[1]).strip()
            if name and value:
                cookies.append((name, value))
    return cookies


def solve_cookies(html: str, url: str, user_agent: str) -> List[Tuple[str, str]]:
    """Return the cookies the page's own JavaScript would have written."""
    source = _build_source(html, url, user_agent)
    cookies = _run_qtjs(source)
    if not cookies:
        cookies = _run_node(source)
    return cookies


class _ExtractorShim:
    """Stands in for yt-dlp's PhantomJSwrapper inside the extractor."""

    def __init__(self, extractor, required_version=None, timeout: int = 10000) -> None:
        self.extractor = extractor
        self.timeout = timeout

    def get(self, url: str, html: str = "", *args, **kwargs):
        user_agent = ""
        try:
            user_agent = self.extractor.get_param("http_headers", {}).get("User-Agent") or ""
        except Exception:
            pass
        if not user_agent:
            user_agent = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
        cookies = solve_cookies(html, url, user_agent)
        if not cookies:
            log.warning("bot check at %s could not be solved (no cookies produced)", url)
            return html, []
        host = ""
        try:
            from urllib.parse import urlparse
            host = urlparse(url).hostname or ""
        except Exception:
            pass
        for name, value in cookies:
            try:
                self.extractor._set_cookie(host or "www.pornhub.com", name, value)
            except Exception:
                pass
        log.info("solved %s bot check: %d cookie(s)", host or url, len(cookies))
        return html, cookies

    def __del__(self) -> None:  # match the wrapper's interface
        pass


def install() -> None:
    """Swap PhantomJS for the in-process solver, once, at import time."""
    try:
        from yt_dlp.extractor import openload
    except Exception as exc:  # noqa: BLE001
        log.debug("challenge patch skipped: %s", exc)
        return
    try:
        from yt_dlp.extractor import pornhub
    except Exception:  # noqa: BLE001
        pornhub = None

    openload.PhantomJSwrapper = _ExtractorShim  # type: ignore[assignment]
    if pornhub is not None:
        pornhub.PhantomJSwrapper = _ExtractorShim  # type: ignore[assignment]
    log.debug("phantomjs dependency replaced with in-process JS engine")
