"""SQLModel database models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

from sqlmodel import JSON, Column, Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


class PolicyRuleRecord(SQLModel, table=True):
    __tablename__ = "policy_rules"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    name: str
    description: str = ""
    priority: int = 100
    enabled: bool = True
    effect: str
    match: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    params: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class ApprovalRecord(SQLModel, table=True):
    __tablename__ = "approvals"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    conversation_id: str
    tool_name: str
    server_name: str
    arguments: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    reason: str = ""
    status: str = ApprovalStatus.PENDING.value
    created_at: datetime = Field(default_factory=_utcnow)
    expires_at: datetime
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None


class AuditLogRecord(SQLModel, table=True):
    __tablename__ = "audit_logs"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    seq: int = Field(default=0, index=True)
    # Stored as text so the hash input round-trips exactly.
    timestamp: str
    event_type: str
    conversation_id: str
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    prev_hash: str
    entry_hash: str


class MCPServerRecord(SQLModel, table=True):
    __tablename__ = "mcp_servers"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    name: str
    transport: str  # stdio | sse
    command: Optional[str] = None
    args: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    url: Optional[str] = None
    enabled: bool = True
    created_at: datetime = Field(default_factory=_utcnow)


class ConversationRecord(SQLModel, table=True):
    __tablename__ = "conversations"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    title: str = "New conversation"
    messages: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    tokens_used: int = 0
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
