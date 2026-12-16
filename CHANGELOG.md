# Changelog

## 0.2.0 — 2026-12-16 — R1 gaps closed

### Fixed
- **Root cause of intermittent freezes**: HiGHS's native thread pool blocked Python thread creation on Windows
  (test suite hung in ~1 of 2 runs; consistent with the earlier API stall). Solver now uses `highspy` with
  `threads=1`: 8/8 clean runs, solves 2x faster, identical results (ADR-0006).
- Investment runs now store the list of skipped days (it was added only to the response).
- Jobs run in the submitter's context, so their results stay owned by the submitter.

### Added
- Fingrid ingestion live with verified dataset IDs/units/licence; settled series backfilled from 2025-01-01.
- Full-year investment replay as a cancellable background job, with UI progress.
- Access control: bearer tokens (hash-only), scopes, tenant isolation, guarded idempotent profile writes, audit log,
  `nordgrid-admin` CLI.
- Playwright browser tests (8) in Edge/Chromium, `?day=` deep links, API logs to a rotating file.
- Tests: 33 Python (incl. access + concurrency) + 8 browser.

## 0.1.0 — 2026-12-16 — R0 + R1 vertical slice

### Added
- Data: SQLite point-in-time store with revisions, raw payload archive (gzip + SHA-256), source licence registry.
  Energy-Charts FI day-ahead prices archived 2023-01-01 → 2026-12-17 (no gaps); Open-Meteo vintages hourly.
  ENTSO-E A44 parser and Fingrid adapter ready, blocked on credentials.
- Continuous evaluation: B01 FI day-ahead price benchmark; immutable, hash-chained prediction ledger; prospective
  issuance before gate closure; chronological backtest; scoring; daily reports; worker CLI + Windows scheduler +
  compose service.
- Domain: tariff ledger, battery MILP (HiGHS), independent checker, four baselines, synthetic load/solar, CSV import,
  rolling backtest, investment comparison (NPV, payback, break-even, sensitivity), deterministic explanations.
- Agent gateway: REST `/v1` with canonical envelope and typed errors; MCP server with 13 tools and 2 resources;
  headless example client.
- Web: React Three Fiber diorama with solver-driven flows and battery fill, timeline/price ribbon, inspector,
  accessible 2D table view, "Should I buy a battery?" sheet, forecast benchmark Lab.

### Measured (not targets)
- 96-interval household MILP: ~0.12 s on the development laptop.
- B01 backtest, 1,081 delivery days 2024-01-01 → 2026-12-17 (57,771 scored intervals per model), MAE €/MWh:
  naive_1d 36.66, mean_7d 37.19, naive_7d 46.99. Prospective track started 2026-12-16; no live scores yet.
- Tests: 27 passing (`uv run pytest`).

### Fixed during the milestone
- Scoring query was O(n²) (range scan per prediction); now index-ordered `LIMIT 1` (173k rows in ~14 s).
- API readers no longer take the SQLite write lock at start-up; long jobs commit in batches.
- Energy-Charts 429s during backfill: incomplete chunks are re-fetched at 6 s spacing.
