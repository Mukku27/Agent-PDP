"""MCP client connection wrapper with health tracking."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@dataclass
class DiscoveredTool:
    namespaced_name: str
    server_name: str
    tool_name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ServerConnection:
    name: str
    transport: str
    command: str | None = None
    args: list[str] = field(default_factory=list)
    url: str | None = None
    healthy: bool = True
    tools: list[DiscoveredTool] = field(default_factory=list)
    failure_count: int = 0
    _session: ClientSession | None = field(default=None, repr=False)
    _task: asyncio.Task[None] | None = field(default=None, repr=False)
    _ready: asyncio.Event | None = field(default=None, repr=False)
    _stop: asyncio.Event | None = field(default=None, repr=False)
    _connect_error: BaseException | None = field(default=None, repr=False)


class MCPConnectionManager:
    """Manages MCP server connections with live discovery, namespacing, and circuit breaker.

    Each session runs in its own task. The MCP SDK's stdio and SSE clients use
    cancel scopes that must be entered and exited in that same task.
    """

    def __init__(self, tool_timeout: float = 30.0, max_failures: int = 3) -> None:
        self._servers: dict[str, ServerConnection] = {}
        self._tool_timeout = tool_timeout
        self._max_failures = max_failures
        self._lock = asyncio.Lock()

    async def connect_stdio(self, name: str, command: str, args: list[str] | None = None) -> ServerConnection:
        async with self._lock:
            if name in self._servers:
                await self._disconnect_unlocked(name)
            conn = ServerConnection(name=name, transport="stdio", command=command, args=args or [])
            return await self._start(conn)

    async def connect_sse(self, name: str, url: str) -> ServerConnection:
        """Connect a remote MCP server over SSE."""
        async with self._lock:
            if name in self._servers:
                await self._disconnect_unlocked(name)
            conn = ServerConnection(name=name, transport="sse", url=url)
            try:
                return await self._start(conn)
            except Exception as e:
                raise RuntimeError(f"Failed to connect SSE MCP server '{name}': {e}") from e

    def _open_transport(self, conn: ServerConnection):
        if conn.transport == "stdio":
            # Pass no extra environment. The SDK inherits a safe default (PATH, HOME)
            # and merges anything set here over it, so copying os.environ would leak
            # API keys into the tool process.
            params = StdioServerParameters(
                command=conn.command or sys.executable,
                args=conn.args,
            )
            return stdio_client(params)
        from mcp.client.sse import sse_client

        if not conn.url:
            raise RuntimeError(f"MCP server '{conn.name}' is missing an SSE URL")
        return sse_client(conn.url)

    async def _serve(self, conn: ServerConnection) -> None:
        ready = conn._ready
        assert ready is not None
        try:
            async with self._open_transport(conn) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    conn._session = session
                    conn.tools = await self._discover_tools(conn)
                    conn.healthy = True
                    conn.failure_count = 0
                    ready.set()
                    assert conn._stop is not None
                    await conn._stop.wait()
        except Exception as exc:
            conn._connect_error = exc
            conn.healthy = False
            conn.failure_count += 1
            if not ready.is_set():
                ready.set()
        finally:
            conn._session = None

    async def _start(self, conn: ServerConnection) -> ServerConnection:
        conn._ready = asyncio.Event()
        conn._stop = asyncio.Event()
        conn._task = asyncio.create_task(self._serve(conn), name=f"mcp-{conn.name}")
        await conn._ready.wait()
        if conn._connect_error is not None:
            await self._finish(conn)
            raise RuntimeError(
                f"Failed to connect MCP server '{conn.name}': {conn._connect_error}"
            ) from conn._connect_error
        self._servers[conn.name] = conn
        return conn

    async def _finish(self, conn: ServerConnection) -> None:
        if conn._stop is not None and not conn._stop.is_set():
            conn._stop.set()
        task = conn._task
        if task is None:
            return
        try:
            await asyncio.wait_for(task, timeout=5)
        except Exception:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    async def _discover_tools(self, conn: ServerConnection) -> list[DiscoveredTool]:
        if not conn._session:
            return []
        result = await conn._session.list_tools()
        tools: list[DiscoveredTool] = []
        for t in result.tools:
            namespaced = f"{conn.name}.{t.name}"
            schema = getattr(t, "input_schema", None) or {}
            tools.append(
                DiscoveredTool(
                    namespaced_name=namespaced,
                    server_name=conn.name,
                    tool_name=t.name,
                    description=t.description or "",
                    input_schema=schema or {},
                )
            )
        return tools

    async def refresh_tools(self, name: str) -> list[DiscoveredTool]:
        conn = self._servers.get(name)
        if not conn or not conn._session:
            return []
        conn.tools = await self._discover_tools(conn)
        return conn.tools

    def get_all_tools(self) -> list[DiscoveredTool]:
        tools: list[DiscoveredTool] = []
        for conn in self._servers.values():
            if conn.healthy:
                tools.extend(conn.tools)
        return tools

    def parse_namespaced_tool(self, namespaced_name: str) -> tuple[str, str]:
        if "." not in namespaced_name:
            raise ValueError(f"Tool name must be namespaced as server.tool, got: {namespaced_name}")
        server_name, tool_name = namespaced_name.split(".", 1)
        return server_name, tool_name

    async def call_tool(self, namespaced_name: str, arguments: dict[str, Any]) -> str:
        server_name, tool_name = self.parse_namespaced_tool(namespaced_name)
        conn = self._servers.get(server_name)

        if not conn or not conn.healthy:
            raise RuntimeError(f"MCP server '{server_name}' is unavailable")

        if conn.failure_count >= self._max_failures:
            conn.healthy = False
            raise RuntimeError(f"MCP server '{server_name}' circuit breaker open")

        if not conn._session:
            raise RuntimeError(f"No active session for server '{server_name}'")

        try:
            result = await asyncio.wait_for(
                conn._session.call_tool(
                    tool_name,
                    arguments,
                    read_timeout_seconds=self._tool_timeout,
                ),
                timeout=self._tool_timeout + 1,
            )
            conn.failure_count = 0
            texts: list[str] = []
            for content in getattr(result, "content", None) or []:
                if hasattr(content, "text"):
                    texts.append(content.text)
                else:
                    texts.append(str(content))
            return "\n".join(texts) if texts else json.dumps({"result": "ok"})
        except asyncio.TimeoutError:
            conn.failure_count += 1
            if conn.failure_count >= self._max_failures:
                conn.healthy = False
            raise RuntimeError(f"Tool call timed out on server '{server_name}'") from None
        except Exception as e:
            conn.failure_count += 1
            if conn.failure_count >= self._max_failures:
                conn.healthy = False
            raise RuntimeError(f"Tool call failed on '{server_name}.{tool_name}': {e}") from e

    async def reconnect(self, name: str) -> bool:
        async with self._lock:
            conn = self._servers.get(name)
            if not conn:
                return False
            saved = ServerConnection(
                name=conn.name,
                transport=conn.transport,
                command=conn.command,
                args=list(conn.args),
                url=conn.url,
            )
            await self._disconnect_unlocked(name)
            try:
                if saved.transport == "stdio" and saved.command:
                    await self._start(
                        ServerConnection(
                            name=saved.name,
                            transport="stdio",
                            command=saved.command,
                            args=saved.args,
                        )
                    )
                elif saved.transport == "sse" and saved.url:
                    await self._start(ServerConnection(name=saved.name, transport="sse", url=saved.url))
                else:
                    return False
                return True
            except Exception:
                return False

    async def _disconnect_unlocked(self, name: str) -> None:
        conn = self._servers.pop(name, None)
        if not conn:
            return
        await self._finish(conn)

    async def disconnect(self, name: str) -> None:
        async with self._lock:
            await self._disconnect_unlocked(name)

    async def disconnect_all(self) -> None:
        async with self._lock:
            for name in list(self._servers.keys()):
                await self._disconnect_unlocked(name)

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "name": c.name,
                "transport": c.transport,
                "healthy": c.healthy,
                "failure_count": c.failure_count,
                "tool_count": len(c.tools),
                "tools": [t.namespaced_name for t in c.tools],
            }
            for c in self._servers.values()
        ]
