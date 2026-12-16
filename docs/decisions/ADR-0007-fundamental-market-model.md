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
