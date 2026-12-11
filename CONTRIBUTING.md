# Contributing

Thanks for looking at the code. The useful changes are the ones that keep the policy decision point deterministic and the simulator free of real credentials.

## Setup

```bash
cp .env.example .env
make install
```

`GEMINI_API_KEY` is only required for a live model turn. The policy tests do not call Gemini.

## Checks

```bash
make test
make lint
```

`make test` runs the backend pytest suite, including the stdio integration test against `custom-mcp-server`. `make lint` runs Ruff on the Python trees and `tsc --noEmit` in the dashboard. GitHub Actions runs the same checks.

## Changing policy behavior

- Add a failing test in `agent-backend/tests` before changing the evaluator or the gatekeeper.
- Precedence is deny, then approval, then allow. A new effect has to say where it sits in that order.
- Seeded rules live in `agent-backend/app/seed.py`. Extend `test_seeded_policy_matrix` when you change them.
- An existing local database is not rewritten. Missing rule names are inserted on startup. Delete `agent-backend/data/` if you need a clean seed.
- Update [docs/policy.md](docs/policy.md) and [docs/demo.md](docs/demo.md) when a seeded outcome changes. The README table should stay in agreement with the test.

## Secrets

Do not commit `.env`, database files, or real credentials. The simulated MCP server must keep returning placeholders.

## Security reports

Use a private GitHub advisory, described in [SECURITY.md](SECURITY.md). Do not file a public issue for a vulnerability.
