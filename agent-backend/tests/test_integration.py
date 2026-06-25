"""Integration test for gatekeeper + MCP."""

import json
import pytest

from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain
from app.mcp.manager import MCPConnectionManager
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch


@pytest.mark.asyncio
async def test_gatekeeper_blocks_delete():
    mcp = MCPConnectionManager()
    import sys
    import os
    server_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "custom-mcp-server", "server.py")
    )
    await mcp.connect_stdio("infra", sys.executable, [server_path])

    evaluator = PolicyEvaluator()
    evaluator.set_rules([
        PolicyRule(
            id="block-delete",
            name="Block deletes",
            priority=10,
            effect=PolicyEffect.BLOCK,
            match=RuleMatch(tool_pattern="delete_records"),
            params={"reason": "blocked"},
        ),
    ])

    approvals = ApprovalService()
    gatekeeper = PolicyGatekeeper(
        evaluator=evaluator,
        approval_service=approvals,
        audit_chain=AuditChain(),
        mcp_call_fn=mcp.call_tool,
    )

    result = await gatekeeper.handle_tool_call(
        conversation_id="test",
        namespaced_tool="infra.delete_records",
        arguments={"table": "users", "record_ids": [1]},
    )
    data = json.loads(result)
    assert data.get("blocked") is True

    await mcp.disconnect_all()
