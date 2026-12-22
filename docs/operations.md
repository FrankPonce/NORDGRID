# Running and operating NORDGRID

## With real data

```powershell
uv sync
uv run nordgrid-worker backfill --since 2023-01-01   # archive FI day-ahead prices (~3 min)
uv run nordgrid-api                                  # http://127.0.0.1:8000/docs
cd apps/web; npm install; npm run dev                # http://localhost:5173
```

Secrets such as `FINGRID_API_KEY` and `ENTSOE_TOKEN` are read from the git-ignored `.env` at the repository root.
The keyless price source is licensed for private use only: do not publish real prices ([data sources](data_sources.md)).

## Continuous evaluation

`nordgrid-worker tick` ingests prices and weather vintages, commits tomorrow's price forecasts before gate closure, scores
everything whose actual price is published, and writes `reports/daily/<date>.md`. It needs no language model. Schedule it
every 15 minutes:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install_worker_task.ps1
```

or `docker compose up -d worker`.

## Access and jobs

* Anonymous callers get public data and rate-limited synthetic compute. Private profiles and writes need a token:
  `uv run nordgrid-admin token-create --tenant my-installer` (printed once; only its hash is stored), then send
  `Authorization: Bearer <token>`. Saving a profile is preview, then confirm, with an `Idempotency-Key`.
* Full-year investment replay runs as a job: `POST /v1/jobs/investments`, then poll `GET /v1/jobs/{id}`.

## Tests

* `uv run pytest`: access control, solver fixtures worked out by hand, a property test that the optimiser is never beaten by a
  baseline and never breaks a constraint, days with 92 and 100 quarter-hours, CSV import, UI/REST/MCP parity, point-in-time
  leakage, and forecasts that cannot be altered afterwards.
* `cd apps/web; npm run test:e2e`: browser tests (Edge on Windows, Chromium in CI), including accessibility scans.
  `PW_SOFTWARE=1` runs them without a graphics card, as CI does.
