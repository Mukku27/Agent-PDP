# Architecture

Agent PDP is four pieces: the agent loop, the policy decision point inside that process, the MCP servers, and the operator console.

```mermaid
flowchart LR
  operator[Operator console]
  api[FastAPI]
  agent[Agent loop]
  pdp[Policy decision point]
  mcp[MCP connection manager]
  tools[MCP servers]
  audit[Hash-chained audit log]
  operator -->|HTTP and WebSocket| api
  api --> agent
  agent -->|proposed tool call| pdp
  pdp -->|allow| mcp
  pdp -->|decision| audit
  mcp --> tools
  tools -->|result| pdp
  pdp -->|result or deny| agent
```

## Agent loop

`AgentOrchestrator` asks Gemini for the next step with automatic function calling disabled. When the model returns a function call, the name is mapped from `server__tool` back to `server.tool` and handed to the gatekeeper. The model has no handle that can skip that step. The loop stops when the model returns text, or after eight tool rounds.

If the user message matches a high-severity injection pattern, the orchestrator returns a warning and does not call the model. That check runs only after a Gemini client exists, so a missing `GEMINI_API_KEY` is reported first.

## Policy decision point

`PolicyGatekeeper.handle_tool_call` is the only path from the agent to `MCPConnectionManager.call_tool`. It builds a `ToolCallIntent`, asks `PolicyEvaluator`, and then does one of three things:

1. Returns a JSON deny and does not call the tool.
2. Creates an approval and waits. Approved calls continue. Denied and expired calls return a deny.
3. Calls the tool, scans the result, and either returns it or a quarantine payload.

Rules reload from SQLite when the API writes them. The running evaluator swaps its rule list in place, so a toggle does not restart the process.

The rule language is in [policy.md](policy.md).

## MCP sessions

Each server connection lives in its own task. The Python MCP SDK enters and exits stdio and SSE cancel scopes in that task, and tool calls from request handlers use the live session. A stdio child inherits a small environment (`PATH`, `HOME`, and the platform equivalents). The parent environment is not copied, so a Gemini key in the backend is not visible to the tool.

Discovery is live. Names on the wire are `server.tool`. They are rewritten to `server__tool` only where the model API forbids a dot.

A server that fails three calls in a row is marked unhealthy and stops receiving work until `POST /api/mcp/servers/{name}/reconnect`.

On a normal local start, the seeded server is `infra` over stdio. Docker Compose also connects `infra-remote` over SSE.

## Audit log

Every decision, execution, tool error, and quarantined result is appended to a hash chain and written to SQLite. Each entry stores the previous hash and the SHA-256 of its canonical JSON. Secret-shaped fields are redacted before that hash is computed. `GET /api/audit` recomputes the chain and reports whether it still matches. Startup reloads the chain and logs an error when it does not.

## Operator console

The Next.js console is a client of the API. It lists rules, pending approvals, the audit chain, connected servers, and a dry-run form. When `NEXT_PUBLIC_API_TOKEN` is set, the console sends that value as a bearer token and on the websocket query string. A websocket on `/api/ws` pushes decisions and approvals, so a second view sees a hold without waiting for the chat request to finish.

The chat request stays open while an approval is pending. That is what lets the model continue with the tool result after a person approves. The hold ends at `APPROVAL_TTL_SECONDS` (five minutes by default) with a deny.

## Processes

| Process | Port | What it is |
| --- | --- | --- |
| `agent-backend` | 8000 | API, agent loop, policy, audit |
| `dashboard` | 3000 | Operator console |
| `custom-mcp-server` | stdio, or 8100 in SSE mode | Simulated tools |

The default model is `gemini-2.5-flash`, set by `GEMINI_MODEL` when you want a different one.
