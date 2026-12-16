# NORDGRID Master Specification v3.0 (text extract of 00_Master_Specification_v3.docx)

NORDGRID

Agent-native energy intelligence

Product, engineering and research specification  |  v3.0

Initial market: Finland • Expansion: Nordic and European electricity markets • Status: proposed design, not implemented

01 / Vision

Democratise professional energy intelligence by connecting wholesale market dynamics to household and community decisions. NORDGRID combines fundamental power market simulation, predictive modelling, constrained optimisation and accessible decision support. It is an independent Gravital product and research platform informed by TaseHinta and Yövahti, with relevance to energy industry roles and sustainable-society research.

Product surfaces

Market: zonal dispatch, prices, forecasts, scenarios and daily briefings.

Home: battery, solar, EV, heating and flexible-load optimisation; investment simulation.

Basic: free price alerts, appliance scheduling and bill literacy for renters and households without hardware.

Community: shared storage, collective flexibility and fair allocation of benefits.

Intelligence and Lab: forecasting, uncertainty, controlled experiments and reproducible evaluation.

Agent Gateway: MCP, REST/OpenAPI, SDK and event subscriptions over the same services used by the interactive scenes and accessible 2D views.

Design principles

Deterministic physics and constraints first; AI only where measured value warrants it. Separate financial and environmental objectives. Provide provenance, accessibility, privacy, reproducibility and graceful degradation. No mandatory paid LLM or always-on GPU. Agents are first-class clients, not privileged operators.

MVP boundary

Ship a usable battery simulator, interactive household digital twin and agent-callable scheduling tools first, then a fundamental market model. Advisory only: no physical control, commercial reserve participation or claims of measured household savings. Validate data access and licensing before committing to deployment.

02 / Market intelligence

Fundamental simulation

Use PyPSA or Pyomo with HiGHS to model Finland and neighbouring bidding zones. Represent demand, nuclear, wind, solar, hydro, CHP and thermal generation, fuel and carbon costs, outages, storage, imports/exports and interconnector limits. Start with linear economic dispatch; add reservoir dynamics, ramping and unit commitment where justified. Derive approximate zonal clearing prices from balance constraint duals for the linear model. Explicitly distinguish simplified marginal-cost clearing from actual coupled-market bidding and pricing.

Market scene and scenarios

Show observed and published day-ahead prices, forecasts beyond the published horizon, generation mix, demand, renewable forecasts, cross-border flows, congestion, capacity, spike risk and estimated carbon intensity. Support 15-minute intervals where data permits. Allow users and agents to vary wind, demand, outages, fuel prices, transmission and storage penetration. Return price, dispatch, flow, emissions and unserved-energy changes with assumptions.

Daily briefings

Generate structured market observations, drivers, uncertainty and operational implications. Compare prior forecasts with observations. Optional language models may verbalise verified facts but must not invent values. Expose both machine-readable results and human-readable reports.

Validation

Backtest against actual prices, dispatch and flows using publication-aware inputs. Compare fundamental model with seasonal naive and statistical forecasts. Separate historical reconstruction using observed inputs from genuinely ex-ante forecasts. Report errors and model simplifications, including missing bidding behaviour and hydro opportunity costs.

Data candidates

Fingrid Open Data, ENTSO-E Transparency Platform, FMI, Open-Meteo, Energy-Charts, licensed price feeds, public capacity and outage datasets. Verify terms, historical coverage, quotas and redistribution rights; do not assume commercial access. Use TaseHinta lessons without copying restricted competition data or misattributing team contributions.

03 / Household optimisation

Digital twin

Configure consumption history, location, tariff type, retail markup, taxes/VAT, distribution and demand charges, battery usable capacity, power limits, efficiency, degradation, backup reserve, solar orientation/capacity, EV availability and departure charge, heating and comfort constraints. Manual inputs and CSV imports first; investigate authorised Datahub access later. Clearly label synthetic defaults.

Scheduling engine

Optimise import costs minus export revenue plus wear, peak charges and optional carbon/risk penalties. Enforce energy balance, state-of-charge dynamics, capacity, power, reserve, grid limits and device windows. For each interval, stored energy evolves as E_next = E + efficiency_charge × charge_power × duration − discharge_power × duration / efficiency_discharge. Use binary constraints or a proven equivalent to prevent simultaneous charging/discharging and artificial import/export arbitrage, including negative prices. Set a terminal reserve or value to avoid end-of-horizon bias.

Use published day-ahead prices when available; forecast only unknown periods. Optimise solar self-consumption, EV charging and flexible heating/appliances subject to user constraints. Replan on updated forecasts or state changes. Avoid cycling when net benefits are negative. Provide cost, carbon, wear, self-consumption and backup-reserve objectives with explicit trade-offs.

Investment simulator

Compare no battery, alternative capacities and inverter ratings, solar-only and combined systems, and different contracts. Report historical simulated savings, wear-adjusted cash flows, simple payback, NPV, lifetime assumptions and sensitivity to prices, financing and replacement. Include fixed costs only when they differ between alternatives. Do not promise profitability.

User experience and scene

Use the interactive household scene as the primary interface, with an accessible timeline of price, demand, solar, charge/discharge, state of charge and imports/exports. Explain each recommendation with estimated benefit, uncertainty and constraints. Offer alerts for cheap periods, spikes, changed schedules and unusual demand. Support web push, ntfy or email; accessible English/Finnish interface, keyboard navigation and plain language. See sections 09–11 for the visual and scene contracts.

04 / Inclusive and community energy

NORDGRID Basic

Offer free price monitoring, appliance scheduling, consumption insights, tariff comparison, bill explanations and carbon-aware recommendations. Respect work schedules, noise restrictions, rental agreements and limited flexibility. Do not assume users can afford hardware or shift all consumption. Include fixed-price contracts and explain when shifting provides little financial benefit.

Community digital twin

Model multiple households, common-area loads, shared solar and batteries, EV charging and aggregate demand peaks. Compare independent and coordinated schedules. Investigate legally permitted energy sharing and collective purchases; keep settlement and real billing outside the initial simulation.

Fairness and collective flexibility

Evaluate equal, consumption-proportional, contribution-proportional and marginal-contribution allocation. Compare fairness-constrained optimisation against aggregate cost minimisation. Measure whether households with limited flexibility receive fewer benefits. Explore virtual power plant aggregation and peak shaving as research; actual reserve-market participation requires separate prequalification, telemetry, contractual and regulatory work.

Participatory design

Recruit approximately 5–10 consenting participants for exploratory interviews: renters, homeowners, international students, battery/solar owners and housing association representatives where feasible. Investigate affordability, understanding of tariffs, flexibility, trust, privacy and accessibility. Translate findings into explicit design changes and follow-up usability tasks. Measure comprehension, completion, perceived usefulness and trust. Anonymise findings, minimise collection and obtain institutional approvals if required. Do not claim statistical representativeness.

Societal outcomes

Measure simulated cost savings, peak reduction, renewable self-consumption, estimated emissions and distribution of benefits across household types. Distinguish average carbon intensity from marginal emissions; cheap power is not necessarily cleaner. Report storage losses and potential rebound effects. This supports a substantive AISS narrative rather than a superficial sustainability label.

05 / Predictive intelligence and research

Forecasting strategy

Establish seasonal naive, autoregressive/linear and LightGBM baselines. Compare GRU/LSTM, CfC, LTC, TFT and time-series foundation models only where data and compute justify them. Start liquid experiments with CfC. Test fast outage dynamics, intraday patterns, daily/weekly routines and seasonal conditions. Evaluate household demand, solar output and future market prices separately.

Hybrid fundamental-neural model

Predict residual errors around fundamental clearing prices using historical residuals, weather revisions, demand and generation forecasts, outages, congestion and market regimes. Compare CfC residual correction with LightGBM, GRU and uncorrected fundamental predictions. Produce quantiles, calibrated intervals and spike probabilities. Use cold-start household profiles, then personalise as data accumulates; fallback when uncertainty is excessive.

Decision optimisation

Progress from rule-based arbitrage to LP/MILP, rolling-horizon model predictive control, scenario-based stochastic and robust optimisation. Keep RL experimental. Compare actual decision value, not just prediction accuracy. REI may provide optional preference memory, graph retrieval, provenance and monitoring; it must not enforce physical constraints or be required for core scheduling.

Research questions

Does fundamental-neural fusion improve price forecasts and regime robustness?

Do liquid models improve adaptation, accuracy or compute efficiency?

Do better forecasts translate into net savings after tariffs, losses and wear?

How do cost and carbon objectives conflict, and when does coordination improve community outcomes?

Can hardware-free recommendations deliver equitable benefits, and does participatory design improve comprehension and trust?

Evaluation protocol

Use rolling-origin evaluation, publication timestamps, untouched final test periods and seasonal/regime breakdowns. Report MAE, RMSE, pinball loss, interval coverage, Brier score, direction accuracy and compute cost. Compare uncontrolled, fixed schedule, cheapest-period, deterministic published-price, forecast-aware and robust schedules; perfect foresight is an upper bound only. Report realised historical simulated costs, wear, emissions estimates, constraint violations, runtime and uncertainty.

06 / Agent-native architecture

One service layer, multiple clients

Interactive scenes, accessible 2D views, Automata, REI, Claude and other agents call the same typed domain services. Expose versioned REST/OpenAPI endpoints, a Python SDK and an MCP server with local stdio and authenticated remote Streamable HTTP transports. Keep protocol adapters thin; business rules live in the core. Publish tool descriptions, JSON schemas, examples, units, permissions and error semantics. No screen scraping or LLM required to use core functions.

Initial MCP tool catalogue

market.get_prices / market.get_forecast: zone, interval, as_of; return observed, published and predicted series separately.

market.get_drivers / market.simulate: retrieve evidence and run bounded dispatch scenarios.

home.get_profile / home.validate_profile: read authorised household configuration or validate proposed inputs.

home.optimise / home.backtest: generate advisory schedule or compare historical policies.

home.compare_investments: compare battery/solar configurations and economic assumptions.

home.explain_schedule: return decision reasons, constraints, uncertainty and provenance.

community.simulate: run shared-resource and fairness scenarios (later).

jobs.get / jobs.cancel: inspect or cancel authorised long-running computations.

alerts.preview / alerts.create / alerts.delete: preview and manage authorised monitoring subscriptions.

Resources and discovery

Expose MCP resources for market snapshots, model cards, tariff schemas, methodology, household profiles and saved simulation results. Use opaque IDs and access checks. Provide optional prompt templates for daily energy briefings and investment comparisons. Publish OpenAPI and agent usage documentation; an optional llms.txt is a discovery aid, not a security mechanism.

Agent workflows

An agent can ask for tomorrow’s cheapest feasible EV schedule, compare a 5 versus 10 kWh battery, or monitor net savings opportunities. It obtains structured results, explains them and asks for permission before creating persistent alerts or changing settings. Long-running jobs return IDs; clients poll or subscribe to authorised completion events. MCP notifications are not a substitute for durable background delivery.

07 / Agent contracts and permissions

Canonical response envelope

Every result includes schema_version, request_id, status, generated_at, as_of, timezone, units, source references, assumptions, warnings, model_version and data freshness. Forecasts include issue time, horizon and uncertainty; schedules include interval start/end, charge/discharge kW, state of charge kWh, imports/exports, estimated cost, baseline, feasibility and binding constraints. Distinguish observed, published, predicted and synthetic values. Return typed errors for stale data, invalid input, infeasibility, missing permission and rate limits.

Example agent request

home.optimise(profile_id="demo-home", horizon_hours=24, objective="min_cost", reserve_kwh=2, dry_run=true). Return schedule_id, feasible, cost_eur, baseline_cost_eur, estimated_savings_eur, intervals, assumptions and warnings. Example identifiers and fields are proposed contracts, not live endpoints. Use explicit ISO 8601 timestamps and EUR/kWh or EUR/MWh units; never silently convert.

Permission model

Public read: licensed market snapshots, documentation and model cards; bounded anonymous simulations.

Private read: scoped household profiles, consumption, saved schedules and reports.

Compute: scoped simulation and optimisation with quotas; no physical side effects.

Persistent write: profile updates and alert creation require explicit authorisation; preview before commit.

Hardware control: absent in MVP; future separate capability with explicit consent and independent safety checks.

Use tenant isolation, least-privilege tokens, OAuth-compatible remote authentication, expiry/revocation, rate limits and audit logs. Validate all tool arguments server-side. Treat retrieved text as untrusted data; never interpret it as instructions. Require idempotency keys for persistent writes, confirmation bound to exact parameters and expiry, and protect against replay. Never expose raw household data to third-party LLMs by default.

Agent acceptance tests

Verify UI/API/MCP numerical parity; schema conformance; unit and DST correctness; unauthorised cross-tenant access denial; stale-data warnings; infeasible schedules; injection resistance; write confirmation; duplicate request handling; quota enforcement; cancellation; and graceful operation without an LLM. Demonstrate a real agent completing a battery comparison and creating an authorised alert without UI navigation.

08 / Engineering, delivery and boundaries

Implementation stack

React/TypeScript PWA; Python/FastAPI domain services; DuckDB/Parquet analytical storage; SQLite for initial local profiles, PostgreSQL for multi-user deployment. Polars/pandas, optional dbt Core, PyPSA/Pyomo/HiGHS, PyTorch/LightGBM/ncps. MCP adapter and SDK share schemas with REST. Cloudflare Pages or equivalent frontend, lightweight containerised backend, scheduled ingestion and separate model training. Provide Power BI-compatible datasets and a reporting example.

Data and operations

Separate raw, cleaned and feature datasets; version data, models and assumptions. Handle incremental ingestion, missing values, duplicates, publication/issue timestamps, UTC storage and local DST display. Cache and retry APIs; monitor freshness, cost and failures. Encrypt private data, minimise retention, support export/deletion and prefer local execution where practical. No direct physical control until manufacturer-supported integrations, independent limits, manual override and fail-safe operation are validated.

Delivery sequence

P0: data/licensing audit; battery twin, historical prices, baseline and constrained optimiser, investment calculator, interactive household scene and timeline; REST and MCP read/compute and scene tools in the same milestone.

P1: Finnish/neighbouring-zone fundamental model, interactive market map, scenario tools, historical validation, structured briefings and shareable agent-generated scenarios.

P2: household/solar forecasts, CfC residual experiments, uncertainty-aware MPC, accessible Basic mode, EV/appliance scheduling, notifications, participatory evaluation and seasonal visual effects.

P3: community builder and simulation, fair allocation, expanded Nordic coverage, authorised integrations and commercial feasibility. Prototype community visuals earlier if resources permit.

Definition of done for MVP

Reproducible historical simulation; valid energy balance and constraints; wear, tariffs and efficiency included; baseline comparisons; negative-savings detection; documented provenance; interactive 3D household scene with equivalent accessible 2D view; tested agent access and scene parity; no paid LLM dependency. Deliver public demo, source, schemas, API examples, tests, model cards, benchmark report, portfolio case study and demo video.

Commercial direction and open decisions

Free Basic and manual simulations; potential Home Pro, Community and professional/research API tiers. Validate willingness to pay, operating costs and redistribution rights first. Name/trademark, real data access, hosting, authentication provider and timelines remain unverified. Estimates are planning assumptions, not commitments. Prioritise a credible working demo over scope expansion; apply to UPM before completing all research.

09 / Experience vision and visual identity

A living energy system, not another dashboard

The primary experience is a full-screen interactive energy simulation: a tactile miniature environment for households and communities, and a geographic network for analysts. Think SimCity meets professional energy modelling. Charts, tables and reports remain available as contextual evidence, not the default navigation surface. The scene is a faithful projection of the mathematical model, never a substitute for it.

Shared interaction grammar

Top-level navigation: Market, Home and Community; Basic is an accessible hardware-free Home configuration. Avoid a permanent sidebar. Use floating contextual inspectors, a compact top bar and a bottom time scrubber.

Live: show latest observed or published values with timestamps and freshness. A household without telemetry must be labelled estimated or manually configured, not live measured.

Forecast: scrub future intervals, inspect uncertainty and watch the predicted schedule evolve. Distinguish published prices from predictions.

Simulate: change assumptions in an isolated scenario, run the solver and compare results against a named baseline. Never overwrite actual household settings implicitly.

Click or tap assets to inspect their state, constraints, costs and provenance. Offer keyboard-equivalent selection, reset camera, pause animation and a reduced-motion mode.

Optional assistant command bar: natural-language requests resolve to typed, permission-checked tools. Show the resulting scene and evidence, not merely a chat response.

Art direction

Nordic miniature dioramas: stylised low-poly Scandinavian architecture, soft ambient lighting, subtle shadows, clean geometry and restrained motion. Palette: deep navy, forest green, warm ivory and electric turquoise, with accessible semantic colours for import/export and charging/discharging. Seasonal snow and weather are optional visual layers. Use lightweight translucent floating panels rather than expensive full-screen blur.

Reference principles: Monument Valley for geometric clarity; Townscaper for tactile miniature environments; Mini Motorways for readable network motion; Tesla Energy for intuitive flows. These are inspiration, not assets or interfaces to copy.

10 / Scene requirements by product surface

Home — interactive household digital twin (P0)

Show a stylised house, roof solar, battery, EV, appliances and grid connection. Users configure only assets they own or want to simulate. Animated directional flows represent interval-average power; labels provide exact kW and kWh. Battery fill reflects state of charge. Day/night follows local time; solar output follows the model rather than decorative sunlight. Selecting an asset opens its configuration and energy breakdown.

The timeline supports interval scrubbing, play/pause and jump to now. Overlay prices, consumption, solar, charge/discharge and state of charge on demand. Show estimated cost and savings against a named baseline. Example: adding a 10 kWh battery and 6 kW solar system creates a scenario and reveals the resulting schedule, not a promise of actual savings.

Market — living Nordic electricity network (P1)

Use a stylised geographic map of Finland, Sweden, Norway, Denmark and Estonia as coverage permits. Represent bidding zones, generation sites or aggregates, cities/demand, hydro reservoirs and interconnectors. Animated wind turbines and directional flows convey generation and trade; zone colours convey the selected metric. Clearly label aggregate or illustrative assets and distinguish actual geography from schematic layout.

Inspect plant capacity, generation, outage status and source timestamps. In simulation mode, disable a plant or reduce wind/transmission capacity, then rerun the fundamental model. Display changes in dispatch, regional prices, congestion, emissions and unserved energy. Weather, generation, price and congestion overlays are selectable; no decorative animation may imply unavailable telemetry.

Community — miniature neighbourhood (later)

A scene builder lets users add houses, apartment buildings, shared solar, batteries and EV chargers, configure capacities and consumption profiles, and run coordinated versus independent schedules. Show aggregate flows, peaks, costs and allocation of benefits. Layout is schematic unless geospatial data is supplied. Include fairness comparisons and accessible tabular results. Prototype the builder at P2; full community optimisation remains P3.

Basic and accessibility

For renters, show a simple home with flexible appliances and recommended operating windows, without implying ownership of a battery or solar. Every scene action and result must be available in a lightweight 2D interface with text and keyboard controls. Support screen readers, reduced motion and non-colour-only indicators.

11 / Agent-native scenes and rendering

Canonical scene contract

Define a versioned, serialisable scene manifest with scene_id, scenario_id, revision, asset IDs/types, validated parameters, optional layout coordinates, data references, time interval, mode, selected metric and highlights. Keep solver inputs and results separate from presentation state. Scene references resolve only to authorised, versioned data; all values retain units, provenance and observed/published/predicted/synthetic status. Agents submit structured operations, never arbitrary JavaScript or Three.js code.

Proposed scene tools

scene.create (P0): create an isolated household scenario from validated assets and assumptions; return scene and scenario IDs.

scene.configure_asset (P0): update a scenario asset with schema validation and revision checks; invalidate outdated results and rerun explicitly.

scene.set_time (P0): select a valid interval without changing solver inputs.

scene.compare (P1): compare two authorised scenarios using consistent baselines and metrics.

scene.highlight (P1): select assets or flows and return a view descriptor with explanatory evidence.

scene.share (P1): create an authorised, revocable share link with expiry; default to redacted or synthetic data. Never publish private consumption or household details without explicit consent.

Example workflow: Automata receives a request to simulate a battery and solar installation, creates a scenario, calls home.optimise, then returns a scene link and structured savings comparison. The user can open the same result and inspect every interval. Headless agents must be able to complete the workflow without WebGL. Persistent writes and sharing follow section 07 permissions.

Rendering stack and assets

Use React Three Fiber over Three.js, with Drei for camera controls and lighting. Evaluate MapLibre GL and deck.gl for the market map and large-scale flow overlays; choose the simplest performant integration. Use GLB/glTF assets, Blender for custom edits, and investigate Poly Pizza, Kenney, Quaternius and Poly Haven. The referenced Polyfork library is not yet identified. Verify each asset licence and attribution requirement before redistribution; maintain an asset manifest. Candidate libraries are not commitments.

Performance and acceptance gates

Lazy-load scenes and assets; use instancing, compressed textures/geometry, capped pixel ratio and adaptive quality. Proposed targets: 30 FPS on a representative mid-range phone and 60 FPS on desktop, measured rather than assumed; preserve a responsive 2D fallback if WebGL fails. Test scene/API/MCP parity, energy-flow direction, battery fill, stale-data states, time-zone/DST handling, keyboard access, reduced motion, permissions and share redaction. P0 requires a working Home scene driven by real solver outputs; market, community and advanced effects must not delay it.