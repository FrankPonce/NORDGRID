# Requirements traceability (R0/R1)

Status key: **done** = implemented and tested · **partial** = implemented with stated gaps · **open** = not started.

| Req | Summary | Status | Implementation | Evidence |
|---|---|---|---|---|
| PR-01 | Playable sample house, profile/CSV, tariff, battery, validation | done | `domain/models.py`, `services/home.py` (`validate_profile`, `import_consumption_csv`), `apps/web` Setup | `test_invalid_profile`, `test_csv_import_and_use` |
| PR-02 | No battery vs rule-based vs constrained optimum, honest negatives | done | `domain/optimiser.py`, `policies.py`, `checker.py`, `services/home.optimise/backtest` | `test_optimiser.py` (incl. property test), `test_backtest_carries_soc_and_ranks` |
| PR-03 | Investment: capex, NPV, payback, sensitivity, no false payback | partial | `services/home.compare_investments` (sampled_days_v1) | `test_investment_negative_case_reports_no_payback`. Gap: full-year async replay, financing/replacement scenarios |
| PR-04 | 3D home, clickable assets, solver-driven flows + SOC, scrubber, play, reset, 2D | done | `apps/web/src/scene/HouseScene.tsx`, `Timeline.tsx`, `TwoD.tsx` | `test_scene_contract` (renderer values == solver values); manual browser check 2026-12-16. Gap: FPS not yet measured on named devices |
| PR-05 | Live/Forecast/Simulate distinguish data status | partial | Envelope `data_status`, mode bar (Live/Forecast disabled with reasons) | Forecast-driven schedules wait for B01 evidence |
| PR-06 | MCP + REST: prices, validate, optimise, backtest, invest, explain, scene ops | done | `api/app.py`, `mcp/server.py` (13 tools, 2 resources) | `test_ui_rest_mcp_parity`, `examples/mcp_client.py` |
| PR-07 | Bounded anonymous compute, scoped private access, write guards | partial | Per-client token bucket, horizon/backtest/option caps, revision checks | Gap: OAuth scopes, tenant isolation, idempotency keys (needed before remote/private access) |
| PR-08 | Provenance, freshness, units, warnings, typed errors, no fabricated prices | done | `services/common.py`, source registry, STALE_DATA/UNAVAILABLE on gaps | `test_missing_prices_are_not_imputed`, `test_rest_error_envelope` |
| P0 brief | Continuous real-world evaluation engine | partial | `eval/` + worker; B01 live; immutable hash-chained ledger | `test_eval.py`; 173,313 backtest predictions scored. Gap: B02–B06, LightGBM/CfC challengers, pinball/coverage |
| PR-09–12 | Market, briefings, Basic, community | open | — | Roadmap R2–R4 |
