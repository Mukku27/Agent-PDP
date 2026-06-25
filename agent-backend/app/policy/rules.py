"""Policy rule models and types."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PolicyEffect(str, Enum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
    VALIDATE = "VALIDATE"
    BUDGET = "BUDGET"


class RuleMatch(BaseModel):
    tool_pattern: str | None = None
    server_pattern: str | None = None
    arg_path: str | None = None
    arg_pattern: str | None = None


class PolicyRule(BaseModel):
    id: str
    name: str
    description: str = ""
    priority: int = 100
    enabled: bool = True
    effect: PolicyEffect
    match: RuleMatch = Field(default_factory=RuleMatch)
    params: dict[str, Any] = Field(default_factory=dict)


class PolicyDecision(BaseModel):
    effect: PolicyEffect
    allowed: bool
    requires_approval: bool = False
    reason: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)


class ToolCallIntent(BaseModel):
    conversation_id: str
    tool_name: str
    server_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    tokens_used: int = 0
