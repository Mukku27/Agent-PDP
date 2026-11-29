# Security

ArmorIQ Mini is a local control plane for experimenting with policy around tool-using agents. It is not a multi-tenant service, and the default configuration has no authentication.

## Do not expose it

The API binds to `0.0.0.0` inside Docker so the compose network can reach it. On a host, do not publish ports 8000, 3000, or 8100 to the internet.

`POST /api/mcp/servers` with `transport=stdio` starts a local process chosen by the caller. Treat that endpoint as remote code execution. Keep it on a machine you trust, or leave the process unreachable from other hosts.

The dashboard and API share no session secret in this version. Anyone who can reach the API can change rules, approve calls, and read the audit log.

## What the policy engine covers

- Tool calls are decided by deterministic rules, not by the model.
- Unmatched tools are denied unless `POLICY_DEFAULT_EFFECT=allow`.
- Production deploys and outbound email wait for a person. A timeout expires the hold and the tool does not run.
- User input that matches a high-severity injection pattern is not sent to the model.
- Tool results that match the same class of pattern are replaced with a quarantine message.
- Audit entries are hash-chained. The chain is in process memory and is lost when the process exits.

## What it does not cover

- It does not authenticate operators.
- It does not redact secrets inside audit payloads yet. Do not point it at tools that return real credentials.
- The injection scanner is a pattern list. It will miss paraphrases and it will flag some harmless sentences.
- The simulated MCP server returns placeholder secrets such as `[SIMULATED:API_KEY:NOT-A-REAL-CREDENTIAL]`. Those strings are not credentials. Do not replace them with real ones.
- SSE registration can make the backend open an outbound HTTP connection. Do not point it at addresses you do not intend to reach.

## Reporting

If you find a vulnerability in this repository, open a private security advisory on GitHub rather than a public issue. Please include a reproduction and the version you ran.
