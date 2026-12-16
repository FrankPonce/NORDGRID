# NORDGRID — Research and evaluation specification

Version 1.0 | 16 December 2026 | Companion to Master Specification v3.0

Status: proposed implementation requirements; not implemented or independently validated.

## 01. Research charter

Master v3 §§04–05. Evaluate scientific and decision value separately; no favourable outcome assumed. RQ1 fundamental-neural price forecasting; RQ2 liquid dynamics accuracy/adaptation/compute; RQ3 forecast-to-savings translation; RQ4 cost-carbon trade-offs; RQ5 collective flexibility/fairness; RQ6 hardware-free inclusion; RQ7 participatory design. P0 research is reproducible battery economics; later neural work cannot block product release.

## 02. Data and protocol

Audit licensing and coverage first. Version datasets, feature code, splits, tariff assumptions, solver and seeds. Use historical Finnish prices, weather forecast vintages, generation, demand and flows where licensed. Household traces from consented exports or explicitly synthetic profiles; stratify by dwelling, heating, solar and flexibility. Use UTC and actual interval duration. Split chronologically: proposed earliest 60% train, next 20% validation, final 20% locked test, adjust before experiments for seasonal coverage. Rolling origins and publication-aware joins; no revised actual weather as forecast input. Fit scalers/calibration only on permitted past data. Record exclusions and missingness. Keep final test inaccessible during tuning; report if winter coverage inadequate.

## 03. E1 — battery decision value

Compare uncontrolled/no battery, fixed schedule, cheapest-period heuristic, deterministic published-price optimisation, forecast-aware MPC and perfect foresight upper bound. Use identical initial/terminal SOC, capacities, tariffs, wear and load. Run paired household-days across seasons and price regimes; report net EUR, kWh throughput, losses, cycles, peak kW and constraint violations. Sensitivity grid: 5/10/15 kWh, efficiency 80/90/95%, wear 0/3/6 c/kWh, alternative tariffs and capex. Values are experiment settings, not market estimates. Bootstrap paired weekly blocks for uncertainty. Reject any infeasible policy. Report negative savings and compare economic value of additional forecast horizon.

## 04. E2 — fundamental market and forecasting

Validate dispatch/flows/prices separately. Reconstruction using actual inputs is diagnostic only; ex-ante forecasting uses available vintages. Baselines seasonal naive, autoregression/linear, LightGBM, fundamental alone. Hybrid residual models LightGBM, GRU/LSTM, CfC; LTC/TFT/foundation models optional after compute audit. Same feature availability, tuning budget and origins; record parameters, seeds, training/inference time and memory. Compare MAE/RMSE, pinball, coverage and width, Brier for preregistered spike threshold, directional accuracy. Break down by horizon, season, negative prices and outages. Use paired block bootstrap and report uncertainty; no superiority claim from one seed or repeatedly tuned holdout.

## 05. E3 — liquid models and ablations

Start CfC using ncps or validated implementation. Test demand and solar forecasting separately from price residuals. Compare same feature encoder and approximately matched parameter budgets with GRU; include LightGBM strong baseline. Ablate fundamental estimate, weather revisions, cross-zone signals and temporal state. Test adaptation on held-out regime shifts with fixed update policy; measure recovery time and compute. Predefine primary metric (price MAE or household demand MAE by task) and secondary decision savings. Advance liquid model only if robust improvement or meaningful compute advantage without decision-quality regression; otherwise retain simpler model and publish null result.

## 06. E4 — uncertainty, emissions and communities

Compare deterministic vs scenario-based MPC using calibrated quantiles/scenarios; evaluate realised net cost, downside risk and feasibility. Carbon objective uses documented average intensity initially; marginal emissions only with defensible model. Report cost/carbon Pareto frontier, storage losses and rebound caveat. Community experiments compare independent vs shared dispatch with identical aggregate resources; equal, consumption, contribution and marginal-contribution allocation. Report total savings, per-household distribution, worst-off outcome and fairness trade-offs. Do not imply legal settlement or measured emissions.

## 07. E5 — participatory design and inclusion

Recruit 5–10 consenting participants across renters, homeowners, students and battery/solar owners where feasible. Ask about bills, flexibility, trust, privacy and barriers; record anonymised themes and design changes. Follow-up tasks: find cheap window, compare battery sizes, interpret uncertainty, switch to accessible 2D, explain whether savings are simulated. Measure completion, time, comprehension and perceived usefulness; report counts and qualitative themes, not population inference. Obtain institutional approval if required before formal research. Minimise personal data; consent, withdrawal and retention plan. Compare hardware-free recommendations under realistic appliance windows; avoid assuming unlimited flexibility.

## 08. E6 — agent and visual evaluation

Use fixed scenarios and independent expected results. Compare UI, REST and MCP numerical outputs and run IDs; agent completes battery comparison without browser. Test invalid units, stale data, DST, injection, unauthorised profile, duplicate writes, cancellation and redacted share. Measure task success, calls, latency and compute cost; test optional REI against deterministic/LLM-free baseline only after core works. Render scene snapshots for charge/discharge, zero flow, empty/full SOC, stale and infeasible states. Verify keyboard and reduced motion. Report actual phone/desktop device and FPS; no synthetic performance claims.

## 09. Reporting and release evidence

Publish experiment manifest, dataset provenance/licence, split dates, model cards, configs, metrics with uncertainty, failed experiments and reproducible commands. Distinguish observed, forecast, simulated and synthetic results. P0 gate: zero constraint violations on fixtures and replay, reproducible costs and baseline comparisons, agent parity. P1 gate: market validation with limitations. P2 gate: untouched test and decision-value report, usability evidence. No restricted TaseHinta competition data or uncredited team work. AISS/UPM case studies describe actual completed work only.

