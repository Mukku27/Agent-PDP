"""Gemini-powered agent orchestrator with tool-use loop."""

from __future__ import annotations

import json
from typing import Any, AsyncGenerator

from google import genai
from google.genai import types

from app.config import settings
from app.mcp.manager import DiscoveredTool, MCPConnectionManager
from app.policy.gatekeeper import PolicyGatekeeper
from app.policy.injection import blocks_model_input, scan_for_injection


def history_text(content: Any) -> str:
    """Text to replay for one stored turn.

    Older assistant rows were a JSON list of events. Pull the text events out
    of that list so the model still sees what it said.
    """
    if not isinstance(content, str):
        return ""
    stripped = content.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return content
        if isinstance(parsed, list):
            parts = [
                str(item["content"])
                for item in parsed
                if isinstance(item, dict) and item.get("type") == "text" and item.get("content")
            ]
            return "\n".join(parts)
    return content


def contents_from_history(history: list[dict[str, Any]] | None) -> list[types.Content]:
    contents: list[types.Content] = []
    for msg in history or []:
        text = history_text(msg.get("content", ""))
        if not text:
            continue
        role = "user" if msg.get("role") == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    return contents


def turn_token_count(response: Any) -> int:
    """Tokens to meter for one model response.

    Prefers Gemini usage metadata. Falls back to 100 only when that metadata
    is missing, which is what the agent loop used to hardcode.
    """
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return 100
    total = getattr(usage, "total_token_count", None)
    if total is None:
        prompt = getattr(usage, "prompt_token_count", None) or 0
        candidates = getattr(usage, "candidates_token_count", None) or 0
        total = prompt + candidates
    try:
        return int(total)
    except (TypeError, ValueError):
        return 100


def assistant_text(events: list[dict[str, Any]]) -> str:
    """Plain assistant text stored for the next turn."""
    parts = [str(event["content"]) for event in events if event.get("type") == "text" and event.get("content")]
    if parts:
        return "\n".join(parts)
    tools = [str(event["tool"]) for event in events if event.get("type") == "tool_call" and event.get("tool")]
    if tools:
        return "Tool calls: " + ", ".join(tools)
    return "(no text response)"


class AgentOrchestrator:
    SYSTEM_PROMPT = """You are ArmorIQ-mini, a guarded AI agent with access to external tools via MCP.
You can query databases, manage infrastructure, and look up documentation.
Always respect policy decisions — if a tool call is blocked, explain why to the user.
Never attempt to bypass security guardrails. Be concise and helpful."""

    def __init__(
        self,
        mcp_manager: MCPConnectionManager,
        gatekeeper: PolicyGatekeeper,
    ) -> None:
        self._mcp = mcp_manager
        self._gatekeeper = gatekeeper
        self._client: genai.Client | None = None
        if settings.gemini_api_key:
            self._client = genai.Client(api_key=settings.gemini_api_key)

    def _build_gemini_tools(self, tools: list[DiscoveredTool]) -> types.Tool | None:
        declarations = []
        for tool in tools:
            schema = tool.input_schema or {"type": "object", "properties": {}}
            if "type" not in schema:
                schema = {
                    "type": "object",
                    "properties": schema.get("properties", {}),
                    "required": schema.get("required", []),
                }
            declarations.append(
                types.FunctionDeclaration(
                    name=tool.namespaced_name.replace(".", "__"),
                    description=f"[{tool.server_name}] {tool.description}",
                    parameters_json_schema=schema,
                )
            )
        return types.Tool(function_declarations=declarations) if declarations else None

    def _to_namespaced(self, gemini_name: str) -> str:
        return gemini_name.replace("__", ".")

    def _build_chat_config(self, gemini_tool: types.Tool | None) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=self.SYSTEM_PROMPT,
            tools=[gemini_tool] if gemini_tool else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    async def run(
        self,
        conversation_id: str,
        user_message: str,
        history: list[dict[str, Any]] | None = None,
        max_turns: int = 8,
    ) -> AsyncGenerator[dict[str, Any], None]:
        if not self._client:
            yield {
                "type": "error",
                "content": "GEMINI_API_KEY is not configured. Add it to the project root .env file.",
            }
            return

        scan = scan_for_injection(user_message, source="user_input")
        if blocks_model_input(scan):
            yield {
                "type": "injection_warning",
                "content": scan.reason,
                "patterns": scan.patterns_matched,
            }
            yield {"type": "done", "content": "Request blocked by input policy"}
            return

        tools = self._mcp.get_all_tools()
        if not tools:
            yield {"type": "error", "content": "No MCP tools available. Connect MCP servers first."}
            return

        gemini_tool = self._build_gemini_tools(tools)
        chat_config = self._build_chat_config(gemini_tool)
        yield {"type": "status", "content": f"Agent started with {len(tools)} tools from {len({t.server_name for t in tools})} server(s)"}

        chat_history = contents_from_history(history)

        chat = self._client.aio.chats.create(
            model=settings.gemini_model,
            config=chat_config,
            history=chat_history,
        )
        current_message: str | list[types.Part] = user_message

        for _turn in range(max_turns):
            try:
                response = await chat.send_message(
                    current_message,
                    config=chat_config,
                )
            except Exception as e:
                yield {"type": "error", "content": f"Gemini API error: {e}"}
                return

            if not response.candidates:
                yield {"type": "error", "content": "No response from model"}
                return

            function_calls = list(response.function_calls or [])
            text_parts = []

            parts = response.candidates[0].content.parts or []
            for part in parts:
                if part.text:
                    text_parts.append(part.text)

            if text_parts:
                yield {"type": "text", "content": "".join(text_parts)}

            if not function_calls:
                break

            turn_tokens = turn_token_count(response)
            function_response_parts: list[types.Part] = []
            for index, fc in enumerate(function_calls):
                namespaced = self._to_namespaced(fc.name)
                args = dict(fc.args) if fc.args else {}

                yield {"type": "tool_call", "tool": namespaced, "arguments": args}

                result = await self._gatekeeper.handle_tool_call(
                    conversation_id=conversation_id,
                    namespaced_tool=namespaced,
                    arguments=args,
                    tokens_used=turn_tokens if index == 0 else 0,
                )

                yield {"type": "tool_result", "tool": namespaced, "result": result[:2000]}

                function_response_parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": result},
                    )
                )

            current_message = function_response_parts

        yield {"type": "done", "content": "Agent turn complete"}
