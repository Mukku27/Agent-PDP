# ArmorIQ Mini

A guarded agent runtime for tool-using models. The model can propose a tool call. A policy decision point outside the model decides whether that call runs, and every decision is written to a hash-chained audit log.

The model is not the security boundary. Guardrails run on the actual tool invocation, after the model has chosen a tool and arguments.

```text
Operator  ->  Agent loop (Gemini)  ->  Policy decision point  ->  MCP servers
                      ^                        |
                      |                        v
              Dashboard (Next.js)  <── WebSocket ──  Hash-chained audit log
```

## What it enforces

| Effect | What happens |
| --- | --- |
| `BLOCK` | The tool is not called. The model receives a structured deny. |
| `REQUIRE_APPROVAL` | The call waits for a person. Deny and expiry both fail closed. |
| `VALIDATE` | Arguments are checked. A failed check is a block. |
| `BUDGET` | A per-conversation token meter can stop further calls. |
| `ALLOW` | The call may proceed when nothing above rejects it. |

Unmatched tool calls are denied. Set `POLICY_DEFAULT_EFFECT=allow` only when you want the opposite. Deny wins over approval, and approval wins over allow. The seeded rules allow database reads and staging deploys, block deletes and secret reads, and hold production deploys and outbound email for a person.

High-severity prompt injection in the user message stops the turn before the model sees it. The same check quarantines tool results so a tool cannot hand the model a new set of instructions.

## Run it locally

Python 3.11+, Node.js 20+, and a Gemini API key.

```bash
cp .env.example .env
# set GEMINI_API_KEY

make install
make test

# terminal 1
cd agent-backend && uvicorn app.main:app --reload --port 8000

# terminal 2
cd dashboard && npm run dev
```

Open http://localhost:3000. The API reference is at http://localhost:8000/docs.

Leave `API_TOKEN` empty on your own machine. Set it before the API is reachable from anywhere else, and set `NEXT_PUBLIC_API_TOKEN` to the same value so the console can send it. `ALLOW_STDIO_REGISTRATION` stays false unless you intend the API to start local processes. See [SECURITY.md](SECURITY.md).

Docker Compose runs the backend, the dashboard, and the simulated MCP server:

```bash
export GEMINI_API_KEY=your_key
docker compose up --build
```

The simulated server is not a production system. Its database, secrets, deploys, and emails exist only in that process, and every secret value is a placeholder.

## Layout

```text
agent-backend/         FastAPI agent, policy engine, audit log, approvals
custom-mcp-server/     Simulated infrastructure tools exposed over MCP
dashboard/             Operator console
docker/                Images for the three processes
```

More detail lives in [docs/architecture.md](docs/architecture.md) and [docs/policy.md](docs/policy.md). Read [SECURITY.md](SECURITY.md) before exposing any port beyond your machine.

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

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
