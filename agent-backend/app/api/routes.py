"""FastAPI route handlers."""

from __future__ import annotations

import json
from typing import Any

from fastapi import (
    APIRouter,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    WebSocketException,
    status,
)
from pydantic import BaseModel, Field

from app.config import settings
from app.mcp.registration import RegistrationError, check_registration
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch, ToolCallIntent
from app.security.auth import token_matches
from app.state import app_state

router = APIRouter()


class CreateRuleRequest(BaseModel):
    name: str
    description: str = ""
    priority: int = 100
    enabled: bool = True
    effect: str
    match: dict[str, Any] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)


class UpdateRuleRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    priority: int | None = None
    enabled: bool | None = None
    effect: str | None = None
    match: dict[str, Any] | None = None
    params: dict[str, Any] | None = None


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class ApprovalActionRequest(BaseModel):
    approved: bool
    resolved_by: str = "admin"


class DryRunRequest(BaseModel):
    tool_name: str
    server_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    conversation_id: str = "dry-run"
    candidate_rule: CreateRuleRequest


class MCPServerRequest(BaseModel):
    name: str
    transport: str
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    url: str | None = None


@router.get("/health")
async def health():
    integrity_ok, integrity_msg = app_state.audit_chain.verify_integrity()
    return {
        "status": "ok",
        "audit_integrity": integrity_ok,
        "audit_message": integrity_msg,
        "mcp_servers": app_state.mcp_manager.list_servers(),
        "policy_rules": len(app_state.evaluator.get_rules()),
    }


@router.get("/rules")
async def list_rules():
    records = await app_state.policy_store.list_rules()
    return [r.model_dump(mode="json") for r in records]


@router.post("/rules")
async def create_rule(req: CreateRuleRequest):
    record = await app_state.policy_store.create_rule(req.model_dump())
    await app_state.reload_policies()
    return record.model_dump(mode="json")


@router.patch("/rules/{rule_id}")
async def update_rule(rule_id: str, req: UpdateRuleRequest):
    data = {k: v for k, v in req.model_dump().items() if v is not None}
    record = await app_state.policy_store.update_rule(rule_id, data)
    if not record:
        raise HTTPException(404, "Rule not found")
    await app_state.reload_policies()
    return record.model_dump(mode="json")


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: str):
    ok = await app_state.policy_store.delete_rule(rule_id)
    if not ok:
        raise HTTPException(404, "Rule not found")
    await app_state.reload_policies()
    return {"deleted": True}


@router.get("/approvals")
async def list_approvals():
    return await app_state.approval_service.list_pending()


@router.post("/approvals/{approval_id}/resolve")
async def resolve_approval(approval_id: str, req: ApprovalActionRequest):
    ok = await app_state.approval_service.resolve(approval_id, req.approved, req.resolved_by)
    if not ok:
        raise HTTPException(404, "Approval not found")
    return {"resolved": True, "approved": req.approved}


@router.get("/audit")
async def list_audit(conversation_id: str | None = None, limit: int = 100):
    entries = app_state.audit_chain.get_entries(conversation_id, limit)
    integrity_ok, integrity_msg = app_state.audit_chain.verify_integrity()
    return {
        "entries": entries,
        "integrity_ok": integrity_ok,
        "integrity_message": integrity_msg,
        "chain_head": app_state.audit_chain.last_hash,
    }


@router.get("/mcp/servers")
async def list_mcp_servers():
    return {
        "connected": app_state.mcp_manager.list_servers(),
        "registered": [s.model_dump(mode="json") for s in await app_state.mcp_server_store.list_servers()],
    }


@router.post("/mcp/servers")
async def register_mcp_server(req: MCPServerRequest):
    try:
        normalized_url = check_registration(req.transport, req.command, req.url)
    except RegistrationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    if normalized_url is not None:
        req.url = normalized_url

    record = await app_state.mcp_server_store.create(req.model_dump())
    try:
        if req.transport == "stdio":
            await app_state.mcp_manager.connect_stdio(req.name, req.command or "", req.args)
        else:
            await app_state.mcp_manager.connect_sse(req.name, req.url or "")
    except Exception as e:
        await app_state.mcp_server_store.delete(record.id)
        raise HTTPException(500, f"Failed to connect MCP server: {e}") from e

    tools = app_state.mcp_manager.get_all_tools()
    await app_state.broadcast("mcp_server_added", {
        "server": record.model_dump(mode="json"),
        "tools": [t.namespaced_name for t in tools],
    })
    return {"server": record.model_dump(mode="json"), "tools": [t.namespaced_name for t in tools]}


@router.delete("/mcp/servers/{server_id}")
async def remove_mcp_server(server_id: str):
    servers = await app_state.mcp_server_store.list_servers()
    target = next((s for s in servers if s.id == server_id), None)
    if not target:
        raise HTTPException(404, "Server not found")
    await app_state.mcp_manager.disconnect(target.name)
    await app_state.mcp_server_store.delete(server_id)
    await app_state.broadcast("mcp_server_removed", {"server_id": server_id})
    return {"deleted": True}


@router.post("/mcp/servers/{name}/reconnect")
async def reconnect_mcp_server(name: str):
    ok = await app_state.mcp_manager.reconnect(name)
    if not ok:
        raise HTTPException(500, f"Failed to reconnect MCP server '{name}'")
    await app_state.broadcast("mcp_server_reconnected", {"name": name})
    return {"reconnected": True, "server": name}


@router.get("/tools")
async def list_tools():
    tools = app_state.mcp_manager.get_all_tools()
    return [
        {
            "name": t.namespaced_name,
            "server": t.server_name,
            "tool": t.tool_name,
            "description": t.description,
            "schema": t.input_schema,
        }
        for t in tools
    ]


@router.get("/budget/{conversation_id}")
async def get_budget(conversation_id: str):
    return app_state.evaluator.budget_tracker.snapshot(conversation_id)


@router.post("/policy/dry-run")
async def dry_run_policy(req: DryRunRequest):
    if not app_state.gatekeeper:
        raise HTTPException(503, "Gatekeeper not initialized")

    intent = ToolCallIntent(
        conversation_id=req.conversation_id,
        tool_name=req.tool_name,
        server_name=req.server_name,
        arguments=req.arguments,
    )
    candidate = PolicyRule(
        id="dry-run-candidate",
        name=req.candidate_rule.name,
        description=req.candidate_rule.description,
        priority=req.candidate_rule.priority,
        enabled=True,
        effect=PolicyEffect(req.candidate_rule.effect),
        match=RuleMatch(**req.candidate_rule.match),
        params=req.candidate_rule.params,
    )
    current = app_state.evaluator.evaluate(intent)
    projected = app_state.gatekeeper.dry_run_rule(intent, candidate)
    return {
        "current_decision": current.model_dump(),
        "projected_decision": projected.model_dump(),
        "would_change": current.effect != projected.effect or current.allowed != projected.allowed,
    }


@router.post("/chat")
async def chat(req: ChatRequest):
    if not app_state.orchestrator:
        raise HTTPException(503, "Agent not initialized")

    if req.conversation_id:
        conv = await app_state.conversation_store.get(req.conversation_id)
        if not conv:
            conv = await app_state.conversation_store.create()
    else:
        conv = await app_state.conversation_store.create()

    await app_state.conversation_store.append_message(conv.id, {"role": "user", "content": req.message})

    events = []
    async for event in app_state.orchestrator.run(conv.id, req.message, history=conv.messages):
        events.append(event)
        await app_state.broadcast("chat_event", {"conversation_id": conv.id, **event})

    await app_state.conversation_store.append_message(conv.id, {
        "role": "assistant",
        "content": json.dumps(events),
    })

    return {"conversation_id": conv.id, "events": events}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    if not token_matches(websocket.query_params.get("token", ""), settings.api_token):
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION)
    await app_state.ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        app_state.ws_manager.disconnect(websocket)
