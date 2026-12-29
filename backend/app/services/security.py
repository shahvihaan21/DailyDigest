import html
import ipaddress
import re
import socket
from urllib.parse import urlparse
from bs4 import BeautifulSoup


ALLOWED_SCHEMES = {"http", "https"}
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


class UnsafeURLError(Exception):
    """Raised when a URL violates outbound security or SSRF rules."""


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_outbound_url(url: str, resolve_dns: bool = True) -> str:
    """Validate that a URL is HTTP(S) and does not point to loopback or private networks."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise UnsafeURLError("URL must not be empty.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError(f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted.")

    if not parsed.netloc or not parsed.hostname:
        raise UnsafeURLError("URL must contain a valid hostname.")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise UnsafeURLError(f"Destination host '{hostname}' is not permitted.")

    # Check literal IP addresses directly
    try:
        ip_literal = ipaddress.ip_address(hostname)
        if _is_forbidden_ip(ip_literal):
            raise UnsafeURLError("Destination IP address is in a restricted or private range.")
        return cleaned
    except ValueError:
        pass

    if resolve_dns:
        try:
            port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
            addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
            for _, _, _, _, sockaddr in addr_info:
                ip_str = sockaddr[0]
                ip_obj = ipaddress.ip_address(ip_str)
                if _is_forbidden_ip(ip_obj):
                    raise UnsafeURLError(f"Destination '{hostname}' resolves to a restricted IP address.")
        except UnsafeURLError:
            raise
        except socket.gaierror as exc:
            raise UnsafeURLError(f"Could not resolve hostname '{hostname}': {exc}") from exc

    return cleaned


def sanitize_html_to_text(raw_html: str | None) -> str | None:
    """Strip all HTML/scripts/tags from untrusted feed content and normalize whitespace."""
    if not raw_html or not raw_html.strip():
        return None

    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "object", "embed"]):
        tag.decompose()

    text = soup.get_text(separator=" ", strip=True)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def make_word_excerpt(text: str | None, max_words: int = 15) -> str | None:
    """Return up to max_words words from sanitized feed description without inventing content."""
    if not text:
        return None
    words = text.split()
    if not words:
        return None
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:") + "..."
