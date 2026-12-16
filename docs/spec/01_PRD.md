# NORDGRID — Product requirements document

Version 1.0 | 16 December 2026 | Companion to Master Specification v3.0

Status: proposed implementation requirements; not implemented or independently validated.

## 01. Product charter

NORDGRID turns energy data into an explorable, agent-native simulation rather than a dashboard. Initial market Finland; Nordic expansion follows evidence and data access. Primary wedge: households considering or owning batteries on dynamic tariffs. Free hardware-free advice broadens inclusion. Success means better decisions, not more time spent looking at charts. Master v3 §§01–04, 09–11 governs scope. All targets below are proposed, not validated.

## 02. Users and jobs to be done

Battery owner: find a feasible schedule that saves money after losses and wear. Prospective buyer: compare capacities and avoid an uneconomic purchase. Renter: find flexible appliance windows without buying hardware. Analyst: explain a price shock with a transparent dispatch scenario. Housing manager: compare shared assets and fairness. Personal agent: retrieve prices and create a reproducible scenario without a browser. Developer: integrate typed tools with predictable errors. Researcher: reproduce comparisons with versioned inputs.

## 03. Positioning and validation

Alternatives to investigate: utility price apps, Home Assistant energy integrations, manufacturer battery apps, professional PLEXOS-style tools and open-source PyPSA. These are comparison categories, not a verified feature audit. Differentiate through an accessible interactive twin, transparent net-benefit calculation, cross-market context and equivalent headless agent workflows. Interview 5–10 consenting users; test willingness to use and pay before building billing. Do not claim competitors lack features without verification.

## 04. P0 requirements — household journey

PR-01: Start in a playable sample house; no account required for synthetic demo. Choose manual profile or CSV, tariff, battery capacity/power/efficiency/wear and reserve. Validate units and missing inputs before running. PR-02: Compare no battery, rule-based schedule and constrained optimum over historical intervals; show net savings, losses and assumptions, including negative outcomes. PR-03: Investment comparison includes capex, NPV, simple payback, replacement and sensitivity; no payback when cash flows do not recover cost. PR-04: Show a 3D home with clickable assets, real solver-driven flows and battery fill, time scrubber, play/pause, camera reset and accessible 2D equivalent. PR-05: Live/Forecast/Simulate modes distinguish observed, published, predicted and synthetic data; unavailable telemetry is not live. Scenario edits never silently change real settings.

## 05. P0 requirements — agent journey

PR-06: MCP and REST expose market prices, profile validation, optimisation, backtest, investment comparison, explanations and scene creation/configuration/time selection. Agent creates a scenario, runs optimiser, retrieves schedule and scene descriptor without WebGL. Same result IDs and values as UI. PR-07: Public synthetic compute is bounded; private profiles require scoped authentication. Persistent writes require exact-parameter confirmation, expiry and idempotency. No physical control. PR-08: Expose provenance, freshness, units, feasibility, warnings and typed errors on all surfaces. Stale data must be visible; never silently fabricate missing prices.

## 06. P1–P3 requirements

PR-09 P1: Nordic market scene with zone prices, flows, generation, overlays, plant/aggregate inspectors and outage/wind scenarios; model limitations visible. PR-10 P1: structured daily briefings, scenario compare/highlight and expiring redacted share links. PR-11 P2: Basic renter mode, appliance/EV/solar scheduling, notifications, household forecasting and uncertainty-aware MPC; English/Finnish localisation and participatory evaluation. PR-12 P3: community builder, shared resources, coordinated scheduling and fairness allocation. Actual reserve participation and hardware actuation excluded until separately approved.

## 07. Screen and interaction requirements

Home opens to a full-screen Nordic miniature diorama, compact Market/Home/Community navigation, contextual inspector and bottom timeline. No permanent sidebar. Use deep navy, forest green, ivory and turquoise; semantic labels supplement colour. Market uses geographic zones and flow overlays; Community uses a schematic neighbourhood builder. On mobile, inspectors become bottom sheets; 2D mode preserves every essential action. Empty/loading/error/stale/infeasible states must have plain-language next steps. Forecast mode disabled with explanation when no forecast exists. Optional command bar maps requests to typed tools; no paid LLM required.

## 08. Success metrics and release criteria

Proposed pilot targets: at least 4/5 participants complete battery comparison unaided within 5 minutes; at least 4/5 correctly identify whether savings are simulated; zero physical constraint violations in regression suite; 100% numerical parity on shared UI/API/MCP fixtures; 30 FPS phone / 60 FPS desktop on named test devices, with responsive 2D fallback. Track time to first valid scenario, completion rate, repeat use, forecast freshness, compute cost per run and user-reported usefulness. No savings target until historical baseline measured. Release P0 only after R0/R1 gates in roadmap; pilot metrics are directional, not representative.

## 09. Business, risks and exclusions

Free manual simulations and Basic; potential Home Pro, Community and professional API tiers. Validate price-feed redistribution and asset licensing, name/trademark, hosting costs and demand first. Risks: negative battery economics (show honestly), misleading emissions (separate objectives), 3D performance (fallback), sparse data (synthetic labels), scope creep (P0 vertical slice), private consumption leakage (tenant isolation). No automatic device control, guaranteed returns, commercial reserve bidding or full European market replication. Product owner approves scope changes; TDD owns contracts, research spec owns evidence, roadmap owns sequencing.

