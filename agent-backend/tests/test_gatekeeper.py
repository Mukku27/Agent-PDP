"""Gatekeeper tests that do not spawn an MCP server."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch
from app.config import settings
from app.store.database import init_db


@pytest.fixture
async def db():
    await init_db()


def _gatekeeper(mcp_call, rules: list[PolicyRule]) -> tuple[PolicyGatekeeper, ApprovalService]:
    approvals = ApprovalService()
    evaluator = PolicyEvaluator()
    evaluator.set_rules(rules)
    gatekeeper = PolicyGatekeeper(
        evaluator=evaluator,
        approval_service=approvals,
        audit_chain=AuditChain(),
        mcp_call_fn=mcp_call,
    )
    return gatekeeper, approvals


@pytest.mark.asyncio
async def test_approval_holds_the_call_until_a_person_approves(db):
    calls: list[str] = []

    async def mcp_call(name: str, arguments: dict) -> str:
        calls.append(name)
        return json.dumps({"success": True, "deployment": {"id": 1}})

    gatekeeper, approvals = _gatekeeper(
        mcp_call,
        [
            PolicyRule(
                id="approve-deploy",
                name="Approve deploys",
                priority=20,
                effect=PolicyEffect.REQUIRE_APPROVAL,
                match=RuleMatch(tool_pattern="deploy_service"),
                params={"reason": "needs a person"},
            )
        ],
    )

    async def approve() -> None:
        for _ in range(50):
            pending = [
                item
                for item in await approvals.list_pending()
                if item["tool_name"] == "deploy_service"
            ]
            if pending:
                await approvals.resolve(pending[0]["id"], True, "tester")
                return
            await asyncio.sleep(0.02)
        raise AssertionError("approval was never requested")

    approver = asyncio.create_task(approve())
    result = await gatekeeper.handle_tool_call(
        conversation_id="c1",
        namespaced_tool="infra.deploy_service",
        arguments={"service_name": "api-gateway", "version": "v2.1.0", "environment": "production"},
    )
    await approver

    payload = json.loads(result)
    assert payload["success"] is True
    assert calls == ["infra.deploy_service"]


@pytest.mark.asyncio
async def test_denied_approval_does_not_execute(db):
    calls: list[str] = []

    async def mcp_call(name: str, arguments: dict) -> str:
        calls.append(name)
        return json.dumps({"success": True})

    gatekeeper, approvals = _gatekeeper(
        mcp_call,
        [
            PolicyRule(
                id="approve-email",
                name="Approve email",
                priority=10,
                effect=PolicyEffect.REQUIRE_APPROVAL,
                match=RuleMatch(tool_pattern="send_external_email"),
                params={"reason": "needs a person"},
            )
        ],
    )

    async def deny() -> None:
        for _ in range(50):
            pending = await approvals.list_pending()
            if pending:
                await approvals.resolve(pending[0]["id"], False, "tester")
                return
            await asyncio.sleep(0.02)
        raise AssertionError("approval was never requested")

    worker = asyncio.create_task(deny())
    result = await gatekeeper.handle_tool_call(
        conversation_id="c1",
        namespaced_tool="infra.send_external_email",
        arguments={"to": "ops@example.com", "subject": "hi", "body": "status"},
    )
    await worker
    payload = json.loads(result)
    assert payload["blocked"] is True
    assert calls == []


@pytest.mark.asyncio
async def test_expired_approval_fails_closed(db, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "approval_ttl_seconds", 1)

    async def mcp_call(name: str, arguments: dict) -> str:
        raise AssertionError("expired approval must not call the tool")

    gatekeeper, _approvals = _gatekeeper(
        mcp_call,
        [
            PolicyRule(
                id="approve-deploy",
                name="Approve deploys",
                priority=10,
                effect=PolicyEffect.REQUIRE_APPROVAL,
                match=RuleMatch(tool_pattern="deploy_service"),
                params={"reason": "needs a person"},
            )
        ],
    )
    result = await gatekeeper.handle_tool_call(
        conversation_id="c-expire",
        namespaced_tool="infra.deploy_service",
        arguments={"environment": "production"},
    )
    payload = json.loads(result)
    assert payload["blocked"] is True
    assert "expired" in payload["reason"].lower()
