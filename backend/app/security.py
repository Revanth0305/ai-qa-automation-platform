from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from .config import settings

INTERNAL_PREFIXES = ("/shopflow", "/api/health")
BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
    "0.0.0.0",
}


def is_internal_demo_url(url: str) -> bool:
    stripped = (url or "").strip()
    if stripped.startswith(INTERNAL_PREFIXES):
        return True
    parsed = urlparse(stripped)
    if parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost"):
        if parsed.port in (None, settings.port) and parsed.path.startswith(INTERNAL_PREFIXES):
            return True
    return False


def _is_ip_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_target_url(url: str, *, allow_internal_demo: bool = True) -> tuple[bool, str, str]:
    """Validate target URL against SSRF risks.

    Returns (is_safe, reason, normalized_url).
    """
    raw = (url or "").strip()
    if not raw:
        return False, "URL cannot be empty.", ""

    # Built-in ShopFlow demo routes are always allowed safely
    if allow_internal_demo and raw.startswith(INTERNAL_PREFIXES):
        return True, "internal_demo", raw

    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed.", ""

    if parsed.username or parsed.password:
        return False, "Embedded credentials in URLs are not permitted.", ""

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        return False, "URL must contain a valid hostname.", ""

    # Allow explicit internal demo loopback URL pointing only to /shopflow or /api/health
    if allow_internal_demo and is_internal_demo_url(raw):
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        return True, "internal_demo", path

    if not settings.allow_external_urls:
        return False, "External target URLs are disabled on this server.", ""

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        return False, f"Blocked host '{hostname}' (loopback/metadata/internal hosts are forbidden).", ""

    if parsed.port is not None and parsed.port not in (80, 443, 8080, 8443):
        return False, f"Port {parsed.port} is not allowed for external requests.", ""

    # Reject literal private/reserved IP addresses immediately
    try:
        ip = ipaddress.ip_address(hostname)
        if _is_ip_blocked(ip):
            return False, f"Blocked IP address '{ip}' (SSRF protection).", ""
        return True, "ok", raw
    except ValueError:
        pass

    # Resolve DNS and ensure every resolved address is public
    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        return False, f"Could not resolve hostname '{hostname}': {exc}", ""

    if not addr_info:
        return False, f"No DNS records found for '{hostname}'.", ""

    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _is_ip_blocked(resolved_ip):
            return False, f"Hostname '{hostname}' resolves to blocked IP '{resolved_ip}' (SSRF protection).", ""

    return True, "ok", raw
