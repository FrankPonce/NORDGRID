# ADR-0009 — Day-ahead demand and solar forecasting (T18): measured targets, point-in-time inputs, one locked test

Status: accepted (2026-12-17) · Roadmap R3 T18 · Research spec §01, E2, E3 · Benchmarks B03 (demand)

## Targets: measured, or not at all
* **D1 — Finnish demand.** Fingrid 124 (consumption, 15-min, hourly means). Fingrid's own day-ahead forecast
  (dataset 165, published 12:00 Helsinki on D-1) is the professional benchmark.
* **S1 — small-scale solar surplus per site.** Fingrid 362 (Datahub metering, production type AV06): hourly kWh fed
  to the grid by small-scale solar sites, divided by the number of accounting points. This is the household-relevant
  solar quantity that is actually *measured*. Fingrid publishes no measured national solar generation; datasets
  247/248 are Fingrid's forecasts and are used only as inputs, never as truth. The target excludes self-consumed
  production, and the API says so.
* Household load itself is not forecast: the only household traces here are our own synthetic generator, and
  forecasting it would demonstrate nothing (research spec: consented exports or explicitly synthetic only).

## Point-in-time inputs
* Origin: 12:00 Helsinki on D-1 (the moment Fingrid publishes its day-ahead forecasts); delivery = the Helsinki day.
* Weather: Open-Meteo Previous Runs API, `*_previous_day2` (the value forecast ~48 h before each hour). Every
  delivery hour's previous_day2 issue time precedes the origin, so these are genuine forecasts, not reanalysis.
  Coverage starts in early 2024. Points: 8 Finnish cities with approximate regional population weights.
* Demand lags: same hour D-2 and D-7, and the 24 h ending 2 h before the origin (published with ~1 h delay).
* Solar lags: Fingrid 362 is published ~4 days late and estimated readings are corrected within 11 days, so values
  are stamped available 12 days after the hour, and features use only 14-20-day-old values (12 days + up to 36 h
  between the origin and the last delivery hour). A 12-day lag was in the first draft and would have leaked.
* Enforcement: one feature function, two loaders. The test suite rebuilds features from only what was published at
  each origin (`published_at <= origin`) and asserts they equal the research path, across a DST switch; a companion
  test proves the check fails when a post-origin value is used.

## Models and protocol
* Baselines: naive (demand: same hour a week earlier; solar: mean per-site surplus at that hour 14-20 days earlier),
  ridge (closed form, hour one-hot), Fingrid's forecast (demand).
* LightGBM (native API, optional `forecast` extra): L1 objective for the point forecast, 10 %/90 % quantile models
  for an 80 % interval; a hybrid variant adds Fingrid's day-ahead forecast as a feature.
* Split by delivery day: train 2024-03-01..2025-12-31 (all seasons), validation 2026-01-01..06-30, locked test
  2026-07-01..mid-December 2026. Tuning (6-point grid, early stopping, ridge alpha) sees validation only; the test
  stage refits on train+validation with the configuration fixed beforehand (its SHA-256 is recorded in the result)
  and refuses to run twice. Three seeds; MAE differences get paired 7-day block-bootstrap CIs.
* Solar's primary metric is daylight hours (sun elevation > 0); night is trivially ~0 and reported separately.
* The test period has no January-March: winter-peak performance is not measured by this test, and results say so.

## In production
* `services/forecast.py` serves `GET /v1/grid/forecast?task=demand|solar&day=` and MCP `grid_get_forecast`: p10/p50/
  p90 per hour from data visible at the origin (or "early" if asked before noon), Fingrid's forecast alongside, and
  the model's locked-test record.
* Benchmark B03 on the immutable ledger (`eval/demand.py`): LightGBM, Fingrid and naive_7d are committed daily
  inside a one-hour window after the origin (prospective) and over the test period (backtest), and scored against
  Fingrid 124; same hash chain as B01, tracks never merged.
* The deployed model is the test-stage model (trained to 2026-06-30). Retraining cadence is a backlog item; any
  retrain resets the prospective record's model version.

## Results (locked test 2026-07-01..2026-12-14, scored once; `research/results/t18_*_test.json`)
Demand, MAE in MW (4,007 hours; 95 % CI of the difference vs Fingrid, paired 7-day blocks):

| model | MAE | RMSE | vs Fingrid |
|---|---|---|---|
| **LightGBM residual on Fingrid's forecast (deployed)** | **322.1** | 426.2 | −9.7 [−21.7, +1.5] |
| Fingrid day-ahead forecast (dataset 165) | 331.8 | 443.4 | — |
| LightGBM with Fingrid's forecast as a feature | 347.2 | 452.3 | +15.4 [−11.3, +43.0] |
| LightGBM residual on the last 24 h (no Fingrid input) | 408.4 | 543.3 | +76.7 [+44.5, +96.5] |
| Ridge | 417.3 | 548.9 | +85.4 |
| LightGBM, direct | 428.9 | 569.7 | +97.2 |
| Same hour last week | 542.5 | 739.8 | +210.7 |

* The hybrid is ~3 % better than Fingrid on point error, but the CI includes zero: **no claim that it beats Fingrid.**
  Without Fingrid's forecast as an input, our best model is ~23 % worse than Fingrid. Every model clearly beats naive.
* Why the residual form: on validation, direct trees under-forecast the record-cold Jan-Feb 2026 by ~400-460 MW
  (demand 15,459 MW vs a training maximum of 13,561); trees cannot extrapolate. The residual variants were added
  after that first validation look (recorded in the script); the test was still scored once, after the choice.
* Seeds: deployed variant 321.3-323.2 MW across three seeds.

Solar surplus per site, daylight-hour MAE in kWh per site-hour (4,009 test hours; daylight hours only):

| model | MAE | vs naive |
|---|---|---|
| **LightGBM (deployed)** | **0.128** | −0.189 [−0.235, −0.157] (−61 %) |
| LightGBM + Fingrid's solar forecast as a feature | 0.161 | −0.160 |
| Ridge | 0.211 | −0.108 |
| Same hour 14-20 days earlier (naive) | 0.331 | — |

* Uncertainty is **under-calibrated**: nominal 80 % intervals held 64.9 % (demand) and 66.2 % (solar) of the time.
  The API returns this coverage with every forecast; conformal calibration on validation residuals is a backlog item.
* The test period has no January-March, so winter-peak accuracy is not measured here.

## Update 2026-12-22: calibrated solar range (T20)
The 10 % and 90 % edges are pushed out in proportion to the model's own range. That scale was chosen on January-June 2026 over a
constant and over the height of the sun, then scored once: 78.5 % of July-December daylight hours inside, 65.0 % before
(`research/results/t20_solar_range.json`). Early December, with almost no sun, stays at 57 %.

## Incidents found while deploying (2026-12-17)
* **Model card dropped residual mode.** `GBM.save` did not record `base`, so the deployed residual model reloaded as a
  direct one and the first B03 backtest committed ~0 MW forecasts (MAE 9,419 MW) under version
  `t18_demand:direct`. Predictions are immutable, so that version is **retracted** (new append-only `retractions`
  table; leaderboards exclude retracted versions and list them with the reason) and the backtest was recommitted as
  `t18_demand:resid_tso` (MAE 322.8 MW, consistent with the research result). `load` now refuses a card without
  `base`; a round-trip test guards it. The research test result was unaffected (it predicted in-process).
* **Negative zero broke hash verification.** 6,830 B01 `fundamental_v1/v2` rows (committed 2026-12-16) hashed a
  dual price of `-0.0` as "-0.0", but SQLite returns 0.0, so `verify_chain` failed at id 173314. No content was
  changed: every mismatch is exactly this case. New rows canonicalise values (`+ 0.0`); the verifier accepts that
  legacy form only for stored zeros and reports how many rows needed it (`legacy_negative_zero`).
