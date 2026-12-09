#!/usr/bin/env python3
"""DeepCloner Intelligent Website Discovery Engine (Phase 2).

Discovers routes from sitemaps and bounded BFS internal links within allowed
origins, groups dynamic route patterns, detects duplicates/templates,
identifies pagination/tabs/nested nav, tracks coverage under strict crawl
budgets, and emits Evidence ID-linked discovery artifacts.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_engine  # noqa: E402

SCHEMA_ROUTE_GRAPH = "deepcloner-route-graph/v1"
SCHEMA_PAGE_INVENTORY = "deepcloner-page-inventory/v1"

UUID_SEG_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
HEX_SEG_RE = re.compile(r"^[0-9a-f]{8,}$", re.I)
NUM_SEG_RE = re.compile(r"^\d+$")
SLUG_MULTI_WORD_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){2,}$")


@dataclass
class CrawlBudget:
    max_pages: int = 30
    max_depth: int = 3
    max_time_sec: float = 30.0
    max_query_variants_per_path: int = 3


class _HtmlLinkStructureParser(HTMLParser):
    """Stdlib HTML parser extracting links, nav hints, pagination, tabs, forms, and DOM skeleton."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.nav_links: list[str] = []
        self.nested_nav: bool = False
        self.pagination_detected: bool = False
        self.tabs_detected: bool = False
        self.forms_count: int = 0
        self.search_detected: bool = False
        self.title: str = ""
        self._in_title: bool = False
        self._nav_depth: int = 0
        self._ul_depth_in_nav: int = 0
        self._skeleton_tags: list[str] = []
        self.headings: list[str] = []
        self._in_heading: bool = False
        self._heading_buf: list[str] = []
        self._text_len: int = 0
        self.article_count: int = 0
        self.card_list_hints: int = 0
        self.table_count: int = 0
        self.auth_form_detected: bool = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr = {k.lower(): (v or "") for k, v in attrs}
        if t not in ("script", "style", "meta", "link", "noscript"):
            if len(self._skeleton_tags) < 120:
                role = attr.get("role", "")
                self._skeleton_tags.append(f"{t}[{role}]" if role else t)

        if t == "title":
            self._in_title = True
        elif t in ("h1", "h2"):
            self._in_heading = True
            self._heading_buf = []
        elif t == "nav" or attr.get("role") == "navigation":
            self._nav_depth += 1
        elif t in ("ul", "ol") and self._nav_depth > 0:
            self._ul_depth_in_nav += 1
            if self._ul_depth_in_nav >= 2:
                self.nested_nav = True
        elif t == "article":
            self.article_count += 1
        elif t == "table":
            self.table_count += 1
        elif t == "form":
            self.forms_count += 1
            if "search" in attr.get("role", "").lower() or "search" in attr.get("action", "").lower():
                self.search_detected = True
        elif t == "input":
            itype = attr.get("type", "").lower()
            if itype == "password":
                self.auth_form_detected = True
            if itype == "search" or "search" in attr.get("name", "").lower() or "search" in attr.get("aria-label", "").lower():
                self.search_detected = True

        if attr.get("role") in ("tab", "tablist"):
            self.tabs_detected = True
        if attr.get("aria-label", "").lower().find("pagination") >= 0 or attr.get("rel", "").lower() in ("next", "prev"):
            self.pagination_detected = True

        if t == "a" and attr.get("href"):
            href = attr["href"].strip()
            if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
                self.links.append(href)
                if self._nav_depth > 0:
                    self.nav_links.append(href)
            if "page=" in href or attr.get("rel", "").lower() in ("next", "prev"):
                self.pagination_detected = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t in ("h1", "h2") and self._in_heading:
            self._in_heading = False
            txt = " ".join("".join(self._heading_buf).split())[:120]
            if txt:
                self.headings.append(txt)
        elif t == "nav" and self._nav_depth > 0:
            self._nav_depth -= 1
        elif t in ("ul", "ol") and self._ul_depth_in_nav > 0:
            self._ul_depth_in_nav -= 1

    def handle_data(self, data: str) -> None:
        cleaned = data.strip()
        if cleaned:
            self._text_len += len(cleaned)
        if self._in_title:
            self.title = (self.title + " " + cleaned).strip()[:120]
        if self._in_heading:
            self._heading_buf.append(data)

    @property
    def skeleton_hash(self) -> str:
        sig = "|".join(self._skeleton_tags[:80])
        return hashlib.sha256(sig.encode("utf-8")).hexdigest()[:12]


def normalize_in_scope_url(raw_url: str, base_url: str, allowed_origins: set[str]) -> str | None:
    """Resolve URL against base_url, enforce http/https & allowed_origins, strip fragment & credentials."""
    try:
        resolved = urljoin(base_url, str(raw_url).strip())
        u = urlsplit(resolved)
    except ValueError:
        return None
    if u.scheme.lower() not in ("http", "https") or not u.hostname:
        return None
    if u.username or u.password:
        return None
    port_part = f":{u.port}" if u.port else ""
    origin = f"{u.scheme.lower()}://{u.hostname.lower()}{port_part}"
    if origin not in allowed_origins:
        return None
    path = u.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query_items = sorted(parse_qsl(u.query, keep_blank_values=False))
    from urllib.parse import urlencode
    clean_q = urlencode(query_items)
    return urlunsplit((u.scheme.lower(), f"{u.hostname.lower()}{port_part}", path, clean_q, ""))


def generalize_route_pattern(path: str, sibling_paths: list[str] | None = None) -> tuple[str, bool]:
    """Infer route pattern such as /products/:id or /blog/:slug without hardcoding specific domains."""
    segs = [s for s in (path or "/").split("/") if s]
    if not segs:
        return "/", False
    out: list[str] = []
    dynamic = False
    for idx, seg in enumerate(segs):
        if NUM_SEG_RE.match(seg) or UUID_SEG_RE.match(seg) or HEX_SEG_RE.match(seg):
            out.append(":id")
            dynamic = True
        elif idx == len(segs) - 1 and SLUG_MULTI_WORD_RE.match(seg):
            out.append(":slug")
            dynamic = True
        else:
            out.append(seg)

    # Also detect variable segment across siblings sharing same prefix & length
    if sibling_paths and not dynamic:
        same_len = [
            [s for s in sp.split("/") if s]
            for sp in sibling_paths
            if len([s for s in sp.split("/") if s]) == len(segs)
        ]
        if len(same_len) >= 3:
            for idx in range(len(segs)):
                vals_at_idx = {row[idx] for row in same_len}
                prefix_match = sum(1 for row in same_len if row[:idx] == segs[:idx])
                if prefix_match >= 3 and len(vals_at_idx) >= 3 and idx > 0:
                    out[idx] = ":param"
                    dynamic = True

    return "/" + "/".join(out), dynamic


def classify_template(parsed: _HtmlLinkStructureParser, path: str, http_status: int | None = None) -> str:
    """Classify page template from generic HTML semantics (never target-specific selectors)."""
    low = path.lower()
    if parsed.auth_form_detected or (http_status in (401, 403) or "/login" in low or "/signin" in low):
        return "auth_gate"
    if parsed.table_count >= 1 or "dashboard" in low or "metrics" in low:
        return "dashboard"
    if parsed.article_count >= 3 or parsed.pagination_detected:
        return "list_catalog"
    if parsed.forms_count >= 1 and ("settings" in low or "profile" in low or "checkout" in low or "contact" in low):
        return "form"
    if path in ("/", "") or low in ("/home", "/index.html"):
        return "landing"
    if parsed.article_count == 1 or (parsed._text_len > 600 and parsed.forms_count == 0):
        return "article_or_detail"
    if len(parsed.links) >= 4:
        return "directory"
    return "unknown"


def parse_sitemap_xml(xml_text: str, allowed_origins: set[str], base_url: str) -> list[str]:
    """Parse sitemap <loc> entries safely within allowed_origins."""
    urls: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return urls
    for elem in root.iter():
        if elem.tag.endswith("loc") and elem.text:
            norm = normalize_in_scope_url(elem.text.strip(), base_url, allowed_origins)
            if norm and norm not in urls:
                urls.append(norm)
    return urls


def _origin_of(raw_url: str) -> str:
    p = urlsplit(str(raw_url).strip())
    if not p.scheme or not p.hostname:
        return ""
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme.lower()}://{p.hostname.lower()}{port}"


def _parse_ip_part(part: str) -> int | None:
    s = part.strip()
    if not s:
        return None
    try:
        if s.lower().startswith("0x"):
            val = int(s[2:], 16) if len(s) > 2 else -1
        elif s.startswith("0") and len(s) > 1:
            if not all(c in "01234567" for c in s):
                return None
            val = int(s, 8)
        elif s.isdigit():
            val = int(s, 10)
        else:
            return None
        return val if val >= 0 else None
    except ValueError:
        return None


def _normalize_abnormal_ipv4(raw_host: str) -> str | None:
    """Normalize dotted, octal, hex, shorthand (`127.1`), or integer (`2130706433`) IPv4 forms."""
    import ipaddress

    h = str(raw_host or "").strip().lower().rstrip(".")
    if not h or ":" in h:
        return None
    try:
        return str(ipaddress.IPv4Address(h))
    except ValueError:
        pass
    parts = h.split(".")
    if not (1 <= len(parts) <= 4):
        return None
    nums = [_parse_ip_part(p) for p in parts]
    if any(n is None for n in nums):
        return None
    n_list = [int(n) for n in nums if n is not None]
    if len(n_list) == 1:
        if n_list[0] > 0xFFFFFFFF:
            return None
        ip_int = n_list[0]
    elif len(n_list) == 2:
        if n_list[0] > 0xFF or n_list[1] > 0xFFFFFF:
            return None
        ip_int = (n_list[0] << 24) | n_list[1]
    elif len(n_list) == 3:
        if n_list[0] > 0xFF or n_list[1] > 0xFF or n_list[2] > 0xFFFF:
            return None
        ip_int = (n_list[0] << 24) | (n_list[1] << 16) | n_list[2]
    else:
        if any(n > 0xFF for n in n_list):
            return None
        ip_int = (n_list[0] << 24) | (n_list[1] << 16) | (n_list[2] << 8) | n_list[3]
    return str(ipaddress.IPv4Address(ip_int))


_IANA_SPECIAL_IPV4: tuple[tuple[ipaddress.IPv4Network, str], ...] = (
    (ipaddress.IPv4Network("0.0.0.0/8"), "blocked_unspecified"),
    (ipaddress.IPv4Network("10.0.0.0/8"), "blocked_rfc1918_10"),
    (ipaddress.IPv4Network("100.64.0.0/10"), "blocked_cgnat"),
    (ipaddress.IPv4Network("169.254.0.0/16"), "blocked_link_local_metadata"),
    (ipaddress.IPv4Network("172.16.0.0/12"), "blocked_rfc1918_172"),
    (ipaddress.IPv4Network("192.0.0.0/24"), "blocked_ietf_protocol_assignments"),
    (ipaddress.IPv4Network("192.0.2.0/24"), "blocked_documentation"),
    (ipaddress.IPv4Network("192.31.196.0/24"), "blocked_as112"),
    (ipaddress.IPv4Network("192.52.193.0/24"), "blocked_amt"),
    (ipaddress.IPv4Network("192.88.99.0/24"), "blocked_6to4_relay"),
    (ipaddress.IPv4Network("192.168.0.0/16"), "blocked_rfc1918_192"),
    (ipaddress.IPv4Network("192.175.48.0/24"), "blocked_as112_delegation"),
    (ipaddress.IPv4Network("198.18.0.0/15"), "blocked_benchmarking"),
    (ipaddress.IPv4Network("198.51.100.0/24"), "blocked_documentation"),
    (ipaddress.IPv4Network("203.0.113.0/24"), "blocked_documentation"),
    (ipaddress.IPv4Network("224.0.0.0/4"), "blocked_multicast"),
    (ipaddress.IPv4Network("240.0.0.0/4"), "blocked_reserved"),
)

_IANA_SPECIAL_IPV6: tuple[tuple[ipaddress.IPv6Network, str], ...] = (
    (ipaddress.IPv6Network("::/128"), "blocked_unspecified"),
    (ipaddress.IPv6Network("::ffff:0:0:0/96"), "blocked_ipv4_translated"),
    (ipaddress.IPv6Network("64:ff9b:1::/48"), "blocked_nat64_local_use"),
    (ipaddress.IPv6Network("100::/64"), "blocked_discard_only"),
    (ipaddress.IPv6Network("2001::/32"), "blocked_teredo"),
    (ipaddress.IPv6Network("2001:2::/48"), "blocked_benchmarking"),
    (ipaddress.IPv6Network("2001:3::/32"), "blocked_amt"),
    (ipaddress.IPv6Network("2001:4:112::/48"), "blocked_as112"),
    (ipaddress.IPv6Network("2001:10::/28"), "blocked_orchid"),
    (ipaddress.IPv6Network("2001:20::/28"), "blocked_orchidv2"),
    (ipaddress.IPv6Network("2001::/23"), "blocked_ietf_protocol_assignments"),
    (ipaddress.IPv6Network("2001:db8::/32"), "blocked_documentation"),
    (ipaddress.IPv6Network("2002::/16"), "blocked_6to4"),
    (ipaddress.IPv6Network("3fff::/20"), "blocked_documentation"),
    (ipaddress.IPv6Network("fc00::/7"), "blocked_ula_private"),
    (ipaddress.IPv6Network("fe80::/10"), "blocked_link_local"),
    (ipaddress.IPv6Network("fec0::/10"), "blocked_site_local"),
    (ipaddress.IPv6Network("ff00::/8"), "blocked_multicast"),
)


def _check_ip_allowed(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_loopback: bool = False,
) -> tuple[bool, str]:
    """Validate an IPv4/IPv6 object against all IANA special-purpose ranges."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.is_loopback:
            return (True, "ok") if allow_loopback else (False, "blocked_loopback")
        if int(ip_obj) == 0:
            return False, "blocked_unspecified"
        if ip_obj.ipv4_mapped is not None:
            return _check_ip_allowed(ip_obj.ipv4_mapped, allow_loopback=allow_loopback)
        v6_int = int(ip_obj)
        # Extract embedded IPv4 from NAT64 Well-Known Prefix (64:ff9b::/96) or IPv4-compatible (::/96)
        if (v6_int >> 32) in (0x0064FF9B0000000000000000, 0) and v6_int > 1:
            return _check_ip_allowed(ipaddress.IPv4Address(v6_int & 0xFFFFFFFF), allow_loopback=allow_loopback)
        for net, reason in _IANA_SPECIAL_IPV6:
            if ip_obj in net:
                return False, reason
        if ip_obj.is_link_local:
            return False, "blocked_link_local"
        if ip_obj.is_private or ip_obj.is_reserved or ip_obj.is_multicast or ip_obj.is_unspecified:
            return False, "blocked_private_or_reserved_network"
        if not ip_obj.is_global:
            return False, "blocked_non_global"
        return True, "ok"

    if ip_obj.is_loopback:
        return (True, "ok") if allow_loopback else (False, "blocked_loopback")
    for net, reason in _IANA_SPECIAL_IPV4:
        if ip_obj in net:
            return False, reason
    if ip_obj.is_link_local:
        return False, "blocked_link_local_metadata"
    if ip_obj.is_private or ip_obj.is_reserved or ip_obj.is_multicast or ip_obj.is_unspecified:
        return False, "blocked_private_or_reserved_network"
    if not ip_obj.is_global:
        return False, "blocked_non_global"
    return True, "ok"


def _build_pinned_request_url(raw_url: str, pinned_ip: str, *, allow_loopback: bool = False) -> str:
    """Reconstruct request URL anchored solely to the validated pinned IP literal."""
    u = urlsplit(str(raw_url))
    scheme = "https" if u.scheme.lower() == "https" else "http"
    ip_obj = ipaddress.ip_address(pinned_ip)
    ok, reason = _check_ip_allowed(ip_obj, allow_loopback=allow_loopback)
    if not ok:
        raise PermissionError(f"ssrf_blocked:{reason}")
    host_lit = f"[{ip_obj}]" if ip_obj.version == 6 else str(ip_obj)
    netloc = f"{host_lit}:{u.port}" if u.port else host_lit
    path = u.path if u.path.startswith("/") else (f"/{u.path}" if u.path else "/")
    return urlunsplit((scheme, netloc, path, u.query, ""))


def resolve_and_pin_host(
    raw_host: str,
    port: int,
    *,
    allow_loopback: bool = False,
    resolve_dns: bool = False,
) -> tuple[bool, str, str | None]:
    """Validate normalized/abnormal IP or hostname and resolve DNS once cleanly."""
    import socket

    host = str(raw_host or "").strip().lower().rstrip(".").strip("[]")
    if not host or host in {"metadata.google.internal", "metadata.goog", "instance-data"} or host.endswith(".internal"):
        return False, "blocked_metadata_or_internal_hostname", None

    norm_v4 = _normalize_abnormal_ipv4(host)
    if norm_v4:
        ok, reason = _check_ip_allowed(ipaddress.IPv4Address(norm_v4), allow_loopback=allow_loopback)
        return ok, reason, (norm_v4 if ok else None)

    try:
        ip_lit = ipaddress.ip_address(host)
        ok, reason = _check_ip_allowed(ip_lit, allow_loopback=allow_loopback)
        return ok, reason, (str(ip_lit) if ok else None)
    except ValueError:
        pass

    if host == "localhost":
        return (True, "ok", "127.0.0.1") if allow_loopback else (False, "blocked_loopback", None)

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
            pinned: str | None = None
            for info in infos:
                addr_str = info[4][0].split("%")[0]
                ok, reason = _check_ip_allowed(ipaddress.ip_address(addr_str), allow_loopback=allow_loopback)
                if not ok:
                    return False, reason, None
                if pinned is None:
                    pinned = addr_str
            if not pinned:
                return False, "dns_resolution_empty", None
            return True, "ok", pinned
        except OSError:
            return False, "dns_resolution_failed", None
    return True, "ok", None


def resolve_and_pin_url(
    raw_url: str,
    *,
    allow_loopback: bool = False,
    resolve_dns: bool = False,
    allow_ws: bool = False,
) -> tuple[bool, str, str | None]:
    """Validate outbound URL (including abnormal IP forms) & resolve DNS once cleanly."""
    try:
        parsed = urlsplit(str(raw_url).strip())
    except ValueError:
        return False, "malformed_url", None
    allowed_schemes = ("http", "https", "ws", "wss") if allow_ws else ("http", "https")
    if parsed.scheme.lower() not in allowed_schemes or not parsed.hostname:
        return False, "unsupported_scheme_or_host", None
    if parsed.username or parsed.password:
        return False, "blocked_embedded_credentials", None
    default_port = 443 if parsed.scheme.lower() in ("https", "wss") else 80
    return resolve_and_pin_host(
        parsed.hostname,
        parsed.port or default_port,
        allow_loopback=allow_loopback,
        resolve_dns=resolve_dns,
    )


def validate_outbound_url(raw_url: str, *, allow_loopback: bool = False, resolve_dns: bool = False, allow_ws: bool = False) -> tuple[bool, str]:
    """Block SSRF against cloud metadata, link-local, CGNAT, private RFC1918/ULA networks, and non-HTTP schemes."""
    ok, reason, _ = resolve_and_pin_url(raw_url, allow_loopback=allow_loopback, resolve_dns=resolve_dns, allow_ws=allow_ws)
    return ok, reason


def _pinned_http_bytes_fetch(
    raw_url: str,
    *,
    allow_loopback: bool = False,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body_bytes: bytes | None = None,
    timeout: float = 12.0,
) -> tuple[int, dict[str, str], bytes]:
    """Single-DNS-lookup pinned HTTP/HTTPS fetch returning raw bytes + headers for browser route fulfillment."""
    import http.client
    import ssl

    cur_url = str(raw_url)
    cur_method = method.upper()
    cur_body = body_bytes
    for _hop in range(6):
        ok, reason, pinned_ip = resolve_and_pin_url(cur_url, allow_loopback=allow_loopback, resolve_dns=True, allow_ws=False)
        if not ok or not pinned_ip:
            raise PermissionError(f"ssrf_blocked:{reason}")
        ip_obj = ipaddress.ip_address(pinned_ip)
        ok_ip, reason_ip = _check_ip_allowed(ip_obj, allow_loopback=allow_loopback)
        if not ok_ip:
            raise PermissionError(f"ssrf_blocked:{reason_ip}")
        pinned_addr = str(ip_obj)
        u = urlsplit(cur_url)
        scheme = "https" if u.scheme.lower() == "https" else "http"
        port = int(u.port or (443 if scheme == "https" else 80))
        orig_host = u.hostname or ""
        req_path = u.path if u.path.startswith("/") else (f"/{u.path}" if u.path else "/")
        req_target = f"{req_path}?{u.query}" if u.query else req_path
        if any(c in req_target for c in ("\r", "\n", "\x00")):
            raise PermissionError("ssrf_blocked:invalid_request_target")
        req_hdrs = {
            k: v
            for k, v in (headers or {}).items()
            if k.lower() not in ("host", "content-length", "connection", "proxy-connection")
        }
        req_hdrs["Host"] = u.netloc
        req_hdrs["Connection"] = "close"

        pinned_http_cls, pinned_https_cls = _make_pinned_conn_classes(pinned_addr, orig_host)
        conn: http.client.HTTPConnection = (
            pinned_https_cls(pinned_addr, port=port, timeout=timeout, context=ssl.create_default_context())
            if scheme == "https"
            else pinned_http_cls(pinned_addr, port=port, timeout=timeout)
        )
        try:
            conn.request(
                cur_method,
                req_target,
                body=(cur_body if cur_method not in ("GET", "HEAD") else None),
                headers=req_hdrs,
            )
            resp = conn.getresponse()
            raw = resp.read(8 * 1024 * 1024)
            out_hdrs = {
                k: v
                for k, v in resp.getheaders()
                if k.lower() not in ("transfer-encoding", "content-encoding")
            }
            if resp.status in (301, 302, 303, 307, 308):
                loc = resp.getheader("Location")
                if loc:
                    cur_url = urljoin(cur_url, loc)
                    if resp.status in (301, 302, 303):
                        cur_method = "GET"
                        cur_body = None
                    continue
            return int(resp.status), out_hdrs, raw
        finally:
            conn.close()
    raise PermissionError("blocked_too_many_redirects")


class SsrfValidatingProxy:
    """Local 127.0.0.1 HTTP + CONNECT egress proxy enforcing single-lookup IP pinning on actual sockets."""

    def __init__(self, *, allow_loopback: bool = False) -> None:
        import http.server
        import select
        import socket
        import socketserver
        import threading

        self.allow_loopback = allow_loopback
        self.blocked_events: list[dict[str, str]] = []
        self._stop_event = threading.Event()
        proxy_ref = self

        class _ProxyHandler(http.server.BaseHTTPRequestHandler):
            timeout = 5.0

            def do_CONNECT(self) -> None:  # noqa: N802
                host_port = self.path
                if ":" in host_port and not host_port.endswith("]"):
                    host, port_s = host_port.rsplit(":", 1)
                    try:
                        port = int(port_s)
                    except ValueError:
                        self.send_error(400, "Invalid CONNECT target")
                        return
                else:
                    host, port = host_port, 443
                if port < 1 or port > 65535:
                    self.send_error(400, "Invalid CONNECT port")
                    return
                ok, reason, pinned_ip = resolve_and_pin_host(host, port, allow_loopback=proxy_ref.allow_loopback, resolve_dns=True)
                if not ok or not pinned_ip:
                    proxy_ref.blocked_events.append({"kind": "proxy_connect_or_ws", "url": host_port, "reason": reason})
                    self.send_error(403, f"SSRF blocked: {reason}")
                    return
                try:
                    upstream = socket.create_connection((pinned_ip, port), timeout=10.0)
                except OSError as exc:
                    self.send_error(502, f"Connect failed: {exc}")
                    return
                self.send_response(200, "Connection Established")
                self.end_headers()
                socks = [self.connection, upstream]
                try:
                    idle_ticks = 0
                    while not proxy_ref._stop_event.is_set():
                        r, _, _ = select.select(socks, [], [], 1.0)
                        if not r:
                            idle_ticks += 1
                            if idle_ticks >= 30:
                                break
                            continue
                        idle_ticks = 0
                        for s in r:
                            data = s.recv(16384)
                            if not data:
                                return
                            target = upstream if s is self.connection else self.connection
                            target.sendall(data)
                except OSError:
                    pass
                finally:
                    upstream.close()

            def _proxy_http(self) -> None:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    body = self.rfile.read(length) if length > 0 else None
                    st, hdrs, raw = _pinned_http_bytes_fetch(
                        self.path,
                        allow_loopback=proxy_ref.allow_loopback,
                        method=self.command,
                        headers=dict(self.headers),
                        body_bytes=body,
                    )
                    self.send_response(st)
                    for k, v in hdrs.items():
                        self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(raw)
                except PermissionError as exc:
                    proxy_ref.blocked_events.append({"kind": "proxy_http", "url": self.path, "reason": str(exc)})
                    self.send_error(403, str(exc))
                except Exception as exc:
                    self.send_error(502, str(exc))

            do_GET = _proxy_http  # noqa: N815
            do_POST = _proxy_http  # noqa: N815
            do_HEAD = _proxy_http  # noqa: N815
            do_PUT = _proxy_http  # noqa: N815
            do_DELETE = _proxy_http  # noqa: N815
            do_OPTIONS = _proxy_http  # noqa: N815

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        class _ThreadedProxy(socketserver.ThreadingMixIn, http.server.HTTPServer):
            allow_reuse_address = True
            daemon_threads = True
            block_on_close = False

        self._srv = _ThreadedProxy(("127.0.0.1", 0), _ProxyHandler)
        self.server_url = f"http://127.0.0.1:{self._srv.server_port}"
        self.chromium_args = ["--proxy-bypass-list=<-loopback>"]
        self._thread = threading.Thread(
            target=self._srv.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="DeepCloner-SsrfValidatingProxy",
            daemon=True,
        )
        self._thread.start()

    def close(self) -> None:
        self._stop_event.set()
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join(timeout=2.0)


def install_playwright_outbound_guard(context: Any, *, allow_loopback: bool = False) -> list[dict[str, str]]:
    """Attach pinned HTTP/redirect fulfill, serviceworker abort, and WebSocket SSRF guards onto a Playwright context."""
    blocked: list[dict[str, str]] = []

    def _check_route(route: Any) -> None:
        req = route.request
        r_url = req.url
        if req.resource_type == "serviceworker":
            blocked.append({"kind": "serviceworker", "url": r_url, "reason": "blocked_serviceworker"})
            route.abort("blockedbyclient")
            return
        if r_url.lower().startswith(("data:", "blob:")):
            route.continue_()
            return
        try:
            body_bytes = req.post_data_buffer if hasattr(req, "post_data_buffer") else None
            st, hdrs, raw = _pinned_http_bytes_fetch(
                r_url,
                allow_loopback=allow_loopback,
                method=req.method,
                headers=dict(req.headers),
                body_bytes=body_bytes,
            )
            route.fulfill(status=st, headers=hdrs, body=raw)
        except Exception as exc:
            blocked.append({"kind": "http_request_or_redirect", "url": r_url, "reason": str(exc)})
            try:
                route.abort("blockedbyclient")
            except Exception:
                pass

    context.route("**/*", _check_route)

    if hasattr(context, "route_web_socket"):
        import asyncio

        pending_ws_close_tasks: set[Any] = set()

        async def _close_blocked_ws_nonblocking(ws_route: Any, entry: dict[str, str]) -> None:
            impl = getattr(ws_route, "_impl_obj", None)
            channel = getattr(impl, "_channel", None)
            if channel is None:
                return
            try:
                await asyncio.wait_for(
                    channel.closePage(code=1008, reason="ssrf_blocked", wasClean=True, timeout=400),
                    timeout=0.4,
                )
                entry["closeStatus"] = "channel_closed"
            except Exception as exc:
                entry["closeStatus"] = f"channel_timeout_or_err:{type(exc).__name__}"

        def _check_ws(ws: Any) -> Any:
            ws_url = ws.url
            ok, reason, _ = resolve_and_pin_url(ws_url, allow_loopback=allow_loopback, resolve_dns=True, allow_ws=True)
            if not ok:
                entry = {"kind": "websocket", "url": ws_url, "reason": reason}
                blocked.append(entry)
                try:
                    if hasattr(ws, "on_message"):
                        ws.on_message(lambda _msg: None)
                    if hasattr(ws, "on_close"):
                        ws.on_close(lambda *_args: None)
                except Exception:
                    pass
                loop = getattr(ws, "_loop", None)
                impl = getattr(ws, "_impl_obj", None)
                if loop is not None and not loop.is_closed() and getattr(impl, "_channel", None) is not None:
                    task = loop.create_task(_close_blocked_ws_nonblocking(ws, entry))
                    pending_ws_close_tasks.add(task)
                    task.add_done_callback(pending_ws_close_tasks.discard)
                    return task
                if impl is None and hasattr(ws, "close"):
                    try:
                        ws.close(code=1008, reason="ssrf_blocked")
                    except Exception:
                        pass
                return None
            ws.connect_to_server()
            return None

        context.route_web_socket("**/*", _check_ws)

        if hasattr(context, "expose_binding") and hasattr(context, "add_init_script") and not getattr(context, "_dc_ws_guard_installed", False):
            def _dc_ws_check(_source: Any, raw_ws_url: str) -> dict[str, Any]:
                ok, reason, _ = resolve_and_pin_url(
                    str(raw_ws_url or ""),
                    allow_loopback=allow_loopback,
                    resolve_dns=True,
                    allow_ws=True,
                )
                return {"blocked": (not ok), "reason": reason}

            try:
                context.expose_binding("__dc_ws_check", _dc_ws_check)
                context.add_init_script(
                    """(() => {
  if (globalThis.__dcWsWrapped) return;
  globalThis.__dcWsWrapped = true;
  const BaseWS = globalThis.WebSocket;
  const checkFn = globalThis.__dc_ws_check;
  if (typeof BaseWS !== 'function' || typeof checkFn !== 'function') return;
  class DeepClonerGuardedWebSocket extends BaseWS {
    constructor(url, protocols) {
      super(url, protocols);
      this.__dcBlocked = false;
      Promise.resolve(checkFn(this.url)).then((res) => {
        if (res && res.blocked) {
          this.__dcBlocked = true;
          try {
            if (this.readyState !== 3) {
              Object.defineProperty(this, 'readyState', { value: 3, writable: true, configurable: true });
              this.dispatchEvent(new CloseEvent('close', { code: 1008, reason: 'ssrf_blocked', wasClean: true }));
            }
          } catch (_) {}
        }
      }).catch(() => {});
    }
    send(data) {
      if (this.__dcBlocked || this.readyState === 3) {
        throw new DOMException('WebSocket is already in CLOSING or CLOSED state.');
      }
      return super.send(data);
    }
  }
  globalThis.WebSocket = DeepClonerGuardedWebSocket;
})();"""
                )
                setattr(context, "_dc_ws_guard_installed", True)
            except Exception:
                pass

    return blocked


def _make_pinned_conn_classes(pinned_ip: str, orig_host: str) -> tuple[type[Any], type[Any]]:
    """Create HTTPConnection/HTTPSConnection subclasses pinned strictly to `pinned_ip` with SNI `orig_host`."""
    import http.client
    import socket

    class _PinnedHTTPConn(http.client.HTTPConnection):
        def connect(self) -> None:
            self.sock = socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)

    class _PinnedHTTPSConn(http.client.HTTPSConnection):
        def connect(self) -> None:
            raw_sock = socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)
            self.sock = self._context.wrap_socket(raw_sock, server_hostname=orig_host)

    return _PinnedHTTPConn, _PinnedHTTPSConn


def _build_pinned_opener(pinned_ip: str, orig_host: str, orig_netloc: str) -> Any:
    """Build a non-redirecting urllib opener that connects strictly to `pinned_ip` without re-resolving DNS."""
    from urllib.request import HTTPRedirectHandler, HTTPHandler, HTTPSHandler, build_opener

    class _NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
            return None

    _PinnedHTTPConn, _PinnedHTTPSConn = _make_pinned_conn_classes(pinned_ip, orig_host)

    class _PinnedHTTPHandler(HTTPHandler):
        def http_open(self, req: Any) -> Any:
            return self.do_open(lambda h, **kw: _PinnedHTTPConn(orig_netloc, **kw), req)

    class _PinnedHTTPSHandler(HTTPSHandler):
        def https_open(self, req: Any) -> Any:
            return self.do_open(lambda h, **kw: _PinnedHTTPSConn(orig_netloc, context=self._context, **kw), req)

    return build_opener(_PinnedHTTPHandler, _PinnedHTTPSHandler, _NoRedirect)


def _default_http_fetcher(url: str, timeout: float = 8.0, allowed_origins: set[str] | None = None, *, _opener_factory: Any = None) -> dict[str, Any]:
    from urllib.error import HTTPError

    origins = allowed_origins or {_origin_of(url)}
    allow_loop = bool(
        allowed_origins
        and any((urlsplit(o).hostname or "").lower() in {"127.0.0.1", "localhost", "::1"} for o in allowed_origins)
    )
    current_url = url
    for _hop in range(6):
        ok_hop, reason_hop, pinned_ip = resolve_and_pin_url(current_url, allow_loopback=allow_loop, resolve_dns=True)
        if not ok_hop or not pinned_ip:
            return {"status": 403, "finalUrl": current_url, "contentType": "", "body": "", "blockedReason": f"ssrf_blocked:{reason_hop}"}

        u = urlsplit(current_url)
        opener = (_opener_factory or _build_pinned_opener)(pinned_ip, u.hostname or "", u.netloc)
        safe_req_url = _build_pinned_request_url(current_url, pinned_ip, allow_loopback=allow_loop)
        req = Request(safe_req_url, headers={"User-Agent": "DeepCloner-Discovery/1.0", "Host": u.netloc})
        try:
            with opener.open(req, timeout=timeout) as resp:
                ctype = resp.headers.get("Content-Type", "")
                raw = resp.read(512 * 1024)
                body = raw.decode("utf-8", errors="replace") if ("html" in ctype or "xml" in ctype or "text" in ctype or not ctype) else ""
                return {"status": resp.status, "finalUrl": current_url, "contentType": ctype, "body": body}
        except HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                loc = exc.headers.get("Location") if exc.headers else None
                if not loc:
                    return {"status": int(exc.code), "finalUrl": current_url, "contentType": "", "body": ""}
                next_url = urljoin(current_url, loc)
                if _origin_of(next_url) not in origins:
                    return {"status": 302, "finalUrl": current_url, "contentType": "", "body": "", "blockedReason": f"blocked_cross_origin_redirect:{_origin_of(next_url)}"}
                ok_next, reason_next, _ = resolve_and_pin_url(next_url, allow_loopback=allow_loop, resolve_dns=True)
                if not ok_next:
                    return {"status": 403, "finalUrl": next_url, "contentType": "", "body": "", "blockedReason": f"ssrf_blocked_redirect:{reason_next}"}
                current_url = next_url
                continue
            return {"status": int(exc.code), "finalUrl": current_url, "contentType": "", "body": "", "error": str(exc)}
        except URLError as exc:
            code = getattr(exc, "code", None)
            return {"status": int(code) if isinstance(code, int) else None, "finalUrl": current_url, "contentType": "", "body": "", "error": str(exc)}

    return {"status": 310, "finalUrl": current_url, "contentType": "", "body": "", "blockedReason": "too_many_redirects"}


def discover_website(
    start_url: str,
    *,
    budget: CrawlBudget | None = None,
    allowed_origins: set[str] | None = None,
    fetcher: Any | None = None,
    sitemap_urls: list[str] | None = None,
) -> dict[str, Any]:
    """Run bounded breadth-first discovery from start_url (+ sitemap) producing route graph & coverage."""
    cfg = budget or CrawlBudget()
    start_parts = urlsplit(start_url)
    if start_parts.scheme.lower() not in ("http", "https") or not start_parts.hostname:
        raise ValueError(f"Invalid start_url: {start_url!r}")
    port_part = f":{start_parts.port}" if start_parts.port else ""
    default_origin = f"{start_parts.scheme.lower()}://{start_parts.hostname.lower()}{port_part}"
    origins = set(allowed_origins or {default_origin})
    fetch = fetcher or (lambda u: _default_http_fetcher(u, allowed_origins=origins))

    norm_start = normalize_in_scope_url(start_url, start_url, origins)
    assert norm_start is not None
    queue: deque[tuple[str, int, str | None]] = deque([(norm_start, 0, None)])
    discovered_order: list[str] = [norm_start]
    discovered_set: set[str] = {norm_start}
    edges: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    evidence_records: list[dict[str, Any]] = []
    blocked_or_skipped: list[dict[str, Any]] = []
    query_counts_by_path: dict[str, int] = {}
    body_hashes: dict[str, str] = {}
    duplicates: list[dict[str, Any]] = []

    # Probe sitemap.xml cleanly (blocking cross-origin finalUrl even from custom fetchers)
    if sitemap_urls is None:
        sm_url_req = f"{default_origin}/sitemap.xml"
        sm_resp = fetch(sm_url_req)
        sm_final = normalize_in_scope_url(sm_resp.get("finalUrl") or sm_url_req, default_origin, origins)
        if not sm_resp.get("blockedReason") and sm_final is not None and sm_resp.get("status") == 200 and sm_resp.get("body"):
            sitemap_urls = parse_sitemap_xml(sm_resp["body"], origins, default_origin)
        else:
            sitemap_urls = []
            if sm_resp.get("blockedReason") or (sm_resp.get("finalUrl") and sm_final is None):
                blocked_or_skipped.append({"url": sm_url_req, "reason": sm_resp.get("blockedReason") or "sitemap_cross_origin_redirect"})
    for sm_url in sitemap_urls:
        norm = normalize_in_scope_url(sm_url, default_origin, origins)
        if norm and norm not in discovered_set:
            discovered_set.add(norm)
            discovered_order.append(norm)
            queue.append((norm, 1, "sitemap.xml"))

    started = time.monotonic()
    stop_reason = "completed"
    visited: set[str] = set()

    while queue:
        if len(pages) >= cfg.max_pages:
            stop_reason = "max_pages_budget"
            break
        if (time.monotonic() - started) >= cfg.max_time_sec:
            stop_reason = "max_time_budget"
            break

        cur_url, depth, parent_url = queue.popleft()
        if cur_url in visited:
            continue
        if depth > cfg.max_depth:
            blocked_or_skipped.append({"url": evidence_engine.redact_url(cur_url), "reason": "max_depth_exceeded", "depth": depth})
            continue

        cur_parts = urlsplit(cur_url)
        if cur_parts.query:
            cnt = query_counts_by_path.get(cur_parts.path, 0)
            if cnt >= cfg.max_query_variants_per_path:
                blocked_or_skipped.append({"url": evidence_engine.redact_url(cur_url), "reason": "query_variant_cap"})
                continue
            query_counts_by_path[cur_parts.path] = cnt + 1

        visited.add(cur_url)
        resp = fetch(cur_url)
        status = resp.get("status")
        raw_final = resp.get("finalUrl") or cur_url
        norm_final = normalize_in_scope_url(raw_final, cur_url, origins)
        if resp.get("blockedReason") or norm_final is None:
            blocked_or_skipped.append({
                "url": evidence_engine.redact_url(cur_url),
                "reason": resp.get("blockedReason") or "cross_origin_redirect",
            })
            continue
        body = resp.get("body") or ""
        final_url = norm_final
        final_path = urlsplit(final_url).path or "/"

        parser = _HtmlLinkStructureParser()
        is_http_ok = isinstance(status, int) and 200 <= status < 300
        if body and is_http_ok:
            parser.feed(body)

        is_blocked = (not is_http_ok) or (parser.auth_form_detected and "/login" in final_path.lower())
        body_sig = hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:12] if body.strip() else ""
        duplicate_of = None
        if body_sig and body_sig in body_hashes and body_hashes[body_sig] != final_url:
            duplicate_of = body_hashes[body_sig]
            duplicates.append({"url": evidence_engine.redact_url(final_url), "duplicateOf": evidence_engine.redact_url(duplicate_of), "hash": body_sig})
        elif body_sig:
            body_hashes[body_sig] = final_url

        template = classify_template(parser, final_path, status) if is_http_ok else ("auth_gate" if status in (401, 403) else "unknown")
        child_urls: list[str] = []
        for raw_href in parser.links:
            nxt = normalize_in_scope_url(raw_href, final_url, origins)
            if not nxt:
                continue
            child_urls.append(nxt)
            edges.append({
                "from": evidence_engine.redact_url(final_url),
                "to": evidence_engine.redact_url(nxt),
                "source": "nav" if raw_href in parser.nav_links else "link",
            })
            if nxt not in discovered_set:
                discovered_set.add(nxt)
                discovered_order.append(nxt)
                if depth + 1 <= cfg.max_depth:
                    queue.append((nxt, depth + 1, final_url))
                else:
                    blocked_or_skipped.append({"url": evidence_engine.redact_url(nxt), "reason": "max_depth_exceeded", "depth": depth + 1})

        ev = evidence_engine.create_evidence_record(
            url=final_url,
            route=final_path,
            viewport={"width": 1440, "height": 900},
            device_profile="discovery-crawler",
            selector="document",
            component_ref=f"template:{template}",
            observed_data=(
                {
                    "httpStatus": status,
                    "title": parser.title,
                    "template": template,
                    "skeletonHash": parser.skeleton_hash,
                    "linksFound": len(child_urls),
                    "paginationDetected": parser.pagination_detected,
                    "tabsDetected": parser.tabs_detected,
                    "nestedNavDetected": parser.nested_nav,
                    "formsCount": parser.forms_count,
                    "searchDetected": parser.search_detected,
                }
                if is_http_ok
                else {}
            ),
            css_properties={},
            interaction_state="default",
            source="dom_inspector",
            verification_status="VERIFIED" if is_http_ok else "UNKNOWN",
        )
        evidence_records.append(ev)

        pages.append({
            "evidenceId": ev["evidenceId"],
            "url": evidence_engine.redact_url(final_url),
            "path": final_path,
            "query": evidence_engine.redact_url(final_url).split("?", 1)[1] if "?" in evidence_engine.redact_url(final_url) else "",
            "depth": depth,
            "discoveredFrom": evidence_engine.redact_url(parent_url) if parent_url else "seed",
            "httpStatus": status,
            "title": parser.title,
            "template": template,
            "skeletonHash": parser.skeleton_hash,
            "duplicateOf": evidence_engine.redact_url(duplicate_of) if duplicate_of else None,
            "paginationDetected": parser.pagination_detected,
            "tabsDetected": parser.tabs_detected,
            "nestedNavDetected": parser.nested_nav,
            "searchDetected": parser.search_detected,
            "formsCount": parser.forms_count,
            "restrictedAccess": bool(is_blocked),
        })

    # Post-pass: infer dynamic route patterns using all discovered paths
    all_paths = [urlsplit(u).path or "/" for u in discovered_order]
    route_patterns: dict[str, dict[str, Any]] = {}
    for p in pages:
        pat, is_dyn = generalize_route_pattern(p["path"], all_paths)
        p["routePattern"] = pat
        p["isDynamicRoute"] = is_dyn
        entry = route_patterns.setdefault(pat, {
            "pattern": pat,
            "isDynamic": is_dyn,
            "templates": set(),
            "visitedUrls": [],
            "evidenceIds": [],
        })
        entry["templates"].add(p["template"])
        entry["visitedUrls"].append(p["url"])
        entry["evidenceIds"].append(p["evidenceId"])

    unvisited = [
        {"url": evidence_engine.redact_url(u), "path": urlsplit(u).path or "/"}
        for u in discovered_order
        if u not in visited
    ]
    total_discovered = len(discovered_set)
    coverage_ratio = round(len(visited) / total_discovered, 4) if total_discovered else 0.0

    formatted_patterns = [
        {
            "pattern": v["pattern"],
            "isDynamic": v["isDynamic"],
            "templates": sorted(v["templates"]),
            "sampleCount": len(v["visitedUrls"]),
            "visitedUrls": v["visitedUrls"],
            "evidenceIds": v["evidenceIds"],
        }
        for v in route_patterns.values()
    ]

    route_graph = {
        "schema": SCHEMA_ROUTE_GRAPH,
        "startUrl": evidence_engine.redact_url(norm_start),
        "allowedOrigins": sorted(origins),
        "stopReason": stop_reason,
        "exhausted": len(unvisited) == 0 and stop_reason == "completed",
        "budget": {
            "maxPages": cfg.max_pages,
            "maxDepth": cfg.max_depth,
            "maxTimeSec": cfg.max_time_sec,
            "maxQueryVariantsPerPath": cfg.max_query_variants_per_path,
        },
        "metrics": {
            "discoveredRoutes": total_discovered,
            "visitedRoutes": len(visited),
            "unvisitedRoutes": len(unvisited),
            "routeCoverage": coverage_ratio,
            "distinctTemplates": len({p["template"] for p in pages}),
            "distinctRoutePatterns": len(formatted_patterns),
            "duplicateCount": len(duplicates),
        },
        "routePatterns": formatted_patterns,
        "edges": edges,
        "unvisitedRoutes": unvisited,
        "blockedOrSkipped": blocked_or_skipped,
        "duplicates": duplicates,
    }

    page_inventory = {
        "schema": SCHEMA_PAGE_INVENTORY,
        "startUrl": evidence_engine.redact_url(norm_start),
        "pages": pages,
    }

    return {
        "routeGraph": route_graph,
        "pageInventory": page_inventory,
        "evidenceRecords": evidence_records,
    }


def write_discovery_artifacts(discovery: dict[str, Any], out_dir: Path) -> None:
    """Write routes-map.md, route-graph.json, page-inventory.json, and discovery-report.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rg = discovery["routeGraph"]
    pi = discovery["pageInventory"]
    (out_dir / "route-graph.json").write_text(json.dumps(rg, indent=2) + "\n", encoding="utf-8")
    (out_dir / "page-inventory.json").write_text(json.dumps(pi, indent=2) + "\n", encoding="utf-8")

    rm_lines = [
        "# Discovered Routes Map",
        "",
        f"- **Start URL**: `{rg['startUrl']}`",
        f"- **Route Coverage**: `{rg['metrics']['visitedRoutes']} / {rg['metrics']['discoveredRoutes']}` (`{rg['metrics']['routeCoverage']:.1%}`)",
        f"- **Stop Reason**: `{rg['stopReason']}` (exhausted: `{rg['exhausted']}`)",
        "",
        "| Route Pattern | Dynamic | Templates | Samples | Evidence IDs |",
        "|---|---|---|---:|---|",
    ]
    for pat in rg["routePatterns"]:
        rm_lines.append(
            f"| `{pat['pattern']}` | `{pat['isDynamic']}` | `{', '.join(pat['templates'])}` | {pat['sampleCount']} | `{', '.join(pat['evidenceIds'])}` |"
        )
    if rg["unvisitedRoutes"]:
        rm_lines.extend(["", "## Unvisited / Out-of-Budget Routes", ""])
        for u in rg["unvisitedRoutes"]:
            rm_lines.append(f"- `{u['path']}` ({u['url']})")
    (out_dir / "routes-map.md").write_text("\n".join(rm_lines) + "\n", encoding="utf-8")

    dr_lines = [
        "# Discovery Intelligence Report",
        "",
        f"- **Visited Pages**: {rg['metrics']['visitedRoutes']}",
        f"- **Discovered URLs**: {rg['metrics']['discoveredRoutes']}",
        f"- **Distinct Templates**: {rg['metrics']['distinctTemplates']}",
        f"- **Duplicate Pages Detected**: {rg['metrics']['duplicateCount']}",
        f"- **Coverage**: `{rg['metrics']['routeCoverage']:.1%}`",
        "",
        "## Page Inventory",
        "",
        "| Path | Template | HTTP | Pagination | Tabs | Nested Nav | Search | Restricted | Evidence ID |",
        "|---|---|---:|---|---|---|---|---|---|",
    ]
    for p in pi["pages"]:
        dr_lines.append(
            f"| `{p['path']}` | `{p['template']}` | {p['httpStatus']} | `{p['paginationDetected']}` | `{p['tabsDetected']}` | `{p['nestedNavDetected']}` | `{p['searchDetected']}` | `{p['restrictedAccess']}` | `{p['evidenceId']}` |"
        )
    (out_dir / "discovery-report.md").write_text("\n".join(dr_lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("url", help="Authorized start URL")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--max-pages", type=int, default=25)
    ap.add_argument("--max-depth", type=int, default=3)
    ap.add_argument("--max-time", type=float, default=30.0)
    args = ap.parse_args(argv)

    res = discover_website(
        args.url,
        budget=CrawlBudget(max_pages=args.max_pages, max_depth=args.max_depth, max_time_sec=args.max_time),
    )
    write_discovery_artifacts(res, args.out_dir)
    print(json.dumps(res["routeGraph"]["metrics"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
