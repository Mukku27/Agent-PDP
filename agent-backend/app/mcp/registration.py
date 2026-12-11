"""Checks for MCP servers registered through the API."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from app.config import settings

_BLOCKED_HOSTS = frozenset({"169.254.169.254", "metadata.google.internal"})


class RegistrationError(ValueError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_sse_url(url: str) -> str:
    """Accept an http(s) URL that is safe to dial from the backend."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise RegistrationError("MCP server URL must use http or https")
    if parsed.username or parsed.password:
        raise RegistrationError("MCP server URL must not include credentials")
    host = parsed.hostname
    if not host:
        raise RegistrationError("MCP server URL must include a host")
    if host.lower() in _BLOCKED_HOSTS:
        raise RegistrationError("MCP server URL targets a blocked host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        mapped = getattr(address, "ipv4_mapped", None)
        if mapped is not None:
            address = mapped
        if str(address) in _BLOCKED_HOSTS or address.is_link_local or address.is_multicast or address.is_unspecified:
            raise RegistrationError("MCP server URL targets a blocked address")
    return url.strip()


def check_registration(transport: str, command: str | None, url: str | None) -> str | None:
    """Validate a registration request.

    Returns the normalized SSE URL, or None for an allowed stdio server.
    """
    if transport == "stdio":
        if not settings.allow_stdio_registration:
            raise RegistrationError(
                "Stdio MCP registration is disabled. "
                "Set ALLOW_STDIO_REGISTRATION=true on a trusted host to start local processes.",
                status_code=403,
            )
        if not command:
            raise RegistrationError("stdio transport requires a command")
        return None
    if transport == "sse":
        if not url:
            raise RegistrationError("sse transport requires a url")
        return validate_sse_url(url)
    raise RegistrationError("transport must be stdio or sse")
