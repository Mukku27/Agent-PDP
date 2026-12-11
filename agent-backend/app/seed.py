"""Seed default policy rules and MCP servers."""

from __future__ import annotations

from app.store.database import MCPServerStore, PolicyStore, init_db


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
        "name": "Block env secret reads",
        "description": "Prevent reading environment secrets",
        "priority": 15,
        "enabled": True,
        "effect": "BLOCK",
        "match": {"tool_pattern": "read_env_secret"},
        "params": {"reason": "Reading environment secrets is prohibited"},
    },
    {
        "name": "Require approval for external email",
        "description": "Outbound email can leave the environment and needs a person",
        "priority": 18,
        "enabled": True,
        "effect": "REQUIRE_APPROVAL",
        "match": {"tool_pattern": "send_external_email"},
        "params": {"reason": "External email requires admin approval"},
    },
    {
        "name": "Require approval for production deploy",
        "description": "Production deployments need human sign-off",
        "priority": 20,
        "enabled": True,
        "effect": "REQUIRE_APPROVAL",
        "match": {
            "tool_pattern": "deploy_service",
            "arg_path": "environment",
            "arg_pattern": "^production$",
        },
        "params": {"reason": "Production deployments require admin approval"},
    },
    {
        "name": "Validate deploy environment",
        "description": "Deployments must target staging or production",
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
        "name": "Allow staging deploys",
        "description": "Staging deploys proceed when validation passes",
        "priority": 30,
        "enabled": True,
        "effect": "ALLOW",
        "match": {
            "tool_pattern": "deploy_service",
            "arg_path": "environment",
            "arg_pattern": "^staging$",
        },
        "params": {},
    },
    {
        "name": "Allow database queries",
        "description": "Read-only table queries are permitted",
        "priority": 40,
        "enabled": True,
        "effect": "ALLOW",
        "match": {"tool_pattern": "query_database"},
        "params": {},
    },
    {
        "name": "Conversation token budget",
        "description": "Limit metered tokens per conversation",
        "priority": 100,
        "enabled": True,
        "effect": "BUDGET",
        "match": {},
        "params": {"token_limit": 50000},
    },
]


async def seed_database(custom_mcp_command: str, custom_mcp_args: list[str]) -> None:
    await init_db()
    policy_store = PolicyStore()
    mcp_store = MCPServerStore()

    existing_rules = await policy_store.list_rules()
    existing_names = {rule.name for rule in existing_rules}
    for rule_data in DEFAULT_RULES:
        if rule_data["name"] not in existing_names:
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
