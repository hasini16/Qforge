"""SSRF protection for outbound webhook target URLs."""

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeWebhookURLError(ValueError):
    """Raised when a webhook target URL violates SSRF security policy."""


BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


def _is_forbidden_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP belongs to loopback, private, link-local, or reserved space."""
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_webhook_url(url: str, *, allow_private: bool = False) -> str:
    """Validate scheme, hostname, and resolved IP addresses of a webhook target URL.

    Blocks non-HTTP(S) schemes always. When ``allow_private`` is False, also rejects
    loopback, RFC1918 private, link-local/cloud metadata (169.254.169.254), and
    reserved IP ranges.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeWebhookURLError("Webhook URL must use http or https scheme.")

    if not parsed.hostname:
        raise UnsafeWebhookURLError("Webhook URL must include a valid hostname.")

    if parsed.username or parsed.password:
        raise UnsafeWebhookURLError("Webhook URL must not embed credentials.")

    if allow_private:
        return url.strip()

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".internal"):
        raise UnsafeWebhookURLError(f"Webhook target hostname '{hostname}' is not allowed.")

    # Direct IP literal check
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_forbidden_ip(ip_obj):
            raise UnsafeWebhookURLError(f"Webhook target IP '{ip_obj}' is not allowed.")
        return url.strip()

    # Resolve DNS if available and verify all returned A/AAAA records are public.
    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        # Unresolvable hostnames cannot reach internal targets; let delivery fail naturally.
        return url.strip()

    for info in addr_infos:
        resolved_ip = info[4][0]
        try:
            ip_addr = ipaddress.ip_address(resolved_ip)
        except ValueError:
            continue
        if _is_forbidden_ip(ip_addr):
            raise UnsafeWebhookURLError(
                f"Webhook hostname '{hostname}' resolves to forbidden IP '{ip_addr}'."
            )

    return url.strip()


def extract_host(url: str) -> str:
    """Return lowercase host:port key for per-host circuit breaking."""
    parsed = urlparse(url)
    host = (parsed.hostname or "unknown").lower()
    if parsed.port:
        return f"{host}:{parsed.port}"
    return host
