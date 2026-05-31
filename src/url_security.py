"""Validation helpers for attacker-controlled network destinations."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    """Raised when a user-supplied URL targets an unsafe network location."""


_TRUE_VALUES = {"1", "true", "yes", "on"}
_LOCALHOST_NAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
}


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in _TRUE_VALUES


def private_integration_urls_allowed() -> bool:
    return env_flag("ODYSSEUS_ALLOW_PRIVATE_INTEGRATION_URLS", False)


def private_model_endpoints_allowed() -> bool:
    return env_flag("ODYSSEUS_ALLOW_PRIVATE_MODEL_ENDPOINTS", False)


def validate_http_url(
    url: str,
    *,
    allow_private: bool = False,
    allowed_schemes: tuple[str, ...] = ("http", "https"),
    max_len: int = 2048,
) -> str:
    """Return a stripped URL after blocking local/private SSRF targets.

    Hostnames are resolved and every returned address must be globally
    routable unless `allow_private=True` is explicitly set for trusted admin
    integrations.
    """
    candidate = (url or "").strip()
    if not candidate:
        raise UnsafeURL("URL is required")
    if len(candidate) > max_len:
        raise UnsafeURL("URL is too long")
    if any(ch in candidate for ch in "\r\n\t"):
        raise UnsafeURL("URL contains invalid whitespace")

    try:
        parsed = urlsplit(candidate)
    except Exception as exc:
        raise UnsafeURL("Invalid URL") from exc

    if parsed.scheme.lower() not in allowed_schemes:
        raise UnsafeURL("Only HTTP(S) URLs are allowed")
    if parsed.username or parsed.password:
        raise UnsafeURL("Credentials in URLs are not allowed")

    host = parsed.hostname
    if not host:
        raise UnsafeURL("URL must include a hostname")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise UnsafeURL("Invalid URL port") from exc

    if not allow_private:
        _reject_private_host(host)
    return candidate


def _reject_private_host(host: str) -> None:
    normalized = host.strip().strip("[]").rstrip(".").lower()
    if not normalized:
        raise UnsafeURL("URL must include a hostname")
    if normalized in _LOCALHOST_NAMES or normalized.endswith(".localhost"):
        raise UnsafeURL("Localhost URLs are not allowed")

    addresses = _resolve_addresses(normalized)
    if not addresses:
        raise UnsafeURL("URL hostname could not be resolved")
    for address in addresses:
        if not address.is_global:
            raise UnsafeURL("Private, loopback, link-local, or reserved URLs are not allowed")


def _resolve_addresses(host: str) -> list[ipaddress._BaseAddress]:
    try:
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass

    resolved: list[ipaddress._BaseAddress] = []
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURL("URL hostname could not be resolved") from exc
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except Exception:
            continue
        if ip not in resolved:
            resolved.append(ip)
    return resolved


def validate_tcp_port(value: str | int | None, *, default: str = "") -> str:
    if value in (None, ""):
        return default
    text = str(value).strip()
    if not re.fullmatch(r"\d{1,5}", text):
        raise ValueError("Invalid port")
    port = int(text)
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    return str(port)


def validate_ssh_destination(host: str | None) -> str:
    text = (host or "").strip()
    if not text:
        return ""
    if len(text) > 255 or text.startswith("-"):
        raise ValueError("Invalid SSH host")
    if any(ord(ch) < 32 or ch.isspace() for ch in text):
        raise ValueError("Invalid SSH host")
    if not re.fullmatch(r"[A-Za-z0-9_.@:%+\[\]-]+", text):
        raise ValueError("Invalid SSH host")
    return text
