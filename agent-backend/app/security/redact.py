"""Redact secret-shaped values before they are stored or shown."""

from __future__ import annotations

import json
import re
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(secret|password|passwd|token|api[_-]?key|authorization|credential|private[_-]?key)",
    re.IGNORECASE,
)
_SENSITIVE_VALUE = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|Bearer\s+\S+)"
)


def redact(value: Any) -> Any:
    """Return a copy with sensitive keys and token-shaped strings removed."""
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        for key, item in value.items():
            if _SENSITIVE_KEY.search(str(key)):
                cleaned[key] = "[REDACTED]"
            else:
                cleaned[key] = redact(item)
        return cleaned
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        parsed = _parse_json(value)
        if parsed is not None:
            return json.dumps(redact(parsed))
        return _SENSITIVE_VALUE.sub("[REDACTED]", value)
    return value


def _parse_json(value: str) -> Any | None:
    stripped = value.strip()
    if not stripped or stripped[0] not in "[{":
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None
