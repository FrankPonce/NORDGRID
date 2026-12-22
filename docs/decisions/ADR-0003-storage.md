# ADR-0003 — SQLite (WAL) for observations, vintages, predictions and scenarios

Status: accepted (2026-12-16) · Requirements: TDD §02, user brief "continuous real-world evaluation"

## Context
The TDD suggests DuckDB/Parquet for analytics and SQLite for local profiles. The worker writes continuously
while the API and MCP server read. DuckDB allows only one process to open a database read-write, which would
block the API while the worker runs.

## Decision
* A single SQLite database in WAL mode (`data/nordgrid.sqlite`) holds sources, raw-payload index,
  observations (with revisions), forecast vintages, predictions, scores, scenarios, runs and scenes.
* Raw HTTP payloads are stored verbatim as gzip files under `data/raw/<source>/<date>/<sha>.json.gz`; every
  observation row references its payload SHA-256.
* Predictions are immutable: `BEFORE UPDATE/DELETE` triggers abort, and each row carries a hash chained to the
  previous row (`verify_chain`). The chain makes a change detectable; it does not stop someone with the file from rewriting all of it.
* Readers never take the write lock: schema migration and source registration only run when something is missing
  or changed. Long jobs commit in batches (bug found on 2026-12-16 when a 173k-row scoring transaction blocked the API).
* DuckDB/Parquet remains the analysis/export path (Power BI-compatible exports in R2).

## Consequences
Zero infrastructure; one file to back up. PostgreSQL is required before shared multi-user hosting (TDD §01).
