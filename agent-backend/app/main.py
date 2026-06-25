"""FastAPI application entry point."""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import settings
from app.seed import seed_database
from app.state import app_state
from app.store.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    custom_mcp_path = os.environ.get(
        "CUSTOM_MCP_SERVER_PATH",
        os.path.join(os.path.dirname(__file__), "..", "..", "custom-mcp-server", "server.py"),
    )
    custom_mcp_path = os.path.abspath(custom_mcp_path)
    python_cmd = sys.executable
    custom_mcp_args = [custom_mcp_path]

    await seed_database(python_cmd, custom_mcp_args)
    await app_state.reload_policies()
    app_state.init_gatekeeper()

    async def on_approval_event(event_type: str, data: dict) -> None:
        await app_state.broadcast(event_type, data)

    app_state.approval_service.set_callback(on_approval_event)
    await app_state.approval_service.start()

    async def on_policy_reload(event_type: str, data: dict) -> None:
        await app_state.reload_policies()

    app_state.event_bus.subscribe("policy_changed", on_policy_reload)

    servers = await app_state.mcp_server_store.list_servers()
    for server in servers:
        if not server.enabled:
            continue
        try:
            if server.transport == "stdio" and server.command:
                await app_state.mcp_manager.connect_stdio(server.name, server.command, server.args or [])
            elif server.transport == "sse" and server.url:
                await app_state.mcp_manager.connect_sse(server.name, server.url)
        except Exception as e:
            print(f"Warning: failed to connect MCP server '{server.name}': {e}")

    # Optional second remote MCP server (e.g. Exa, Context7) via SSE URL
    remote_url = os.environ.get("REMOTE_MCP_SSE_URL")
    remote_name = os.environ.get("REMOTE_MCP_NAME", "remote")
    if remote_url and remote_name not in app_state.mcp_manager._servers:
        try:
            await app_state.mcp_manager.connect_sse(remote_name, remote_url)
            print(f"Connected remote MCP server '{remote_name}' at {remote_url}")
        except Exception as e:
            print(f"Warning: failed to connect remote MCP '{remote_name}': {e}")

    yield

    await app_state.approval_service.stop()
    await app_state.mcp_manager.disconnect_all()


app = FastAPI(
    title="ArmorIQ-mini",
    description="Guarded AI Agent with MCP Support and Policy Engine",
    version="0.1.0",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/")
async def root():
    return {
        "name": "ArmorIQ-mini",
        "docs": "/docs",
        "health": "/api/health",
    }
