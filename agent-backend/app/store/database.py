"""Database session and repository layer."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch
from app.store.models import (
    ApprovalRecord,
    ApprovalStatus,
    AuditLogRecord,
    ConversationRecord,
    MCPServerRecord,
    PolicyRuleRecord,
)


def _async_db_url(url: str) -> str:
    if url.startswith("sqlite:///"):
        path = url.replace("sqlite:///", "")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        return f"sqlite+aiosqlite:///{path}"
    return url


engine: AsyncEngine = create_async_engine(_async_db_url(settings.database_url), echo=False)


def _ensure_audit_seq(sync_conn) -> None:
    rows = sync_conn.exec_driver_sql("PRAGMA table_info(audit_logs)").fetchall()
    names = {row[1] for row in rows}
    if not names or "seq" in names:
        return
    sync_conn.exec_driver_sql("ALTER TABLE audit_logs ADD COLUMN seq INTEGER NOT NULL DEFAULT 0")
    sync_conn.exec_driver_sql("UPDATE audit_logs SET seq = rowid WHERE seq = 0")


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await conn.run_sync(_ensure_audit_seq)


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSession(engine) as session:
        yield session


def record_to_policy_rule(record: PolicyRuleRecord) -> PolicyRule:
    return PolicyRule(
        id=record.id,
        name=record.name,
        description=record.description,
        priority=record.priority,
        enabled=record.enabled,
        effect=PolicyEffect(record.effect),
        match=RuleMatch(**record.match) if record.match else RuleMatch(),
        params=record.params or {},
    )


class PolicyStore:
    async def list_rules(self) -> list[PolicyRuleRecord]:
        async with get_session() as session:
            result = await session.exec(select(PolicyRuleRecord).order_by(PolicyRuleRecord.priority))
            return list(result.all())

    async def get_rule(self, rule_id: str) -> PolicyRuleRecord | None:
        async with get_session() as session:
            return await session.get(PolicyRuleRecord, rule_id)

    async def create_rule(self, data: dict) -> PolicyRuleRecord:
        async with get_session() as session:
            record = PolicyRuleRecord(**data)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def update_rule(self, rule_id: str, data: dict) -> PolicyRuleRecord | None:
        async with get_session() as session:
            record = await session.get(PolicyRuleRecord, rule_id)
            if not record:
                return None
            for k, v in data.items():
                setattr(record, k, v)
            record.updated_at = datetime.now(timezone.utc)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def delete_rule(self, rule_id: str) -> bool:
        async with get_session() as session:
            record = await session.get(PolicyRuleRecord, rule_id)
            if not record:
                return False
            await session.delete(record)
            await session.commit()
            return True

    async def load_policy_rules(self) -> list[PolicyRule]:
        records = await self.list_rules()
        return [record_to_policy_rule(r) for r in records if r.enabled]


class ApprovalStore:
    async def create(self, data: dict, ttl_seconds: int) -> ApprovalRecord:
        async with get_session() as session:
            record = ApprovalRecord(
                **data,
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def get(self, approval_id: str) -> ApprovalRecord | None:
        async with get_session() as session:
            return await session.get(ApprovalRecord, approval_id)

    async def list_pending(self) -> list[ApprovalRecord]:
        async with get_session() as session:
            result = await session.exec(
                select(ApprovalRecord).where(ApprovalRecord.status == ApprovalStatus.PENDING.value)
            )
            return list(result.all())

    async def resolve(self, approval_id: str, status: ApprovalStatus, resolved_by: str = "admin") -> ApprovalRecord | None:
        async with get_session() as session:
            record = await session.get(ApprovalRecord, approval_id)
            if not record:
                return None
            record.status = status.value
            record.resolved_at = datetime.now(timezone.utc)
            record.resolved_by = resolved_by
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def expire_stale(self) -> list[ApprovalRecord]:
        async with get_session() as session:
            now = datetime.now(timezone.utc)
            result = await session.exec(
                select(ApprovalRecord).where(
                    ApprovalRecord.status == ApprovalStatus.PENDING.value,
                    ApprovalRecord.expires_at < now,
                )
            )
            expired = list(result.all())
            for record in expired:
                record.status = ApprovalStatus.EXPIRED.value
                record.resolved_at = now
                session.add(record)
            await session.commit()
            return expired


class AuditStore:
    async def persist_entry(self, entry: dict) -> AuditLogRecord:
        async with get_session() as session:
            record = AuditLogRecord(**entry)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def list_chain(self) -> list[AuditLogRecord]:
        async with get_session() as session:
            result = await session.exec(select(AuditLogRecord).order_by(AuditLogRecord.seq.asc()))
            return list(result.all())

    async def list_entries(self, conversation_id: str | None = None, limit: int = 100) -> list[AuditLogRecord]:
        async with get_session() as session:
            stmt = select(AuditLogRecord).order_by(AuditLogRecord.timestamp.desc()).limit(limit)
            if conversation_id:
                stmt = stmt.where(AuditLogRecord.conversation_id == conversation_id)
            result = await session.exec(stmt)
            return list(result.all())


class MCPServerStore:
    async def list_servers(self) -> list[MCPServerRecord]:
        async with get_session() as session:
            result = await session.exec(select(MCPServerRecord))
            return list(result.all())

    async def create(self, data: dict) -> MCPServerRecord:
        async with get_session() as session:
            record = MCPServerRecord(**data)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def delete(self, server_id: str) -> bool:
        async with get_session() as session:
            record = await session.get(MCPServerRecord, server_id)
            if not record:
                return False
            await session.delete(record)
            await session.commit()
            return True


class ConversationStore:
    async def create(self, title: str = "New conversation") -> ConversationRecord:
        async with get_session() as session:
            record = ConversationRecord(title=title)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def get(self, conversation_id: str) -> ConversationRecord | None:
        async with get_session() as session:
            return await session.get(ConversationRecord, conversation_id)

    async def append_message(self, conversation_id: str, message: dict) -> ConversationRecord | None:
        async with get_session() as session:
            record = await session.get(ConversationRecord, conversation_id)
            if not record:
                return None
            msgs = list(record.messages or [])
            msgs.append(message)
            record.messages = msgs
            record.updated_at = datetime.now(timezone.utc)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def add_tokens(self, conversation_id: str, tokens: int) -> None:
        async with get_session() as session:
            record = await session.get(ConversationRecord, conversation_id)
            if record:
                record.tokens_used += tokens
                session.add(record)
                await session.commit()
