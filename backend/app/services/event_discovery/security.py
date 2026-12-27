"""Security helpers for safe, allowed-domain public event collection.

Blocks SSRF targets (localhost, loopback, private, link-local, multicast,
reserved IPs, and non-HTTP/HTTPS schemes), validates allowed domains including
across redirects, sanitizes HTML fragments, and validates external links.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

COLLECTOR_USER_AGENT = (
    "MediCueAI-EventDiscovery/1.0 (+https://github.com/medicue-ai; public-health-events)"
)

_ALLOWED_SCHEMES = {"http", "https"}
_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
}
_LOCAL_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


class UnsafeUrlError(ValueError):
    """Raised when a URL fails SSRF, scheme, or allowed-domain validation."""


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _domain_matches(hostname: str, allowed_domains: list[str]) -> bool:
    host = hostname.lower().rstrip(".")
    for domain in allowed_domains:
        d = domain.lower().strip().lstrip(".").rstrip(".")
        if not d:
            continue
        if host == d or host.endswith(f".{d}"):
            return True
    return False


def validate_safe_url(
    url: str,
    *,
    allowed_domains: list[str] | None = None,
    resolve_dns: bool = False,
) -> str:
    """Validate that a URL is HTTP(S), not pointing at a private/local host, and allowed."""
    if not url or not isinstance(url, str):
        raise UnsafeUrlError("URL is empty or invalid.")

    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"Unsupported URL scheme: {parsed.scheme or 'none'}.")
    if not parsed.hostname:
        raise UnsafeUrlError("URL is missing a hostname.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing credentials are not permitted.")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in _LOCAL_HOSTNAMES or hostname.endswith(".local"):
        raise UnsafeUrlError("Localhost and local network hosts are blocked.")

    # Direct IP literal check
    ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None
    if ip_literal is not None and _is_forbidden_ip(ip_literal):
        raise UnsafeUrlError("Private or loopback IP addresses are blocked.")

    if allowed_domains is not None and not _domain_matches(hostname, allowed_domains):
        raise UnsafeUrlError(f"Domain '{hostname}' is not in the source's allowed domains.")

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeUrlError(f"DNS resolution failed for '{hostname}'.") from exc
        for info in infos:
            addr = info[4][0]
            try:
                ip_obj = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if _is_forbidden_ip(ip_obj):
                raise UnsafeUrlError(
                    f"Hostname '{hostname}' resolves to a forbidden IP address."
                )

    return cleaned


def validate_redirect_url(
    current_url: str,
    location: str,
    *,
    allowed_domains: list[str],
    resolve_dns: bool = False,
) -> str:
    """Resolve and validate an HTTP redirect target against SSRF and allowed domains."""
    target = urljoin(current_url, location)
    return validate_safe_url(
        target,
        allowed_domains=allowed_domains,
        resolve_dns=resolve_dns,
    )


def safe_external_url(url: str | None) -> str | None:
    """Return a clean external HTTP(S) URL for display/links, or None if unsafe/invalid."""
    if not url or not isinstance(url, str):
        return None
    try:
        validated = validate_safe_url(url.strip(), allowed_domains=None, resolve_dns=False)
    except UnsafeUrlError:
        return None
    return validated[:500]


def canonicalize_url(url: str | None) -> str | None:
    """Normalize a URL for duplicate detection (lowercase host, strip fragment & tracking params)."""
    safe = safe_external_url(url)
    if not safe:
        return None
    parsed = urlparse(safe)
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    query_pairs.sort()
    path = parsed.path.rstrip("/") or "/"
    normalized = urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            "",
            urlencode(query_pairs),
            "",
        )
    )
    return normalized[:500]


def sanitize_html_text(raw_html: str | None, max_length: int = 2000) -> str:
    """Strip HTML tags/scripts/styles safely and normalize whitespace."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(str(raw_html), "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "object", "embed"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_length]
