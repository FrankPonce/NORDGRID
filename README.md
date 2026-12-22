# NORDGRID

**Live demo, on made-up data: https://nordgrid-chi.vercel.app** (the research lab page shows real results).

**Understand energy. Simulate decisions.** An interactive laboratory for the Nordic power system. Explore a day on the
Finnish market, change the wind, nuclear or demand, and follow the effect down to one house's bill; optimise a home
battery, check whether it ever pays back, plan appliances in a home without one, share equipment in a small community, and
see how well the forecasts have really done. People, the REST API and MCP agents all call the same services and get
the same numbers.

Status: working research prototype. What we found, including what failed: [docs/results.md](docs/results.md). Changes:
[CHANGELOG](CHANGELOG.md). Advisory only; no device control.
Household load and solar are **synthetic** unless you upload a CSV, so every saving shown is a simulation.

## Run it

```powershell
uv sync
uv run nordgrid-worker backfill --since 2023-01-01   # archive FI day-ahead prices (~3 min)
uv run nordgrid-api                                  # http://127.0.0.1:8000/docs
cd apps/web; npm install; npm run dev                # http://localhost:5173
```

Agents: `uv run nordgrid-mcp` (stdio) or `uv run nordgrid-mcp --http`. A headless example that compares two
battery sizes without a browser: `uv run python examples/mcp_client.py 2026-12-15`.

Python, without MCP:

```python
from nordgrid.sdk import Client
print(Client("http://127.0.0.1:8000").compare_scenarios([{"label": "Calm", "wind_scale": 0.25}], day="2026-12-10"))
```

Claude Desktop / Claude Code MCP config:

```json
{ "mcpServers": { "nordgrid": { "command": "uv", "args": ["run", "--project", "D:/Repos/NORGRID", "nordgrid-mcp"] } } }
```

## Access, jobs and browser tests

* Anonymous callers get public data and rate-limited synthetic compute. Private profiles and writes need a token:
  `uv run nordgrid-admin token-create --tenant my-installer` (printed once; only its hash is stored), then send
  `Authorization: Bearer <token>`. Saving a profile is preview -> confirm (+ `Idempotency-Key`).
* Full-year investment replay runs as a job: `POST /v1/jobs/investments`, poll `GET /v1/jobs/{id}`.
* Browser tests (Edge on Windows, Chromium in CI): `cd apps/web; npm run test:e2e`.
* Secrets such as `FINGRID_API_KEY` and `ENTSOE_TOKEN` are read from the git-ignored `.env` at the repo root.

## Continuous evaluation (runs without Claude or any LLM)

`nordgrid-worker tick` ingests prices and weather vintages, commits tomorrow's price forecasts before gate closure,
scores everything whose actual price is published, and writes `reports/daily/<date>.md`. Schedule it every 15 min:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install_worker_task.ps1
```

or `docker compose up -d worker`. Set `ENTSOE_TOKEN` and `FINGRID_API_KEY` to enable those sources.

## Layout

| Path | Contents |
|---|---|
| `src/nordgrid/domain` | Profile models, tariff ledger, MILP optimiser, independent constraint checker, baseline policies, synthetic generators |
| `src/nordgrid/data` | SQLite store (point-in-time, revisions, raw payload archive), source adapters |
| `src/nordgrid/services` | The only business-logic layer: envelope, typed errors, market/home/scene services |
| `src/nordgrid/api`, `src/nordgrid/mcp` | Thin REST and MCP adapters |
| `src/nordgrid/eval` | Benchmark models, immutable prediction ledger, scoring, worker |
| `apps/web` | React + React Three Fiber diorama, timeline, inspector, 2D view, scenario comparison, everyday, community, investment and research lab pages; English and Finnish |
| `src/nordgrid/sdk` | Small Python client for the REST API |
| `research/` | Experiments and their result files; every number on the lab page comes from here |
| `docs/` | Results, model cards, spec package, ADRs, data-source audit, traceability, methodology |

## Tests

`uv run pytest` — access control (scopes, tenant isolation, confirmation, idempotency, jobs), solver fixtures (hand-computed arbitrage, negative prices, reserve, terminal rule, wear,
infeasibility), a property test that the MILP is never beaten by any baseline and never violates a constraint,
DST days (92/100 intervals), CSV import, investment no-payback case, scene revision conflicts, UI/REST/MCP parity,
point-in-time leakage, prediction immutability and hash chain.

## Data and licences

See [docs/data_sources.md](docs/data_sources.md). The keyless price source used today (Energy-Charts) is licensed
for private/internal use only, so **a public deployment with real prices is blocked** until ENTSO-E terms or a
Nord Pool licence are cleared. Fingrid- and Open-Meteo-related conventions are reused with attribution from the
MIT-licensed TaseHinta project (Team EDISS #1, Since AI 2026).
