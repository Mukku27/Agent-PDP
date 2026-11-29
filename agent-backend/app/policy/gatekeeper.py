"""Policy gatekeeper — intercepts every tool call through the PDP."""

from __future__ import annotations

import json
from typing import Any, Callable, Coroutine

from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain, AuditEntry
from app.policy.evaluator import PolicyEvaluator
from app.policy.injection import scan_for_injection
from app.policy.rules import PolicyDecision, PolicyEffect, ToolCallIntent
from app.security.redact import redact
from app.store.models import ApprovalStatus

BroadcastFn = Callable[[str, dict[str, Any]], Coroutine[Any, Any, None]]
PersistFn = Callable[[AuditEntry], Coroutine[Any, Any, None]]


class PolicyGatekeeper:
    """Single chokepoint between agent and MCP — fail-closed by default."""

    def __init__(
        self,
        evaluator: PolicyEvaluator,
        approval_service: ApprovalService,
        audit_chain: AuditChain,
        mcp_call_fn: Callable[[str, dict], Coroutine[Any, Any, str]],
        broadcast: BroadcastFn | None = None,
        persist_audit: PersistFn | None = None,
    ) -> None:
        self._evaluator = evaluator
        self._approvals = approval_service
        self._audit = audit_chain
        self._mcp_call = mcp_call_fn
        self._broadcast = broadcast
        self._persist_audit = persist_audit
        self._recent_intents: list[ToolCallIntent] = []

    @property
    def recent_intents(self) -> list[ToolCallIntent]:
        return list(self._recent_intents[-50:])

    async def reload_rules(self, rules: list) -> None:
        self._evaluator.set_rules(rules)

    async def handle_tool_call(
        self,
        conversation_id: str,
        namespaced_tool: str,
        arguments: dict[str, Any],
        tokens_used: int = 0,
    ) -> str:
        server_name, tool_name = namespaced_tool.split(".", 1) if "." in namespaced_tool else ("unknown", namespaced_tool)

        intent = ToolCallIntent(
            conversation_id=conversation_id,
            tool_name=tool_name,
            server_name=server_name,
            arguments=arguments,
            tokens_used=tokens_used,
        )
        self._recent_intents.append(intent)
        if len(self._recent_intents) > 100:
            self._recent_intents = self._recent_intents[-100:]

        decision = self._evaluator.evaluate(intent)
        await self._log_audit("policy_decision", conversation_id, {
            "tool": namespaced_tool,
            "arguments": arguments,
            "decision": decision.model_dump(),
        })

        if self._broadcast:
            await self._broadcast("policy_decision", {
                "conversation_id": conversation_id,
                "tool": namespaced_tool,
                "decision": decision.model_dump(),
            })

        # REQUIRE_APPROVAL is not executable yet, so `allowed` is false.
        # That is a hold, not a deny. Only a block, or a deny with no
        # approval hold, stops the call here.
        if decision.effect == PolicyEffect.BLOCK or (
            not decision.allowed and not decision.requires_approval
        ):
            return self._synthetic_deny(namespaced_tool, decision)

        if decision.requires_approval:
            status = await self._approvals.request_approval(
                conversation_id=conversation_id,
                tool_name=tool_name,
                server_name=server_name,
                arguments=redact(arguments),
                reason=decision.reason,
            )
            if status != ApprovalStatus.APPROVED:
                deny_decision = PolicyDecision(
                    effect=PolicyEffect.BLOCK,
                    allowed=False,
                    reason=f"Approval {status.value}: {decision.reason}",
                    matched_rules=decision.matched_rules,
                )
                await self._log_audit("approval_denied", conversation_id, {
                    "tool": namespaced_tool,
                    "status": status.value,
                })
                return self._synthetic_deny(namespaced_tool, deny_decision)

        try:
            result = await self._mcp_call(namespaced_tool, arguments)
        except Exception as e:
            await self._log_audit("tool_error", conversation_id, {
                "tool": namespaced_tool,
                "error": str(e),
            })
            return json.dumps({"success": False, "error": str(e), "code": "MCP_ERROR"})

        scan = scan_for_injection(result, source="tool_result")
        if scan.detected and scan.severity.value == "high":
            await self._log_audit("injection_detected", conversation_id, {
                "tool": namespaced_tool,
                "patterns": scan.patterns_matched,
                "reason": scan.reason,
            })
            if self._broadcast:
                await self._broadcast("injection_detected", {
                    "conversation_id": conversation_id,
                    "tool": namespaced_tool,
                    "reason": scan.reason,
                })
            return json.dumps({
                "success": False,
                "error": "Tool result quarantined: potential prompt injection detected",
                "quarantined_content": scan.sanitized_text,
            })

        self._evaluator.budget_tracker.record(conversation_id, tokens_used)
        await self._log_audit("tool_executed", conversation_id, {
            "tool": namespaced_tool,
            "result_preview": result[:500],
        })
        return result

    def dry_run_rule(self, intent: ToolCallIntent, candidate_rule) -> PolicyDecision:
        return self._evaluator.dry_run(intent, candidate_rule)

    def _synthetic_deny(self, tool: str, decision: PolicyDecision) -> str:
        return json.dumps({
            "success": False,
            "blocked": True,
            "tool": tool,
            "reason": decision.reason,
            "matched_rules": decision.matched_rules,
            "conflicts": decision.conflicts,
            "message": f"POLICY BLOCK: {decision.reason}. This action was not executed.",
        }, indent=2)

    async def _log_audit(self, event_type: str, conversation_id: str, payload: dict) -> None:
        payload = redact(payload)
        entry = self._audit.append(event_type, conversation_id, payload)
        if self._persist_audit is not None:
            await self._persist_audit(entry)
        if self._broadcast:
            await self._broadcast("audit_entry", {
                "entry": {
                    "id": entry.id,
                    "timestamp": entry.timestamp,
                    "event_type": event_type,
                    "conversation_id": conversation_id,
                    "payload": payload,
                    "prev_hash": entry.prev_hash,
                    "entry_hash": entry.entry_hash,
                }
            })
