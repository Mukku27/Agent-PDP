# Changelog

## Unreleased

### Changed

- The MCP client and the simulated server run on MCP Python SDK 2.x. Sessions are owned by a single task, and stdio tool processes no longer inherit the parent environment.
- Approval decisions wait for a person. A deny or an expiry does not call the tool.
- Unmatched tool calls are denied unless `POLICY_DEFAULT_EFFECT=allow`.
- Seeded policy allows database reads and staging deploys, blocks deletes and secret reads, and holds production deploys and outbound email.
- High-severity user input is not forwarded to the model.

## 0.1.0

- Guarded agent runtime with an out-of-band policy decision point, MCP tool discovery, a hash-chained audit log, and an operator console.
