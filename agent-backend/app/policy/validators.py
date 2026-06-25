"""Argument validators for policy VALIDATE rules."""

from __future__ import annotations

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


def validate_path_prefix(arguments: dict[str, Any], arg_path: str, prefix: str) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    if not str(value).startswith(prefix):
        return f"Path must start with '{prefix}', got '{value}'"
    return None


def validate_regex(arguments: dict[str, Any], arg_path: str, pattern: str) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    if not re.match(pattern, str(value)):
        return f"Value '{value}' does not match pattern '{pattern}'"
    return None


def validate_allowed_values(arguments: dict[str, Any], arg_path: str, allowed: list[str]) -> str | None:
    value = get_nested_value(arguments, arg_path) if "." in arg_path else arguments.get(arg_path)
    if value is None:
        return f"Argument '{arg_path}' is required"
    if str(value) not in allowed:
        return f"Value '{value}' not in allowed list: {allowed}"
    return None
