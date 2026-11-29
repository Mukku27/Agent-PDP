# Contributing

## Setup

```bash
cp .env.example .env
make install
```

`GEMINI_API_KEY` is only required when you want a live model turn. The policy tests do not call Gemini.

## Checks

```bash
make test
make lint
```

`make test` runs the backend pytest suite, including the stdio integration test against `custom-mcp-server`. `make lint` runs Ruff on the Python trees and `tsc --noEmit` in the dashboard.

## Changing policy behavior

- Add a failing test in `agent-backend/tests` before changing the evaluator or the gatekeeper.
- Precedence is deny, then approval, then allow. A new effect has to say where it sits in that order.
- Seeded rules live in `agent-backend/app/seed.py`. Extend `test_seeded_policy_matrix` when you change them.
- An existing local database is not rewritten. Missing rule names are inserted on startup. Delete `data/` if you need a clean seed.

## Secrets

Do not commit `.env`, database files, or real credentials. The simulated MCP server must keep returning placeholders.
