# ADR-0007 — Fundamental market model: zonal LP, duals as prices, hydro budgets, reconstruction before forecasting

Status: accepted (2026-12-16) · Roadmap R2 T12/T13/T16 · TDD §04 · Master §02

## Decision
* A generic linear zonal economic dispatch (`domain/market.py`) solved with HiGHS (single-threaded, ADR-0006).
  Zone prices are the duals of the zonal balance rows; price-responsive demand and price-taking neighbours are
  modelled as offer/bid blocks; unserved energy at VOLL (4,000 EUR/MWh) and surplus spill bound the price range.
* Optional energy budgets (e.g. a day's hydro energy) couple steps; their duals are reported as implied water values.
  This avoids inventing a water value: the model decides *when* the water is used, the data says *how much* there was.
* PyPSA was considered (master spec candidate). For a handful of zones and blocks a direct LP is smaller, faster
  to test, and keeps the duals explicit; PyPSA becomes worthwhile when the Nordic network, storage and unit
  commitment are added.
* Two-zone fixtures with hand-computed answers lock the dual sign, flow sign convention (+ = from -> to), congestion
  splits, VOLL and spill behaviour, and the water-value dual (`tests/test_market.py`).

## Finland model, stage 1: historical reconstruction (diagnostic)
`domain/fi_market.py` rebuilds each day from actual hourly inputs: Fingrid demand, generation by type, official
day-ahead transfer capacities; and the neighbours' (SE1, SE3, EE, NO4) actual day-ahead prices from the same auction.
Because neighbour prices are outcomes of the same coupled auction, this stage explains prices; it does not forecast
them. It answers: how much of Finland's price formation does a merit order with transfer limits and a daily hydro
budget capture, and does it get decoupling from Sweden right?

## Stage 2 (next): ex-ante forecast
Every input replaced by what was published before gate closure (Fingrid consumption/wind/solar forecasts, nuclear
availability from outage messages, capacities, a neighbour-price model). Scored in the continuous evaluation engine
against naive and learned models. Only stage 2 results may be called forecasts.

## Explicit limitations (reported with results)
No bid curves, block orders, unit commitment, ramping, intraday trading or flow-based coupling; CHP treated as
must-run; scarcity blocks are assumptions; the model cannot create Finland-specific negative prices (spill at 0).
This is a simplified marginal-cost model, not an equivalent of PLEXOS or the coupled market algorithm (EUPHEMIA).

## Update 2026-12-16 — v2 calibration (fixes over-decoupling)
Diagnosis: in 93% of hours where FI was actually coupled to SE1, v1 put FI above SE1, most often at exactly
8 EUR/MWh (the assumed nuclear offer) - Finnish nuclear and wind actually follow SE1 down towards zero - and the
infinitely deep neighbours plus a generous capacity proxy made imports all-or-nothing.
Grid search on 2025 only (72 settings: nuclear offer price, neighbour curve depth, flexible CHP share, price-
responsive demand, capacity-proxy quantile). Winner: nuclear offered at 0 EUR/MWh and the 95th-percentile capacity
proxy; the extra elasticity knobs did NOT improve the training MAE and were not adopted (`CALIBRATED_V2`).
Locked 2026 test, scored once: MAE 14.99 (v1 17.52; difference CI [-3.95, -1.38]); FI = SE1 baseline 16.72
(difference CI [-5.0, +1.3], not significant); decoupling share 49.8% vs actual 51.3% (v1 61.8%), precision 0.81;
net-import correlation with measured flows 0.88 (v1 0.52). Remaining weakness: price level in decoupled hours
(MAE 22.9), i.e. the Finnish supply curve when Finland is on its own.
