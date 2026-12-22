# ADR-0013: Battery payback without hindsight

Status: accepted (2026-12-22) · Requirements: PR-03 · Replaces the investment method of ADR-0005 · Extended by ADR-0014 (`_v2`)

## Problem
The old comparison had four faults. Two made batteries look better, one made them look worse, one could do either.
1. The schedule knew the whole day's use, sun and prices in advance.
2. The quick estimate solved 36 sampled days; for the default house it was about 40 % above the full year.
3. Wear (3 c/kWh) was subtracted from the saving, and the purchase price was then charged in full: the battery was paid for twice.
4. The battery's electronics used no electricity.

## Decision
One method for the page, REST and MCP: `year_without_hindsight_v1`.
* 365 complete days in quarter-hours, because prices are set by quarter-hour. Hourly means understate the saving.
* Control by dynamic programming over the charge level (`domain/controller.py`), computed at midnight and at 14:00 from published
  prices, with the last known day repeated beyond them. Every interval uses the present meter reading.
* The saving is the difference between two bills. Wear guides the control and is not money.
* `own_use_w` per option, 20 W by default. [HTW Berlin](https://solar.htw-berlin.de/studien/stromspeicher-inspektion-2026/) measured
  4 to 64 W in 2026.
* `by_policy.optimised` keeps its name for existing clients and is now the figure without hindsight. `by_policy.perfect` is new: the
  upper bound that knows the whole year.
* Every schedule passes the independent checker before any money is reported.

## Check
`research/e5_controller.py` runs the controller on the two homes of experiment E1. Results are in `research/results/e5_controller.json`.

## Limits
One year of prices is one sample. The use of a synthetic home varies hour by hour, not second by second, so real peaks above the
battery's power are missed. Prices for installation are the reader's own quotes. A demand charge is billed but not planned for.
