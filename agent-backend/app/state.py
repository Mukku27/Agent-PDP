"""Application state singleton."""

from __future__ import annotations

from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain, AuditEntry
from app.config import settings
from app.mcp.manager import MCPConnectionManager
from app.orchestrator import AgentOrchestrator
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect
from app.realtime.bus import EventBus
from app.realtime.ws import ConnectionManager
from app.store.database import (
    ApprovalStore,
    AuditStore,
    ConversationStore,
    MCPServerStore,
    PolicyStore,
)
from app.store.models import AuditLogRecord


class AppState:
    def __init__(self) -> None:
        self.event_bus = EventBus()
        self.ws_manager = ConnectionManager()
        self.mcp_manager = MCPConnectionManager()
        self.policy_store = PolicyStore()
        self.approval_store = ApprovalStore()
        self.audit_store = AuditStore()
        self.mcp_server_store = MCPServerStore()
        self.conversation_store = ConversationStore()
        self.audit_chain = AuditChain()
        self.evaluator = PolicyEvaluator(default_effect=_default_effect())
        self.approval_service = ApprovalService()
        self.gatekeeper: PolicyGatekeeper | None = None
        self.orchestrator: AgentOrchestrator | None = None

    async def broadcast(self, event_type: str, data: dict) -> None:
        await self.ws_manager.broadcast(event_type, data)
        await self.event_bus.publish(event_type, data)

    def init_gatekeeper(self) -> None:
        self.gatekeeper = PolicyGatekeeper(
            evaluator=self.evaluator,
            approval_service=self.approval_service,
            audit_chain=self.audit_chain,
            mcp_call_fn=self.mcp_manager.call_tool,
            broadcast=self.broadcast,
            persist_audit=self.persist_audit,
        )
        self.orchestrator = AgentOrchestrator(self.mcp_manager, self.gatekeeper)

    async def reload_policies(self) -> None:
        rules = await self.policy_store.load_policy_rules()
        self.evaluator.set_rules(rules)
        if self.gatekeeper:
            await self.gatekeeper.reload_rules(rules)
        await self.broadcast("policies_reloaded", {"rule_count": len(rules)})

    async def persist_audit(self, entry: AuditEntry) -> None:
        await self.audit_store.persist_entry(
            {
                "id": entry.id,
                "seq": entry.seq,
                "timestamp": entry.timestamp,
                "event_type": entry.event_type,
                "conversation_id": entry.conversation_id,
                "payload": entry.payload,
                "prev_hash": entry.prev_hash,
                "entry_hash": entry.entry_hash,
            }
        )

    async def restore_audit_chain(self) -> tuple[bool, str]:
        records = await self.audit_store.list_chain()
        self.audit_chain.load([_entry_from_record(record) for record in records])
        return self.audit_chain.verify_integrity()


def _entry_from_record(record: AuditLogRecord) -> AuditEntry:
    return AuditEntry(
        id=record.id,
        seq=record.seq,
        timestamp=str(record.timestamp),
        event_type=record.event_type,
        conversation_id=record.conversation_id,
        payload=record.payload or {},
        prev_hash=record.prev_hash,
        entry_hash=record.entry_hash,
    )


def _default_effect() -> PolicyEffect:
    if settings.policy_default_effect.strip().lower() == "allow":
        return PolicyEffect.ALLOW
    return PolicyEffect.BLOCK


app_state = AppState()
