"""Agent loop history and token metering, without calling Gemini."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from app.approvals.service import ApprovalService
from app.audit.chain import AuditChain
from app.mcp.manager import DiscoveredTool
from app.orchestrator import AgentOrchestrator, assistant_text, history_text, turn_token_count
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch


def _tool() -> DiscoveredTool:
    return DiscoveredTool(
        namespaced_name="infra.query_database",
        server_name="infra",
        tool_name="query_database",
        description="Query a table",
        input_schema={"type": "object", "properties": {"table": {"type": "string"}}},
    )


class _Tools:
    def get_all_tools(self) -> list[DiscoveredTool]:
        return [_tool()]


class _Call:
    def __init__(self, name: str, args: dict | None = None) -> None:
        self.name = name
        self.args = args or {}


class _Part:
    def __init__(self, text: str | None) -> None:
        self.text = text


class _Response:
    def __init__(self, *, text: str | None = None, calls: list[_Call] | None = None, usage: object | None = None) -> None:
        self.function_calls = calls or []
        self.usage_metadata = usage
        self.candidates = [SimpleNamespace(content=SimpleNamespace(parts=[_Part(text)] if text else []))]


class _Usage:
    def __init__(self, total: int | None = None, prompt: int | None = None, candidates: int | None = None) -> None:
        self.total_token_count = total
        self.prompt_token_count = prompt
        self.candidates_token_count = candidates


class _Chat:
    def __init__(self, script: list[_Response]) -> None:
        self.script = script
        self.history = None
        self.messages: list[object] = []

    def create(self, model: str, config: object, history: list) -> "_Chat":
        self.history = history
        return self

    async def send_message(self, message: object, config: object = None) -> _Response:
        self.messages.append(message)
        return self.script.pop(0)


def _orchestrator(chat: _Chat, gatekeeper: PolicyGatekeeper) -> AgentOrchestrator:
    orchestrator = AgentOrchestrator(_Tools(), gatekeeper)  # type: ignore[arg-type]
    orchestrator._client = SimpleNamespace(aio=SimpleNamespace(chats=chat))  # type: ignore[assignment]
    return orchestrator


def test_turn_token_count_uses_metadata_or_falls_back():
    assert turn_token_count(_Response(usage=_Usage(total=250))) == 250
    assert turn_token_count(_Response(usage=_Usage(total=None, prompt=30, candidates=12))) == 42
    assert turn_token_count(_Response()) == 100


def test_history_text_reads_legacy_event_json():
    raw = json.dumps(
        [
            {"type": "text", "content": "There are 3 users."},
            {"type": "tool_call", "tool": "infra.query_database"},
        ]
    )
    assert history_text(raw) == "There are 3 users."
    assert assistant_text([{"type": "text", "content": "There are 3 users."}]) == "There are 3 users."


@pytest.mark.asyncio
async def test_prior_user_and_assistant_turns_reach_the_model():
    chat = _Chat([_Response(text="done")])
    gatekeeper = PolicyGatekeeper(
        evaluator=PolicyEvaluator(),
        approval_service=ApprovalService(),
        audit_chain=AuditChain(),
        mcp_call_fn=_unused_call,
    )
    orchestrator = _orchestrator(chat, gatekeeper)
    legacy = json.dumps([{"type": "text", "content": "There are 3 users."}])
    events = []
    async for event in orchestrator.run(
        "c1",
        "how many orders?",
        history=[
            {"role": "user", "content": "list users"},
            {"role": "assistant", "content": legacy},
        ],
    ):
        events.append(event)

    assert chat.history is not None
    assert [item.role for item in chat.history] == ["user", "model"]
    assert [item.parts[0].text for item in chat.history] == ["list users", "There are 3 users."]
    assert chat.messages == ["how many orders?"]
    assert any(event.get("type") == "text" and event.get("content") == "done" for event in events)


@pytest.mark.asyncio
async def test_usage_metadata_is_metered_once_and_can_block():
    recorded: list[int] = []

    async def mcp_call(name: str, arguments: dict) -> str:
        recorded.append(1)
        return json.dumps({"success": True, "count": 3})

    evaluator = PolicyEvaluator()
    evaluator.set_rules(
        [
            PolicyRule(
                id="allow-query",
                name="Allow query",
                priority=10,
                effect=PolicyEffect.ALLOW,
                match=RuleMatch(tool_pattern="query_database"),
            ),
            PolicyRule(
                id="budget",
                name="Budget",
                priority=100,
                effect=PolicyEffect.BUDGET,
                match=RuleMatch(),
                params={"token_limit": 50},
            ),
        ]
    )
    gatekeeper = PolicyGatekeeper(
        evaluator=evaluator,
        approval_service=ApprovalService(),
        audit_chain=AuditChain(),
        mcp_call_fn=mcp_call,
    )
    chat = _Chat(
        [
            _Response(
                calls=[
                    _Call("infra__query_database", {"table": "users"}),
                    _Call("infra__query_database", {"table": "orders"}),
                ],
                usage=_Usage(total=40),
            ),
            _Response(calls=[_Call("infra__query_database", {"table": "users"})], usage=_Usage(total=20)),
            _Response(text="stopped", usage=_Usage(total=1)),
        ]
    )
    orchestrator = _orchestrator(chat, gatekeeper)
    events = []
    async for event in orchestrator.run("c-budget", "query the tables"):
        events.append(event)

    results = [event for event in events if event.get("type") == "tool_result"]
    assert len(results) == 3
    assert json.loads(results[0]["result"])["success"] is True
    assert json.loads(results[1]["result"])["success"] is True
    blocked = json.loads(results[2]["result"])
    assert blocked["blocked"] is True
    assert "budget" in blocked["reason"].lower()
    assert recorded == [1, 1]
    assert evaluator.budget_tracker.snapshot("c-budget")["tokens_used"] == 40


async def _unused_call(name: str, arguments: dict) -> str:
    raise AssertionError("history test must not call a tool")
