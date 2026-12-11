"""Auth, registration checks, redaction, and durable audit."""

from __future__ import annotations

import json

import pytest
from app.audit.chain import AuditChain, AuditEntry
from app.config import settings
from app.mcp.registration import RegistrationError, check_registration, validate_sse_url
from app.policy.evaluator import PolicyEvaluator
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.rules import PolicyEffect, PolicyRule, RuleMatch
from app.security.auth import install_auth
from app.security.redact import redact
from app.store.database import AuditStore, init_db
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
async def db():
    await init_db()


def test_redact_keys_and_token_shapes():
    cleaned = redact(
        {
            "table": "users",
            "api_key": "sk-abcdefghij123456",
            "note": "Authorization: Bearer super-secret-value",
            "nested": [{"password": "hunter2", "ok": True}],
        }
    )
    assert cleaned["table"] == "users"
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"][0]["password"] == "[REDACTED]"
    assert cleaned["nested"][0]["ok"] is True
    assert "super-secret-value" not in cleaned["note"]
    assert "sk-" not in json.dumps(cleaned)


def test_redact_parses_json_strings():
    raw = json.dumps({"api_key": "sk-abcdefghij123456", "count": 1})
    cleaned = json.loads(redact(raw))
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["count"] == 1


def test_stdio_registration_is_disabled_by_default():
    with pytest.raises(RegistrationError) as caught:
        check_registration("stdio", "python", None)
    assert caught.value.status_code == 403


def test_sse_url_rejects_metadata_and_credentials():
    with pytest.raises(RegistrationError):
        validate_sse_url("http://169.254.169.254/latest/meta-data")
    with pytest.raises(RegistrationError):
        validate_sse_url("http://user:pass@127.0.0.1:8100/sse")
    with pytest.raises(RegistrationError):
        validate_sse_url("file:///etc/passwd")
    with pytest.raises(RegistrationError):
        validate_sse_url("http://[::ffff:169.254.169.254]/latest/meta-data")
    assert validate_sse_url("http://127.0.0.1:8100/sse") == "http://127.0.0.1:8100/sse"


def test_bearer_auth_protects_api_routes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "api_token", "local-test-token")
    app = FastAPI()
    install_auth(app)

    @app.get("/api/rules")
    def rules():
        return []

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    client = TestClient(app)
    assert client.get("/api/rules").status_code == 401
    assert client.get("/api/rules", headers={"Authorization": "Bearer no"}).status_code == 401
    allowed = client.get("/api/rules", headers={"Authorization": "Bearer local-test-token"})
    assert allowed.status_code == 200
    assert client.get("/api/health").status_code == 200


def test_auth_is_off_when_the_token_is_empty(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "api_token", "")
    app = FastAPI()
    install_auth(app)

    @app.get("/api/rules")
    def rules():
        return {"open": True}

    client = TestClient(app)
    assert client.get("/api/rules").status_code == 200


@pytest.mark.asyncio
async def test_audit_entries_are_redacted_and_reload(db):
    store = AuditStore()
    chain = AuditChain()

    async def persist(entry: AuditEntry) -> None:
        await store.persist_entry(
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

    async def mcp_call(name: str, arguments: dict) -> str:
        return json.dumps({"ok": True, "api_key": "sk-abcdefghij123456"})

    evaluator = PolicyEvaluator()
    evaluator.set_rules(
        [
            PolicyRule(
                id="allow-query",
                name="Allow query",
                priority=10,
                effect=PolicyEffect.ALLOW,
                match=RuleMatch(tool_pattern="query_database"),
            )
        ]
    )
    gatekeeper = PolicyGatekeeper(
        evaluator=evaluator,
        approval_service=_UnusedApprovals(),
        audit_chain=chain,
        mcp_call_fn=mcp_call,
        persist_audit=persist,
    )
    result = await gatekeeper.handle_tool_call(
        conversation_id="c1",
        namespaced_tool="infra.query_database",
        arguments={"table": "users", "api_key": "sk-abcdefghij123456"},
    )
    assert json.loads(result)["ok"] is True

    records = await store.list_chain()
    stored = json.dumps([record.payload for record in records])
    assert "sk-abcdefghij123456" not in stored
    assert "[REDACTED]" in stored

    restored = AuditChain()
    restored.load(
        [
            AuditEntry(
                id=record.id,
                seq=record.seq,
                timestamp=str(record.timestamp),
                event_type=record.event_type,
                conversation_id=record.conversation_id,
                payload=record.payload or {},
                prev_hash=record.prev_hash,
                entry_hash=record.entry_hash,
            )
            for record in records
        ]
    )
    ok, message = restored.verify_integrity()
    assert ok, message


def test_fly_toml_parses():
    import tomllib
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "fly.toml"
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    assert data["app"] == "armoriq-mini-backend"


def test_rule_writes_reject_invalid_shapes():
    from app.api.routes import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    client = TestClient(app)
    base = {"name": "example", "effect": "BLOCK", "match": {}, "params": {}}

    assert client.post("/api/rules", json={**base, "effect": "ALLOW_ALL"}).status_code == 422
    assert client.post("/api/rules", json={**base, "effect": "VALIDATE", "params": {}}).status_code == 422
    assert client.post("/api/rules", json={**base, "match": {"arg_pattern": "["}}).status_code == 422
    assert client.post(
        "/api/rules",
        json={**base, "effect": "BUDGET", "params": {"token_limit": 0}},
    ).status_code == 422
    assert client.patch("/api/rules/missing", json={"effect": "NOPE"}).status_code == 422
    assert client.patch("/api/rules/missing", json={"effect": "VALIDATE"}).status_code == 422
    assert client.patch("/api/rules/missing", json={"match": {"arg_pattern": "["}}).status_code == 422

    from app.api.routes import CreateRuleRequest, UpdateRuleRequest

    CreateRuleRequest(
        name="path",
        effect="VALIDATE",
        params={"type": "path_prefix", "arg_path": "path", "prefix": "/workspace/"},
    )
    CreateRuleRequest(name="budget", effect="BUDGET", params={})
    UpdateRuleRequest(enabled=False)


class _UnusedApprovals:
    """The allow path does not touch approvals."""

    async def request_approval(self, **kwargs):
        raise AssertionError("allow path must not request approval")
