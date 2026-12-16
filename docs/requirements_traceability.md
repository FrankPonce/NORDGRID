# Requirements traceability (R0/R1)

Status key: **done** = implemented and tested · **partial** = implemented with stated gaps · **open** = not started.

| Req | Summary | Status | Implementation | Evidence |
|---|---|---|---|---|
| PR-01 | Playable sample house, profile/CSV, tariff, battery, validation | done | `domain/models.py`, `services/home.py` (`validate_profile`, `import_consumption_csv`), `apps/web` Setup | `test_invalid_profile`, `test_csv_import_and_use` |
| PR-02 | No battery vs rule-based vs constrained optimum, honest negatives | done | `domain/optimiser.py`, `policies.py`, `checker.py`, `services/home.optimise/backtest` | `test_optimiser.py` (incl. property test), `test_backtest_carries_soc_and_ranks` |
| PR-03 | Investment: capex, NPV, payback, sensitivity, no false payback | done | `services/home.compare_investments` (sampled_days_v1 sync; full_year_v1 as job), `services/jobs.py` | `test_investment_negative_case_reports_no_payback`, `test_full_year_job_progress_cancel_and_ownership`, e2e investment test. Gap: financing scenarios |
| PR-04 | 3D home, clickable assets, solver-driven flows + SOC, scrubber, play, reset, 2D | done | `apps/web/src/scene/HouseScene.tsx`, `components/Chrome.tsx`, `TwoD.tsx` | `test_scene_contract`; Playwright `apps/web/e2e/home.spec.ts` (keyboard slider, 2D table, reduced motion, phone). Gap: FPS not yet measured on named devices |
| PR-05 | Live/Forecast/Simulate distinguish data status | partial | Envelope `data_status`, mode bar (Live/Forecast disabled with reasons) | Forecast-driven schedules wait for B01 evidence |
| PR-06 | MCP + REST: prices, validate, optimise, backtest, invest, explain, scene ops | done | `api/app.py`, `mcp/server.py` (13 tools, 2 resources) | `test_ui_rest_mcp_parity`, `examples/mcp_client.py` |
| PR-07 | Bounded anonymous compute, scoped private access, write guards | done (local) | `services/auth.py`, `services/profiles.py`, ownership checks in home/scene/jobs; ADR-0006 | `tests/test_access.py` (scopes, cross-tenant denial, confirmation + expiry + replay, idempotency). Gap: OAuth provider for remote MCP/HTTP |
| PR-08 | Provenance, freshness, units, warnings, typed errors, no fabricated prices | done | `services/common.py`, source registry, STALE_DATA/UNAVAILABLE on gaps | `test_missing_prices_are_not_imputed`, `test_rest_error_envelope` |
| T11 | Agent demo + accessible browser tests | done | `examples/mcp_client.py`, `apps/web/e2e/` (CI job `e2e`) | 8 Playwright tests in Edge |
| P0 brief | Continuous real-world evaluation engine | partial | `eval/` + worker; B01 live; immutable hash-chained ledger | `test_eval.py`; 173,313 backtest predictions scored. Fingrid key now configured: consumption, wind, imbalance price archived since 2025-01-01; forecasts collected live as vintages. Gap: B02–B06 models, LightGBM/CfC challengers, pinball/coverage |
| PR-09 (T12/T13/T16) | Market data, zonal dispatch, validation | partial | `domain/market.py` (zonal LP, duals, hydro budgets), `domain/fi_market.py` (FI + SE1/SE3/EE/NO4 reconstruction), `research/fi_reconstruction.py`; ADR-0007 | `tests/test_market.py` (8 hand-computed fixtures + synthetic end-to-end); 696-day reconstruction v1: MAE 17.75 vs 19.93 (FI=SE1). v2 calibrated on 2025, locked 2026 test: MAE 14.99 vs v1 17.52 (CI [-3.95,-1.38]) vs FI=SE1 16.72 (CI [-5.0,+1.3]); decoupling share 49.8% vs actual 51.3%. Gap: ex-ante forecast stage, market map scene (T14), briefings (T15) |
| PR-10–12 | Briefings/share, Basic, community | open | — | Roadmap R2–R4 |
