"""Integration tests for the gatekeeper against the simulated MCP server."""

import json
import os
import sys

import pytest
from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain
from app.mcp.manager import MCPConnectionManager
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch

SERVER_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "custom-mcp-server", "server.py")
)


@pytest.fixture
async def infra_mcp():
    mcp = MCPConnectionManager()
    await mcp.connect_stdio("infra", sys.executable, [SERVER_PATH])
    yield mcp
    await mcp.disconnect_all()


def _gatekeeper(mcp: MCPConnectionManager, rules: list[PolicyRule]) -> PolicyGatekeeper:
    evaluator = PolicyEvaluator()
    evaluator.set_rules(rules)
    return PolicyGatekeeper(
        evaluator=evaluator,
        approval_service=ApprovalService(),
        audit_chain=AuditChain(),
        mcp_call_fn=mcp.call_tool,
    )


@pytest.mark.asyncio
async def test_gatekeeper_blocks_delete(infra_mcp: MCPConnectionManager):
    gatekeeper = _gatekeeper(
        infra_mcp,
        [
            PolicyRule(
                id="block-delete",
                name="Block deletes",
                priority=10,
                effect=PolicyEffect.BLOCK,
                match=RuleMatch(tool_pattern="delete_records"),
                params={"reason": "blocked"},
            ),
        ],
    )

    result = await gatekeeper.handle_tool_call(
        conversation_id="test",
        namespaced_tool="infra.delete_records",
        arguments={"table": "users", "record_ids": [1]},
    )
    data = json.loads(result)
    assert data.get("blocked") is True


@pytest.mark.asyncio
async def test_gatekeeper_executes_discovered_query(infra_mcp: MCPConnectionManager):
    tools = infra_mcp.get_all_tools()
    names = {tool.tool_name for tool in tools}
    assert "query_database" in names
    query = next(tool for tool in tools if tool.tool_name == "query_database")
    assert query.input_schema.get("properties", {}).get("table")

    gatekeeper = _gatekeeper(infra_mcp, [])
    result = await gatekeeper.handle_tool_call(
        conversation_id="test",
        namespaced_tool="infra.query_database",
        arguments={"table": "users"},
    )
    data = json.loads(result)
    assert data["success"] is True
    assert data["count"] == 3


@pytest.mark.asyncio
async def test_reconnect_keeps_discovered_tools_callable(infra_mcp: MCPConnectionManager):
    assert any(tool.tool_name == "query_database" for tool in infra_mcp.get_all_tools())
    assert await infra_mcp.reconnect("infra") is True
    gatekeeper = _gatekeeper(infra_mcp, [])
    result = await gatekeeper.handle_tool_call(
        conversation_id="test",
        namespaced_tool="infra.query_database",
        arguments={"table": "users"},
    )
    data = json.loads(result)
    assert data["success"] is True
    assert data["count"] == 3
