# Backlog (as of 2026-12-22)

Open items found while building R0–R2, ordered by value. "Needs you" items cannot be done from the repo alone.

## Needs the product owner
| Item | Why it matters | Notes |
|---|---|---|
| Register for an ENTSO-E token | Primary price source; neighbour generation/load for a better market model | Set `ENTSOE_TOKEN` in `.env` |
| Price redistribution route (Nord Pool licence or ENTSO-E terms) | A public demo with real prices is blocked (Energy-Charts is internal-use only) | |
| Open-Meteo commercial tier, if sold | Free tier is non-commercial | |
| Investment sheet default: full-year replay vs sampled estimate | Sampled estimate overstated savings by ~40% for the default house | Full year takes ~75 s per option |
| Interviews and usability tests (T21, T22) | The spec's largest open risk: nobody outside the project has tried this | 5 to 8 people, renters and house owners |
| Choose a licence | The repository is public without one, so nobody may legally reuse the code | |
| MBA business-transformation case study | Requested for later | |

## Forecasting and market modelling
| Item | Spec | Notes |
|---|---|---|
| T18 retraining cadence (deployed model trained to 2026-06-30); winter-peak evaluation once Jan-Mar 2027 exists | research E2 | Retrain = new model version |
| Neighbour-price model for the ex-ante fundamental forecast | R2 T13, research E2 | Persisted neighbour prices are the weakest input |
| Hybrid: learned residual on top of `fundamental_v2` for price | master §05, research E2 | Done for demand (T19): networks gave no clear gain |
| Calibrate the solar range (holds about 66 %) | research E2 | Same method as demand |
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
| Forecast-driven household schedules in the UI | PR-05 | REST and MCP done (`price_basis=forecast`) |
| Investment payback with an hourly replanning battery instead of perfect knowledge | research E1 | E1 shows 76 to 94 % of the saving survives |
| Finnish for the analyst pages; native proofreading | T21 | |
| Demo video | roadmap §09 | |
| Agent evaluation with a real LLM agent (task success, calls, cost) | research E6 | |
| OAuth-compatible auth for remote MCP/HTTP | PR-07 | Local-only until then |
| FPS on named phone/desktop devices; first-render time | PR-04 | Unmeasured |
