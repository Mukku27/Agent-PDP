# Security

ArmorIQ Mini is a local control plane for experimenting with policy around tool-using agents. It is not a multi-tenant service, and the default configuration has no authentication.

## Do not expose it without a token

The API binds to `0.0.0.0` inside Docker so the compose network can reach it. On a host, do not publish ports 8000, 3000, or 8100 to the internet until `API_TOKEN` is set.

When `API_TOKEN` is set, every `/api` route except `/api/health` requires `Authorization: Bearer <token>`. The websocket requires the same value in the `token` query parameter. An empty token leaves those routes open, which is the local default. That `?token=` value can appear in HTTP server and proxy access logs when `API_TOKEN` is enabled.

`POST /api/mcp/servers` with `transport=stdio` starts a local process chosen by the caller. That route is rejected unless `ALLOW_STDIO_REGISTRATION=true`. Leave the flag false unless you intend to start processes from the API. SSE URLs must be `http` or `https`, must not carry userinfo, and must not target link-local or metadata hosts.

## What the policy engine covers

- Tool calls are decided by deterministic rules, not by the model.
- Unmatched tools are denied unless `POLICY_DEFAULT_EFFECT=allow`.
- Production deploys and outbound email wait for a person. A timeout expires the hold and the tool does not run.
- User input that matches a high-severity injection pattern is not sent to the model.
- Tool results that match the same class of pattern are replaced with a quarantine message.
- Audit entries are hash-chained and stored in SQLite. The chain is restored on startup and checked before the process serves traffic.
- Secret-shaped keys and token-shaped strings are redacted before they are hashed, stored, or shown on an approval. The tool itself still receives the original arguments.

## What it does not cover

- An empty `API_TOKEN` does not authenticate operators. Set one before the port is reachable from another machine.
- Redaction is key- and pattern-based. It will miss a secret stored under a harmless field name.
- The injection scanner is a pattern list. It will miss paraphrases and it will flag some harmless sentences.
- The simulated MCP server returns placeholder secrets such as `[SIMULATED:API_KEY:NOT-A-REAL-CREDENTIAL]`. Those strings are not credentials. Do not replace them with real ones.
- SSE registration can make the backend open an outbound HTTP connection to a public or private host you name. Do not point it at addresses you do not intend to reach.

## Reporting

If you find a vulnerability in this repository, open a private security advisory on GitHub rather than a public issue. Please include a reproduction and the version you ran.
