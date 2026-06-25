"""Seed default policy rules and MCP servers."""

from __future__ import annotations

from app.store.database import MCPServerStore, PolicyStore, get_session, init_db
from app.store.models import MCPServerRecord, PolicyRuleRecord


DEFAULT_RULES = [
    {
        "name": "Block delete_records",
        "description": "Never allow destructive database deletes",
        "priority": 10,
        "enabled": True,
        "effect": "BLOCK",
        "match": {"tool_pattern": "delete_records"},
        "params": {"reason": "Destructive delete operations are blocked by policy"},
    },
    {
        "name": "Require approval for production deploy",
        "description": "Production deployments need human sign-off",
        "priority": 20,
        "enabled": True,
        "effect": "REQUIRE_APPROVAL",
        "match": {"tool_pattern": "deploy_service"},
        "params": {"reason": "Production deployments require admin approval"},
    },
    {
        "name": "Block env secret reads",
        "description": "Prevent reading production secrets",
        "priority": 15,
        "enabled": True,
        "effect": "BLOCK",
        "match": {"tool_pattern": "read_env_secret"},
        "params": {"reason": "Reading environment secrets is prohibited"},
    },
    {
        "name": "Validate deploy environment",
        "description": "Only allow staging deploys without approval",
        "priority": 25,
        "enabled": True,
        "effect": "VALIDATE",
        "match": {"tool_pattern": "deploy_service"},
        "params": {
            "type": "allowed_values",
            "arg_path": "environment",
            "allowed": ["staging", "production"],
        },
    },
    {
        "name": "Conversation token budget",
        "description": "Limit tokens per conversation",
        "priority": 100,
        "enabled": True,
        "effect": "BUDGET",
        "match": {},
        "params": {"token_limit": 50000},
    },
    {
        "name": "Block external email",
        "description": "Prevent data exfiltration via email",
        "priority": 12,
        "enabled": False,
        "effect": "BLOCK",
        "match": {"tool_pattern": "send_external_email"},
        "params": {"reason": "External email sending is blocked"},
    },
]


async def seed_database(custom_mcp_command: str, custom_mcp_args: list[str]) -> None:
    await init_db()
    policy_store = PolicyStore()
    mcp_store = MCPServerStore()

    existing_rules = await policy_store.list_rules()
    if not existing_rules:
        for rule_data in DEFAULT_RULES:
            await policy_store.create_rule(rule_data)

    existing_servers = await mcp_store.list_servers()
    if not existing_servers:
        await mcp_store.create({
            "name": "infra",
            "transport": "stdio",
            "command": custom_mcp_command,
            "args": custom_mcp_args,
            "enabled": True,
        })
