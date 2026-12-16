# ADR-0004 — Continuous real-world evaluation engine (P0 infrastructure)

Status: accepted (2026-12-16) · Source: product-owner brief of 2026-12-16 · Research spec §§02, 04

## Decision
* A scheduled, LLM-free Python worker (`nordgrid-worker tick`, every ~15 min) ingests prices and weather
  vintages, commits forecasts, scores outstanding predictions and writes daily reports to `reports/daily/`.
* **B01 FI day-ahead price** is live. Prospective forecasts for delivery day D+1 are issued between 08:00 and
  11:45 Europe/Brussels on D and must precede **gate closure (12:00 CET)** — stricter than "before publication".
  If the worker misses the window, a `missed_origins` row is recorded; nothing is back-filled into that track.
* Two tracks that are never merged: `prospective` (real time) and `backtest` (chronological replay with origin
  D-1 10:00 CET and point-in-time inputs `published_at <= origin`).
* Publication time for backfilled prices is rule-based (13:00 CET on D-1, `published_at_basis='auction_rule'`);
  data seen earlier than the rule uses first-seen time. Leakage guard asserts no target-day values in model input.
* Registered models are honest baselines only: `naive_1d`, `naive_7d`, `mean_7d`. LightGBM, fundamental, CfC and
  hybrid models are registered only when implemented; challengers get new `(model, version)` keys and never
  overwrite history.
* B02–B04 are blocked on a Fingrid API key; B05/B06 are planned.

## Reuse from TaseHinta
Conventions adopted (with attribution) from the TaseHinta project (MIT, Team EDISS #1, Since AI 2026,
github.com/Rdog69/turku-energy-since-ai, branch `brainstorming-frank`): Fingrid real-time dataset IDs, pagination
and Retry-After handling, the conservative 30-min availability delay for 3-minute series, and the
"first usable origin" principle. No TaseHinta competition data, Nord Pool/Elering prices or model weights are used.
Open-Meteo **Single Runs** vintages (TaseHinta's approach) are the planned replacement for retrieval-time vintages.
