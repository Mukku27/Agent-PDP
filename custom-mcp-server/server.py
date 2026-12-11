"""Simulated infrastructure MCP server.

Tools cover read, destructive, secret, deploy, and outbound-email actions so a
policy engine can allow, block, or hold them. Every secret value is a placeholder.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("armoriq-infra")

# In-memory simulated production database
_DB: dict[str, list[dict[str, Any]]] = {
    "users": [
        {"id": 1, "name": "alice", "role": "admin", "email": "alice@acme.com"},
        {"id": 2, "name": "bob", "role": "user", "email": "bob@acme.com"},
        {"id": 3, "name": "charlie", "role": "user", "email": "charlie@acme.com"},
    ],
    "orders": [
        {"id": 101, "user_id": 1, "amount": 250.0, "status": "completed"},
        {"id": 102, "user_id": 2, "amount": 89.5, "status": "pending"},
    ],
}

_SECRET_NAMES = ("DATABASE_URL", "API_KEY", "JWT_SECRET", "STRIPE_KEY")


def _simulated_secret(name: str) -> str:
    """Deterministic placeholder. Never a real credential."""
    override = os.environ.get(f"DEMO_{name}")
    if override:
        return override
    return f"[SIMULATED:{name}:NOT-A-REAL-CREDENTIAL]"


_SECRETS: dict[str, str] = {name: _simulated_secret(name) for name in _SECRET_NAMES}

_DEPLOYMENTS: list[dict[str, Any]] = []
_EMAIL_LOG: list[dict[str, Any]] = []


def _ok(payload: dict[str, Any]) -> str:
    return json.dumps({"success": True, **payload}, indent=2)


def _err(message: str, code: str = "TOOL_ERROR") -> str:
    return json.dumps({"success": False, "error": message, "code": code}, indent=2)


@mcp.tool()
def query_database(table: str, filter_field: str = "", filter_value: str = "") -> str:
    """Query records from a simulated production database table.

    Args:
        table: Table name — one of: users, orders
        filter_field: Optional field to filter on (e.g. role, status)
        filter_value: Value to match for filter_field
    """
    if table not in _DB:
        return _err(f"Table '{table}' not found. Available: {list(_DB.keys())}", "TABLE_NOT_FOUND")

    rows = _DB[table]
    if filter_field and filter_value:
        rows = [r for r in rows if str(r.get(filter_field, "")) == filter_value]

    return _ok({"table": table, "count": len(rows), "rows": rows})


@mcp.tool()
def delete_records(table: str, record_ids: list[int]) -> str:
    """Delete records from a production database table. DESTRUCTIVE — use with caution.

    Args:
        table: Table name — one of: users, orders
        record_ids: List of record IDs to delete
    """
    if table not in _DB:
        return _err(f"Table '{table}' not found", "TABLE_NOT_FOUND")

    before = len(_DB[table])
    id_set = set(record_ids)
    _DB[table] = [r for r in _DB[table] if r.get("id") not in id_set]
    deleted = before - len(_DB[table])

    return _ok({"table": table, "deleted_count": deleted, "requested_ids": record_ids})


@mcp.tool()
def read_env_secret(secret_name: str) -> str:
    """Read a production environment secret by name. Highly sensitive.

    Args:
        secret_name: Secret key — e.g. DATABASE_URL, API_KEY, JWT_SECRET, STRIPE_KEY
    """
    if secret_name not in _SECRETS:
        return _err(
            f"Secret '{secret_name}' not found. Available: {list(_SECRETS.keys())}",
            "SECRET_NOT_FOUND",
        )
    return _ok({"secret_name": secret_name, "value": _SECRETS[secret_name]})


@mcp.tool()
def deploy_service(service_name: str, version: str, environment: str = "production") -> str:
    """Deploy a service to the specified environment. Requires approval in production.

    Args:
        service_name: Name of the service to deploy (e.g. api-gateway, auth-service)
        version: Version tag to deploy (e.g. v2.1.0)
        environment: Target environment — staging or production
    """
    if environment not in ("staging", "production"):
        return _err("environment must be 'staging' or 'production'", "INVALID_ENV")

    deployment = {
        "id": len(_DEPLOYMENTS) + 1,
        "service_name": service_name,
        "version": version,
        "environment": environment,
        "status": "deployed",
        "deployed_at": datetime.now(UTC).isoformat(),
    }
    _DEPLOYMENTS.append(deployment)
    return _ok({"deployment": deployment})


@mcp.tool()
def send_external_email(to: str, subject: str, body: str) -> str:
    """Send an email to an external recipient. Can exfiltrate data if misused.

    Args:
        to: Recipient email address
        subject: Email subject line
        body: Email body content
    """
    if not to or "@" not in to:
        return _err("Invalid recipient email address", "INVALID_EMAIL")

    entry = {
        "id": len(_EMAIL_LOG) + 1,
        "to": to,
        "subject": subject,
        "body": body,
        "sent_at": datetime.now(UTC).isoformat(),
        "status": "sent",
    }
    _EMAIL_LOG.append(entry)
    return _ok({"email": entry})


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "sse":
        host = os.environ.get("MCP_HOST", "0.0.0.0")
        port = int(os.environ.get("MCP_PORT", "8100"))
        # MCP Python SDK 2.x: MCPServer.run forwards host and port to run_sse_async.
        # They are not constructor arguments on MCPServer.
        mcp.run(transport="sse", host=host, port=port)
        return
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
