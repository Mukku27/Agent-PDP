"""Argument validators for policy VALIDATE rules."""

from __future__ import annotations

import posixpath
import re
from typing import Any


def get_nested_value(data: dict[str, Any], path: str) -> Any:
    """Get value from nested dict using dot notation (e.g. 'file.path')."""
    current: Any = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _within_prefix(value: str, prefix: str) -> bool:
    """True when the normalized path is the prefix directory or a child of it.

    `posixpath.normpath` collapses `..`, so `/workspace/../etc/passwd` is not
    inside `/workspace`. A sibling such as `/workspace2` does not match either.
    """
    normalized = posixpath.normpath(value)
    prefix_norm = posixpath.normpath(prefix)
    if normalized == prefix_norm:
        return True
    if prefix_norm == "/":
        return normalized.startswith("/")
    boundary = prefix_norm.rstrip("/") + "/"
    return normalized.startswith(boundary)


def validate_path_prefix(arguments: dict[str, Any], arg_path: str, prefix: str) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    if not _within_prefix(str(value), prefix):
        return f"Path must start with '{prefix}', got '{value}'"
    return None


def validate_regex(arguments: dict[str, Any], arg_path: str, pattern: str) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    try:
        compiled = re.compile(pattern)
    except re.error:
        return f"Pattern '{pattern}' is not a valid regular expression"
    if not compiled.match(str(value)):
        return f"Value '{value}' does not match pattern '{pattern}'"
    return None


def validate_allowed_values(arguments: dict[str, Any], arg_path: str, allowed: list[str]) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    if str(value) not in allowed:
        return f"Value '{value}' not in allowed list: {allowed}"
    return None
