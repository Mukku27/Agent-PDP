# Changelog

## Unreleased

### Fixed

- `fly.toml` parses again. The simulated MCP server passes SSE host and port through the MCP SDK 2.x run API.
- Path prefix checks normalize `..` and require a directory boundary. Rule writes reject an unknown effect, a broken regular expression, a non-positive budget, and incomplete VALIDATE parameters.
- MCP disconnect and reconnect take the connection lock. SSE registration rejects IPv4-mapped metadata addresses.
- Prior assistant text is sent back to the model, including older rows stored as event JSON. Tool-call budgets use Gemini usage metadata for the turn and charge that total once.
- The dry-run form edits the tool pattern. Rules can be deleted and can set priority and argument match fields. MCP servers can be reconnected from the console.

### Security

- `API_TOKEN` protects `/api` (except `/api/health`) and the websocket. An empty token remains the local default.
- Registering a stdio MCP server is rejected unless `ALLOW_STDIO_REGISTRATION=true`. SSE URLs must be `http` or `https` and cannot target link-local or metadata hosts.
- Audit payloads are redacted before they are hashed. The chain is stored in SQLite and restored on startup.

### Changed

- The operator console is split into section panels, reports when the API is unreachable, and shows when a chat is held for approval. `NEXT_PUBLIC_API_TOKEN` is sent with API and websocket requests. The example websocket URL is `/api/ws`.
- The MCP client and the simulated server run on MCP Python SDK 2.x. Sessions are owned by a single task, and stdio tool processes no longer inherit the parent environment.
- Approval decisions wait for a person. A deny or an expiry does not call the tool.
- Unmatched tool calls are denied unless `POLICY_DEFAULT_EFFECT=allow`.
- Seeded policy allows database reads and staging deploys, blocks deletes and secret reads, and holds production deploys and outbound email.
- High-severity user input is not forwarded to the model.

## 0.1.0

- Guarded agent runtime with an out-of-band policy decision point, MCP tool discovery, a hash-chained audit log, and an operator console.
