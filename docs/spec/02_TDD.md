# NORDGRID — Technical design document

Version 1.0 | 16 December 2026 | Companion to Master Specification v3.0

Status: proposed implementation requirements; not implemented or independently validated.

## 01. Architecture and decisions

Master v3 §§02–08, 11; implements PR-01–12. Proposed monorepo: apps/web (React/TypeScript PWA), services/api (FastAPI), packages/domain (Python models/solver), packages/contracts (JSON Schema/OpenAPI), adapters/mcp, sdk/python, data/pipelines, research, tests, assets. UI, MCP and REST call identical domain services. React Three Fiber/Drei for Home; MapLibre/deck.gl candidate for Market. DuckDB/Parquet analytics; SQLite local profiles, PostgreSQL before shared multi-user hosting. No LLM in critical solver path. Separate training from inference.

## 02. Data model and ingestion

Entities: source(id, licence, terms_checked_at); observation(zone, metric, interval_start_utc, interval_end_utc, value, unit, published_at, ingested_at, source_id, revision); forecast(issue_at, target interval, quantiles, model_version); profile(owner_id, revision, tariff_id, assets, timezone); scenario(profile_snapshot, assumptions, revision); run(scenario_revision, data_version, solver_version, status); schedule_interval(run_id, start/end, flows, SOC, cost); scene(run_id, revision, mode, asset_layout, selected_interval); alert(owner, predicate, delivery, consent); audit(actor, action, resource, time). Use immutable snapshots and UTC; local Europe/Helsinki display handles 23/25-hour days. Deduplicate by source/metric/zone/interval/revision. As-of joins enforce published_at <= origin. Preserve raw payload hashes, quarantine invalid rows, retry with backoff and cache. Verify Fingrid, ENTSO-E, FMI, Open-Meteo, Energy-Charts and price feed licences before redistribution.

## 03. Household optimisation (PR-02/03)

For interval duration dt hours: import + solar_used + discharge = demand + charge + export; solar_used <= available solar; E[t+1] = E[t] + eta_c*charge*dt - discharge*dt/eta_d. Powers in kW, energy in kWh. Bounds: reserve <= E <= usable capacity; charge/discharge <= inverter limits; import/export <= connection limits. Binary direction variables prevent simultaneous charge/discharge and import/export, especially with negative prices. Objective sum dt*(buy*import - sell*export + wear*discharge) + incremental peak charge + optional carbon/risk penalties. Define wear per discharged kWh and avoid double counting replacement costs. Include terminal SOC >= initial or documented terminal value; same terminal policy across baselines. HiGHS via Pyomo or direct interface; solver status and gap exposed. No feasible solution means typed error, not unsafe schedule. EV departure and flexible loads later. Cost ledger separates VAT, markup, distribution, taxes, export compensation and fixed charges.

## 04. Market solver (PR-09)

Linear zonal economic dispatch: generation + net imports + storage discharge + unserved load = demand + storage charge. Bound generation by availability and flows by directional capacity; minimise variable generation, carbon and unserved-energy penalties. Derive approximate EUR/MWh price from balance dual with duration scaling; validate sign and units on two-zone fixture. Reservoir dynamics, ramping and unit commitment follow later; do not interpret MILP duals as prices. Clearly distinguish actual market coupling and commercial bids. Forecast residual correction consumes only publication-aware inputs.

## 05. Service contracts and agent gateway

Versioned /v1 REST and MCP stdio/remote Streamable HTTP adapters. Tools: market.get_prices/get_forecast/get_drivers/simulate; home.get_profile/validate_profile/optimise/backtest/compare_investments/explain_schedule; scene.create/configure_asset/set_time/compare/highlight/share; jobs.get/cancel; alerts.preview/create/delete; community.simulate later. Optimise input: scenario_id or validated inline profile, as_of ISO timestamp, horizon_hours, objective enum, reserve_kwh, dry_run. Output envelope: schema_version, request_id, status, generated_at, as_of, timezone, units, sources, assumptions, warnings, model_version, freshness; payload run_id, feasible, cost_eur, baseline_cost_eur, savings_eur, intervals, binding_constraints. Long jobs return job_id and poll/cancel; durable alerts use separate worker. Errors: INVALID_INPUT, STALE_DATA, INFEASIBLE, FORBIDDEN, CONFLICT, RATE_LIMIT, UNAVAILABLE. Publish schemas, examples and SDK; validate tool args and output against schema. Proposed contracts require implementation and compatibility testing.

## 06. Scene contract and rendering (PR-04/05/10)

Manifest: schema_version, scene_id, scenario_id, revision, run_id, mode, interval_index, assets[{id,type,parameter_ref,layout}], metric, highlights, data_refs. Renderer maps signed kW to direction and bounded particle density; exact labels independent of animation. SOC fill = stored/usable capacity. Solar output follows model, not lighting. Time scrubber reads immutable interval results; changing time does not solve again. Asset edits create new scenario revision, invalidate run and require explicit rerun. Reject stale revision with CONFLICT. Share links scoped, expiring, revocable and redacted by default. Headless agents receive same manifest and results; no arbitrary JS. GLB/glTF, lazy assets, instancing, compressed textures, adaptive pixel ratio; record licences in manifest. Poly Pizza, Kenney, Quaternius, Poly Haven candidates; Polyfork unresolved.

## 07. Security and operational design

Public read and bounded anonymous synthetic compute; private read/compute scopes; persistent write with exact payload confirmation token, expiry, actor and idempotency key. OAuth-compatible remote auth; verify audience, scopes and tenant on every object lookup. Prevent replay and cross-tenant access; rate-limit jobs, cap horizon/assets and timeout. Treat source text as untrusted. Do not send raw consumption to external LLMs by default. Encrypt transport/storage, redact logs, export/delete profiles and revoke shares. No hardware-control tool. Suggested initial limits: 48h interactive horizon, 31-day synchronous backtest or async longer, 2 concurrent jobs per user; tune after load tests.

## 08. Deployment and verification

Cloudflare Pages candidate for frontend; containerised CPU backend and scheduled ingestion worker; separate secrets and environments. CI: lint/typecheck, schema compatibility, unit/property tests, solver fixtures, integration tests, browser/keyboard and MCP client smoke tests. Observability: source freshness, job latency, solver status, queue depth, API usage, error rate and cost; avoid sensitive telemetry. Proposed targets: cached price reads p95 <500 ms, 48h household solve p95 <5 s on named CPU, 30/60 FPS phone/desktop. Benchmark before promising SLA. Backups and restore drill before private beta. Open decisions: price licensing, auth provider, hosting, asset pack, exact limits. See roadmap gates.

