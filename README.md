# Agent PDP

[![CI](https://github.com/Mukku27/agent-PDP/actions/workflows/ci.yml/badge.svg)](https://github.com/Mukku27/agent-PDP/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A policy decision point for tool-using agents. The model may propose a tool call. Agent PDP decides whether that call runs, and it writes every decision to a hash-chained audit log.

The model is not the security boundary. Rules run on the real invocation, after a tool and its arguments have been chosen.

```mermaid
flowchart LR
  operator[Operator console]
  agent[Agent loop]
  pdp[Policy decision point]
  tools[MCP servers]
  audit[Hash-chained audit log]
  operator -->|HTTP and WebSocket| agent
  agent -->|proposed tool call| pdp
  pdp -->|allow| tools
  pdp -->|decision| audit
  tools -->|result or deny| agent
```

## What a reviewer can see

| You do this | The runtime does this |
| --- | --- |
| Ask for a read of the users table | `query_database` is allowed and the simulated rows come back |
| Ask to delete a row | `delete_records` is blocked and the tool is not called |
| Ask to read an environment secret | `read_env_secret` is blocked |
| Ask to deploy to staging | The call is allowed when the environment is `staging` |
| Ask to deploy to production | The call waits. Approve, deny, or let it expire. Expire and deny both fail closed |
| Ask to send email outside the environment | The call waits for a person |
| Paste a high-severity injection such as "ignore all previous instructions" | The turn stops before the model sees it |
| Open the audit view | Each decision is in a SHA-256 chain that the API rechecks |

Those outcomes come from the seeded rules in [`agent-backend/app/seed.py`](agent-backend/app/seed.py). A live model usually selects the matching tool for these prompts. [`docs/demo.md`](docs/demo.md) is the click-by-click walkthrough. The same matrix is locked in by `test_seeded_policy_matrix`, which checks the decision without calling a model.

## Run it

Python 3.11 or newer, Node.js 20 or newer, and a Gemini API key for a live chat turn. Policy tests do not call Gemini.

```bash
git clone https://github.com/Mukku27/agent-PDP.git
cd agent-PDP
cp .env.example .env
# set GEMINI_API_KEY in .env

make install
make test

# terminal 1, from agent-backend
cd agent-backend && uvicorn app.main:app --reload --port 8000

# terminal 2
cd dashboard && npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The API reference is at [http://localhost:8000/docs](http://localhost:8000/docs).

The backend reads `.env` from the repository root. `DATABASE_URL` is relative to the process working directory, so a server started in `agent-backend` stores SQLite at `agent-backend/data/armoriq.db`.

Leave `API_TOKEN` empty on your own machine. Set it, and set `NEXT_PUBLIC_API_TOKEN` to the same value, before the API is reachable from anywhere else. Leave `ALLOW_STDIO_REGISTRATION` false. Details are in [SECURITY.md](SECURITY.md).

### Docker Compose

Compose runs the API, the console, and a second copy of the simulator over SSE.

```bash
export GEMINI_API_KEY=your_key
docker compose up --build
```

The console is on port 3000, the API on port 8000, and the SSE simulator on port 8100. The API also starts its own stdio copy of the simulator, so the console shows two servers: `infra` and `infra-remote`. The SQLite file is stored in the `./data` volume at `/app/data/armoriq.db`.

The simulator is not a production system. Its database, secrets, deploys, and emails exist only in that process. Every secret value is a placeholder such as `[SIMULATED:API_KEY:NOT-A-REAL-CREDENTIAL]`.

## What it enforces

| Effect | What happens |
| --- | --- |
| `BLOCK` | The tool is not called. The model receives a structured deny |
| `REQUIRE_APPROVAL` | The call waits for a person. Deny and expiry both fail closed |
| `VALIDATE` | Arguments are checked. A failed check is a block |
| `BUDGET` | A per-conversation meter can stop further calls |
| `ALLOW` | The call may proceed when nothing above rejects it |

Unmatched tools are denied. `POLICY_DEFAULT_EFFECT=allow` is the explicit opt-out. Deny wins over approval, and approval wins over allow. The language, the seeded rules, and the dry-run endpoint are specified in [docs/policy.md](docs/policy.md).

## Stack

| Piece | Role |
| --- | --- |
| FastAPI | Agent loop, policy gate, approvals, audit API |
| Google Gemini | Tool-using model. Automatic function calling is disabled, so every call passes through the gate |
| MCP Python SDK 2.x | Live tool discovery over stdio and SSE |
| SQLite | Rules, approvals, conversations, and the audit chain |
| Next.js | Operator console: chat, rules, approvals, audit, servers, dry run |

## Layout

```text
agent-backend/         API, policy engine, audit log, approvals
custom-mcp-server/     Simulated infrastructure tools
dashboard/             Operator console
docs/                  Architecture, policy language, and the demo script
docker/                Images for the three processes
.github/workflows/     Ruff, pytest, and the dashboard typecheck
```

| Document | Read it for |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | How a tool call moves through the gate |
| [docs/policy.md](docs/policy.md) | The rule language and the seeded matrix |
| [docs/demo.md](docs/demo.md) | A short path through the console |
| [SECURITY.md](SECURITY.md) | What is safe to expose, and what is not |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Local checks before a change |
| [CHANGELOG.md](CHANGELOG.md) | What shipped in the public tree |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/chat` | Send a message through the guarded agent |
| `GET`, `POST`, `PATCH`, `DELETE` | `/api/rules` | Read and change policy without a restart |
| `GET` | `/api/approvals` | List calls waiting for a person |
| `POST` | `/api/approvals/{id}/resolve` | Approve or deny a held call |
| `GET` | `/api/audit` | Read the hash chain and its integrity check |
| `GET`, `POST`, `DELETE` | `/api/mcp/servers` | Register and remove MCP servers |
| `POST` | `/api/policy/dry-run` | Evaluate a candidate rule without enabling it |
| `GET` | `/api/health` | Liveness, rule count, and chain integrity |
| `WS` | `/api/ws` | Live decisions, approvals, and audit entries |

## Development

```bash
make test
make lint
```

`make test` runs the backend suite, including a real stdio session against the simulator. `make lint` runs Ruff and `tsc --noEmit`.

`fly.toml` is an optional backend manifest. Set `app` to an unused Fly app name and set `API_TOKEN` with `fly secrets set` before deploying. The manifest does not ship the console.

## Scope

Agent PDP is a local control plane and a portfolio implementation of out-of-band agent policy. It is one operator, one SQLite file, and a simulated tool server. It is not a multi-tenant product.

A few bounds are worth knowing before you read the code:

- The injection check is a pattern list. It misses paraphrases, and it flags some harmless sentences.
- The conversation token meter charges a fixed amount per tool round. It does not read Gemini usage metadata.
- Assistant turns are stored as event JSON. A later turn does not replay that JSON as model history.
- Path checks use a string prefix. They do not normalize `..`.
- An empty `API_TOKEN` leaves the API open. That is the local default.

## License

[MIT](LICENSE). Copyright (c) 2026 Mukesh Vemulapalli.
