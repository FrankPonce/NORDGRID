# NORDGRID — Implementation roadmap

Version 1.0 | 16 December 2026 | Companion to Master Specification v3.0

Status: proposed implementation requirements; not implemented or independently validated.

## 01. Execution mandate

Read master v3, PRD, TDD and research spec before editing. Build vertical slices; do not implement every research idea first. Requirement IDs PR-01–12 link to release gates below. Proposed estimates are engineering effort, not deadlines. Start with independent repository; reuse mature REI/TaseHinta components only after licence and attribution checks. Record decisions in ADRs; escalate conflicts instead of silently changing scope.

## 02. R0 — feasibility and skeleton (0.5–2 days)

T01 audit price feeds, historical resolution, redistribution, quotas, weather and consumption data; document source matrix and fallback synthetic fixtures. T02 initialise monorepo, CI, Docker dev environment, shared schemas, seed demo profile and ADRs. T03 establish cost ledger and units, DST fixtures, baseline definitions. T04 select a small licensed GLB asset set; prototype Home scene and test target devices. Gate: reproducible setup, one validated price dataset or explicitly synthetic demo, licence decision, basic scene renders; unresolved commercial data rights block public real-data release, not local prototype.

## 03. R1 — P0 household vertical slice (3–7 days)

T05 implement profile validation and tariff ledger (PR-01/08). T06 implement battery LP/MILP and independent constraint checker (PR-02); tests for negative prices, reserve, efficiency, terminal SOC, infeasible and no simultaneous flows. T07 historical replay and baselines; investment comparison NPV/payback/sensitivity (PR-03). T08 Home scene with actual solver results, time scrubber, asset inspector, 2D equivalent, mode labels (PR-04/05). T09 REST/OpenAPI, MCP stdio and SDK; tools for prices, validation, optimisation, backtest, investment, explanation and scene create/configure/time (PR-06). T10 scopes, quotas, error envelope, stale data and write guards (PR-07/08). T11 integrate agent demo and accessible browser tests. Dependencies T05→T06→T07/T08/T09; T10 before remote/private access. Gate: research E1/E6 fixtures pass, no invalid schedules, UI/MCP parity, real solver-driven scene, no paid LLM. Publish demo only with cleared data and assets.

## 04. R2 — P1 market intelligence (3–7 days prototype)

T12 ingest zone demand, generation, capacity and flows; version vintages. T13 implement two-zone then Finnish/neighbouring-zone dispatch; validate dual prices and flow signs. T14 market map and scenario inspector; show observed/published/predicted status. T15 structured briefings, scene compare/highlight/share with redaction, expiry and revocation. T16 historical reconstruction vs ex-ante validation and Power BI-compatible export. Dependencies R0 data and R1 contracts. Gate PR-09/10: reproducible market scenario, documented errors and limitations, agent-accessible result and share security tests. Do not claim PLEXOS equivalence.

## 05. R3 — P2 predictive and inclusive features (1–3 weeks exploratory)

T17 implement Basic renter workflows and flexible appliance/EV constraints. T18 solar and demand forecasts, seasonal naive and LightGBM. T19 CfC/GRU residual experiment, calibrated uncertainty, rolling MPC; only promote measured improvements. T20 alert preview/create/delete, durable worker and delivery with consent. T21 English/Finnish localisation, accessibility audit, participatory interviews and usability iteration. T22 optional weather/season visuals and community builder prototype. Gate PR-11: research E2/E3/E5 reports, no leakage, valid schedules, accessible workflows, authorised alerts and measured rendering performance. If data or approval unavailable, report blocked research and keep deterministic product.

## 06. R4 — P3 community and maturity (after validation)

T23 multi-household model and shared resource constraints; T24 independent vs coordinated schedules and fairness allocation; T25 neighbourhood builder and agent community.simulate; T26 expanded Nordic coverage and commercial feasibility. T27 investigate authorised Datahub and manufacturer-supported integrations separately. Gate PR-12: conservation and fairness tests, transparent benefit distribution, no claims of legal settlement. Hardware control and reserve-market participation require separate safety/regulatory project and approval.

## 07. Release checklist and risk ownership

Product owner: scope, user evidence, name/trademark and release approval. Engineering: data/asset licence register, tests, security, cost and performance. Research: frozen splits, independent baselines, honest reporting. Proposed single-person team may fill all roles but maintain separate checklists. Stop public launch for unclear redistribution, cross-tenant leak, unsafe schedule or misleading live status. Defer advanced rendering if performance fails; preserve 2D and core 3D slice. Track actual hours and API spend per milestone. No unverified delivery dates.

## 08. Claude Code handoff and working rules

First session: inspect repository and docs, write implementation plan mapping tasks to files/tests, run R0 and begin R1. Report actual data access, commands, results, blockers and next action. Use small commits, deterministic fixtures and CI; no fabricated benchmark numbers. Maintain docs/decisions, docs/data_sources, docs/requirements_traceability and CHANGELOG. Every PR records requirement IDs, test evidence, screenshots for UI changes and limitations. Do not silently substitute generic dashboard or defer MCP. Do not expose secrets or private household data. Keep research branches isolated from release core.

## 09. Definition of done and portfolio package

R1 deliverables: working app, reproducible solver, investment simulator, 3D/2D Home, MCP example client, API schema, README, test results and short demo video. R2 adds market simulation and report for UPM. R3 adds research results and participatory evidence for AISS. R4 adds community comparison. Apply to roles before full research completion; distinguish completed features from roadmap. Proposed future pricing, provider selection and real deployment remain open. No automatic application submission or hardware control.

