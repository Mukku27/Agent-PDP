# Changelog

## 0.2.0 — 2026-12-11

Public tree of the guarded agent runtime, published as [Agent PDP](https://github.com/Mukku27/agent-PDP).

### Security

- `API_TOKEN` protects `/api` except `/api/health`, and the websocket. An empty token remains the local default.
- Registering a stdio MCP server is rejected unless `ALLOW_STDIO_REGISTRATION=true`. SSE URLs must be `http` or `https` and cannot target link-local or metadata hosts.
- Audit payloads are redacted before they are hashed. The chain is stored in SQLite and restored on startup.
- Stdio tool processes do not inherit the parent environment.

### Changed

- The operator console is split into section panels, reports when the API is unreachable, and shows when a chat is held for approval. `NEXT_PUBLIC_API_TOKEN` is sent with API and websocket requests. The example websocket URL is `/api/ws`.
- The MCP client and the simulated server run on MCP Python SDK 2.x. Each session is owned by a single task.
- Approval decisions wait for a person. A deny or an expiry does not call the tool.
- Unmatched tool calls are denied unless `POLICY_DEFAULT_EFFECT=allow`.
- Seeded policy allows database reads and staging deploys, blocks deletes and secret reads, and holds production deploys and outbound email.
- High-severity user input is not forwarded to the model.
- The console, API title, and system prompt use the name Agent PDP.

### Fixed

- `fly.toml` is valid TOML. The Fly and Compose database URL is an absolute path on the `/app/data` volume.

## 0.1.0

- Guarded agent runtime with an out-of-band policy decision point, MCP tool discovery, a hash-chained audit log, and an operator console.
