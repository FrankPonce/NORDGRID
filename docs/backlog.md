# Backlog (as of 2026-12-16)

Open items found while building R0–R2, ordered by value. "Needs you" items cannot be done from the repo alone.

## Needs the product owner
| Item | Why it matters | Notes |
|---|---|---|
| Schedule the worker (`scripts/install_worker_task.ps1` or `docker compose up -d worker`) | No live (prospective) forecast record exists; every missed day is lost evidence | Window: 08:00–11:45 CET (fundamental models from 11:15) |
| Register for an ENTSO-E token | Primary price source; neighbour generation/load for a better market model | Set `ENTSOE_TOKEN` in `.env` |
| Price redistribution route (Nord Pool licence or ENTSO-E terms) | A public demo with real prices is blocked (Energy-Charts is internal-use only) | |
| Open-Meteo commercial tier, if sold | Free tier is non-commercial | |
| Investment sheet default: full-year replay vs sampled estimate | Sampled estimate overstated savings by ~40% for the default house | Full year takes ~75 s per option |
| MBA business-transformation case study | Requested for later | |

## Forecasting and market modelling
| Item | Spec | Notes |
|---|---|---|
| Calibrate T18 intervals (conformal on validation residuals); nominal 80 % covers only 65-66 % | research E2 | API already reports coverage |
| T18 retraining cadence (deployed model trained to 2026-06-30); winter-peak evaluation once Jan-Mar 2027 exists | research E2 | Retrain = new model version |
| B03 prospective record needs the worker scheduled | P0 brief | Commit window 12:00-13:00 Helsinki |
| Neighbour-price model for the ex-ante fundamental forecast | R2 T13, research E2 | Persisted neighbour prices are the weakest input |
| Hybrid: learned residual on top of `fundamental_v2` (LightGBM, then CfC vs GRU) | master §05, research E2/E3 | Advance CfC only on measured gains |
| Quantile/uncertainty forecasts, pinball and coverage in the leaderboard | research E2 | Point forecasts only today |
| B02 imbalance-price model (target: beat TaseHinta's October 25.66 MAE / 6.70 pinball) | research E2 | Persistence baseline closes ~half of the MAE gap, none of the uncertainty gap |
| B04 wind benchmark | P0 brief | B03 demand done (0.9.0) |
| Finnish price level when decoupled (reconstruction MAE 22.9 in decoupled hours) | R2 T13 | Supply-curve detail |
| Weather vintages with true issue times (Open-Meteo Single Runs) | research §02 | Retrieval-time vintages today |
| Nuclear availability from outage messages (UMM) instead of persistence | R2 T12 | |
| Sampled-vs-full-year investment error across house types (`research/sampling_error.py`, not run) | research E1 | |

## Product and platform
| Item | Spec | Notes |
|---|---|---|
| T14 follow-up: neighbour price response in scenarios (now held fixed) | PR-09 | Market map done (0.6.0); battery showroom done (0.7.0) |
| Optional LLM phrasing of briefings (must pass `check_text`); a UI path to create shares for signed-in users | PR-10 | Briefings, compare/highlight and share links done (0.8.0) |
| dbt Core transformations over the export (skill showcase) | master §08 | Parquet export done |
| Alerts preview/create/delete with consent + durable delivery | PR-06/07, master §07 acceptance | Required for the "agent creates an authorised alert" demo |
| Forecast-driven household schedules in the UI (PR-05 Forecast mode) | PR-05 | Tomorrow view done (0.9.0) |
| Agent evaluation with a real LLM agent (task success, calls, cost) | research E6 | |
| OAuth-compatible auth for remote MCP/HTTP | PR-07 | Local-only until then |
| FPS on named phone/desktop devices; first-render time | PR-04 | Unmeasured |
| Basic (renter) mode, appliance/EV scheduling, English/Finnish | PR-11 | R3 |
| Community builder and fairness | PR-12 | R4 |
| Demo video, results page, model cards | roadmap §09 | Portfolio packaging |
