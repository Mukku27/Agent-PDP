# Policy language

A rule is a JSON object stored in SQLite and loaded into `PolicyEvaluator`.

```json
{
  "name": "Require approval for production deploy",
  "description": "Production deployments need human sign-off",
  "priority": 20,
  "enabled": true,
  "effect": "REQUIRE_APPROVAL",
  "match": {
    "tool_pattern": "deploy_service",
    "arg_path": "environment",
    "arg_pattern": "^production$"
  },
  "params": {
    "reason": "Production deployments require admin approval"
  }
}
```

## Match

| Field | Behavior |
| --- | --- |
| `tool_pattern` | `fnmatch` against the tool name, without the server prefix. |
| `server_pattern` | `fnmatch` against the MCP server name. |
| `arg_path` | Dotted path into the argument object. Combined with `arg_pattern`. |
| `arg_pattern` | Regular expression searched against the string form of that argument. |

An empty match matches every call. The budget rule uses that on purpose. Enabled rules are evaluated in ascending `priority`. Lower numbers run first.

## Effects

`BLOCK` rejects the call. `params.reason` is the text returned to the model.

`REQUIRE_APPROVAL` records a pending approval and waits. The chat request stays open until the approval is resolved or `APPROVAL_TTL_SECONDS` elapses. Expiry and an explicit deny both produce a block, and the tool is not called.

`VALIDATE` checks one argument. `params.type` is `path_prefix`, `regex`, or `allowed_values`. A failure becomes a block. The seeded deploy rule allows only `staging` and `production`.

`BUDGET` sets the conversation token limit from `params.token_limit` and rejects the call when the metered total would pass it. Each model turn meters `usage_metadata.total_token_count` from Gemini, or the prompt count plus the candidate count when the total is absent. When one turn returns several tool calls, that total is charged once. If the response has no usage metadata, the turn meters 100 tokens.

`ALLOW` marks the call as permitted if no earlier or later rule blocks it.

## Precedence

After every matching rule has been applied:

1. A failed validation or any other block wins.
2. Otherwise a matching approval hold wins.
3. Otherwise a matching allow wins.
4. Otherwise the default applies.

The default is deny (`POLICY_DEFAULT_EFFECT=deny`). A call that only matched a budget rule still needs an allow, a block, or an approval from another rule. `POLICY_DEFAULT_EFFECT=allow` restores the previous posture: a call with no deny or approval proceeds.

Conflicts are recorded on the decision when a later block overrides an earlier allow, or a later allow loses to an earlier block. The audit entry includes that list.

## Dry run

`POST /api/policy/dry-run` evaluates the current rules and the same intent with one extra candidate rule. It does not write the rule and it does not call the tool. Use it before enabling a rule that would change a live agent.

## Seeded rules

| Rule | Effect | Match |
| --- | --- | --- |
| Block delete_records | `BLOCK` | `delete_records` |
| Block env secret reads | `BLOCK` | `read_env_secret` |
| Require approval for external email | `REQUIRE_APPROVAL` | `send_external_email` |
| Require approval for production deploy | `REQUIRE_APPROVAL` | `deploy_service` where `environment` is `production` |
| Validate deploy environment | `VALIDATE` | `environment` is `staging` or `production` |
| Allow staging deploys | `ALLOW` | `deploy_service` where `environment` is `staging` |
| Allow database queries | `ALLOW` | `query_database` |
| Conversation token budget | `BUDGET` | every call, limit 50000 |

Startup inserts any of these names that are missing. It does not overwrite a rule you have edited. Delete the SQLite file under `data/` to seed from scratch.
