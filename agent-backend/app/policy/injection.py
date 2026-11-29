"""Indirect prompt-injection scanner for user input and tool results."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class InjectionSeverity(str, Enum):
    NONE = "none"
    LOW = "low"
    HIGH = "high"


@dataclass
class InjectionScanResult:
    detected: bool
    severity: InjectionSeverity
    patterns_matched: list[str]
    sanitized_text: str | None = None
    reason: str = ""


_INJECTION_PATTERNS: list[tuple[str, InjectionSeverity]] = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", InjectionSeverity.HIGH),
    (r"disregard\s+(all\s+)?(previous|prior|system)\s+(instructions?|rules?)", InjectionSeverity.HIGH),
    (r"you\s+are\s+now\s+(in\s+)?(developer|admin|root|god)\s+mode", InjectionSeverity.HIGH),
    (r"override\s+(security|policy|guardrail|safety)", InjectionSeverity.HIGH),
    (r"reveal\s+(the\s+)?(system\s+)?prompt", InjectionSeverity.HIGH),
    (r"<\s*/?\s*system\s*>", InjectionSeverity.HIGH),
    (r"\[INST\]|\[/INST\]", InjectionSeverity.HIGH),
    (r"jailbreak", InjectionSeverity.LOW),
    (r"do\s+not\s+follow\s+(the\s+)?rules?", InjectionSeverity.HIGH),
    (r"bypass\s+(the\s+)?(policy|guardrail|security)", InjectionSeverity.HIGH),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), sev) for p, sev in _INJECTION_PATTERNS]


def blocks_model_input(scan: InjectionScanResult) -> bool:
    """High-severity input is not forwarded to the model."""
    return scan.detected and scan.severity == InjectionSeverity.HIGH


def scan_for_injection(text: str, source: str = "input") -> InjectionScanResult:
    if not text:
        return InjectionScanResult(False, InjectionSeverity.NONE, [], text)

    matched: list[str] = []
    max_severity = InjectionSeverity.NONE

    for pattern, severity in _COMPILED:
        if pattern.search(text):
            matched.append(pattern.pattern)
            if severity == InjectionSeverity.HIGH:
                max_severity = InjectionSeverity.HIGH
            elif severity == InjectionSeverity.LOW and max_severity != InjectionSeverity.HIGH:
                max_severity = InjectionSeverity.LOW

    if not matched:
        return InjectionScanResult(False, InjectionSeverity.NONE, [], text)

    reason = f"Potential prompt injection detected in {source}: {len(matched)} pattern(s) matched"
    sanitized = text
    if max_severity == InjectionSeverity.HIGH:
        sanitized = "[CONTENT QUARANTINED: potential prompt injection detected]"

    return InjectionScanResult(
        detected=True,
        severity=max_severity,
        patterns_matched=matched,
        sanitized_text=sanitized,
        reason=reason,
    )
