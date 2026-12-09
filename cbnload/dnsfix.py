"""Answer blocked hostnames ourselves when the system resolver lies.

A censoring DNS returns a blackhole address for the sites it blocks — Iran's
answers of ``10.10.34.35`` for every Google/YouTube name are the classic case.
TCP then hangs or resets, so YouTube "does not load at all" even though the
connection itself is fine and the VPN is up.

This module spots those impossible answers for a public name, re-asks a
DNS-over-HTTPS resolver that answers on a raw IP, and serves the real
addresses to ``socket.getaddrinfo`` for the whole process — yt-dlp, requests
and Qt all follow it.

Nothing is rewritten unless the system answer cannot be true for a public
host, and every failure falls straight back to the system answer.
"""
from __future__ import annotations

import ipaddress
import socket
import threading
import time
from typing import Dict, List, Optional, Tuple

from .logger import log

# Addresses that can never be a real public site.
_BOGUS_NETS = tuple(ipaddress.ip_network(net) for net in (
    "0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.168.0.0/16", "192.0.2.0/24",
))

# TUN-mode proxies (Clash, sing-box, Hiddify) hand out 198.18.0.0/15 on
# purpose — a fake IP is the correct answer there, never "poisoned".
_FAKE_IP_OK = ipaddress.ip_network("198.18.0.0/15")

# Names that legitimately live on a private address.
_LOCAL_SUFFIXES = (".local", ".localhost", ".lan", ".home", ".internal",
                   ".localdomain", ".arpa")

# Resolvers reachable by raw IP, so a poisoned lookup cannot take them out.
_ENDPOINTS = (
    ("https://1.1.1.1/dns-query", "cloudflare"),
    ("https://1.0.0.1/dns-query", "cloudflare"),
    ("https://dns.google/resolve", "google"),
)

_CACHE: Dict[str, Tuple[float, List[str]]] = {}
_LOCK = threading.Lock()
_DOWN_UNTIL = 0.0          # resolver back-off after repeated failures
_FAILS = 0
_PATCHED = False
_LAST_NOTE = ""

_TTL_MIN, _TTL_MAX = 30.0, 600.0
_REQUEST_TIMEOUT = (2.0, 4.0)


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _bogus(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if ip.version == 4 and ip in _FAKE_IP_OK:
        return False
    if ip.version == 6:
        # Censors love embedding the IPv4 blackhole inside an IPv6 answer
        # (2001:4188:2:600:10:10:34:35 is 10.10.34.35 wearing a wig).
        try:
            tail = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        except ValueError:
            return False
        for net in _BOGUS_NETS:
            if net.version == 4 and tail in net:
                return True
    if ip.is_loopback or ip.is_unspecified or ip.is_link_local:
        return True
    for net in _BOGUS_NETS:
        if ip.version == net.version and ip in net:
            return True
    return False


def _candidate(host: str) -> bool:
    """Only public names are ever re-resolved."""
    name = (host or "").strip().rstrip(".").lower()
    if not name or _is_ip_literal(name):
        return False
    if "." not in name:
        return False
    return not name.endswith(_LOCAL_SUFFIXES)


def _ask(endpoint: str, host: str) -> List[str]:
    import requests

    response = requests.get(
        endpoint, params={"name": host, "type": "A"},
        headers={"accept": "application/dns-json"}, timeout=_REQUEST_TIMEOUT,
    )
    if response.status_code != 200:
        return []
    payload = response.json()
    if not isinstance(payload, dict) or int(payload.get("Status", 0) or 0) != 0:
        return []
    found: List[str] = []
    for answer in payload.get("Answer") or []:
        if int(answer.get("type", 0) or 0) != 1:
            continue
        value = str(answer.get("data") or "").strip()
        if value and not _bogus(value) and value not in found:
            found.append(value)
    return found


def resolve(host: str) -> List[str]:
    """Public addresses for ``host`` from DoH, cached; empty on failure."""
    global _DOWN_UNTIL, _FAILS, _LAST_NOTE

    now = time.time()
    with _LOCK:
        hit = _CACHE.get(host)
        if hit and hit[0] > now:
            return list(hit[1])
        if now < _DOWN_UNTIL:
            return []

    for endpoint, label in _ENDPOINTS:
        try:
            ips = _ask(endpoint, host)
        except Exception:  # noqa: BLE001 - any transport problem is a miss
            ips = []
        if ips:
            with _LOCK:
                _FAILS = 0
                _CACHE[host] = (time.time() + _TTL_MAX, ips)
                _LAST_NOTE = f"{host} -> {ips[0]} (resolved over DoH via {label})"
            log.info("doh: %s resolved to %s", host, ", ".join(ips[:3]))
            return ips

    with _LOCK:
        _FAILS += 1
        if _FAILS >= 2:
            _DOWN_UNTIL = time.time() + 90.0
            _FAILS = 0
    return []


def last_note() -> str:
    with _LOCK:
        return _LAST_NOTE


def _patched_getaddrinfo(original):
    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        name = host.decode("ascii", "ignore") if isinstance(host, (bytes, bytearray)) else host
        if not isinstance(name, str) or not _candidate(name):
            return original(host, port, family, type, proto, flags)
        try:
            answer = original(host, port, family, type, proto, flags)
        except socket.gaierror:
            answer = []
        if answer and not any(_bogus(info[4][0]) for info in answer):
            return answer
        addresses = resolve(name)
        if not addresses:
            if answer:
                return answer
            raise socket.gaierror(f"could not resolve {name}")
        try:
            return original(addresses[0], port, family, type, proto, flags)
        except OSError:
            return answer or original(host, port, family, type, proto, flags)

    return getaddrinfo


def install() -> None:
    """Patch name resolution once, for the whole process."""
    global _PATCHED
    if _PATCHED or not hasattr(socket, "getaddrinfo"):
        return
    _PATCHED = True
    original = socket.getaddrinfo
    socket.getaddrinfo = _patched_getaddrinfo(original)  # type: ignore[assignment]
    log.debug("dns guard installed (blocked names resolve over DoH)")


def check(host: str) -> Optional[Tuple[bool, str]]:
    """``(looks_blocked, message)`` — used by the settings page test."""
    try:
        answer = socket.getaddrinfo(host, 443, socket.AF_INET)
    except OSError as exc:
        return True, f"{host} does not resolve: {exc}"
    if answer and not any(_bogus(info[4][0]) for info in answer):
        return False, f"{host} -> {answer[0][4][0]}"
    addresses = resolve(host)
    if addresses:
        return True, f"Blocked DNS answer for {host}; DoH gives {addresses[0]}"
    return True, f"{host} answers with a blocked address and DoH did not reply"
