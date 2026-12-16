# NORDGRID methodology (R1)

## What a result means
Every household result is a **simulation**: real published Finnish day-ahead prices applied to a synthetic (or
user-uploaded) consumption profile. It is not a measured saving and not a promise of future savings.

## Optimiser
Mixed-integer linear program per horizon (15-minute intervals when the market publishes them, hourly before
1 Oct 2025), solved with HiGHS. It enforces the energy balance, battery state-of-charge dynamics with separate
charge and discharge efficiencies, capacity, backup reserve, inverter and fuse limits, no simultaneous
charge/discharge or import/export, and an identical terminal rule for every strategy. Cost = import at the all-in
retail price (spot + margin + network fee + electricity tax, plus VAT) − export at spot − margin + battery wear
per discharged kWh. An independent checker rejects any schedule that violates a physical rule.

## Baselines
No battery; solar self-consumption rule; fixed night-charge schedule; cheapest-period heuristic; NORDGRID
optimiser. The optimiser sees the whole day's published prices and the synthetic load exactly (an upper bound
with respect to load uncertainty).

## Investment
`sampled_days_v1`: 36 sampled days over the last 12 months, solved independently from the reserve level, scaled to
a year; savings fade 2 %/yr; NPV at 4 %; payback reported only if reached within the lifetime. Independent daily
solves slightly understate the value of carrying charge overnight.

## Forecast benchmark (B01)
Forecasts of the next delivery day's 15-minute prices are stored immutably before gate closure (12:00 CET) and
scored against the published price. Backtest and live tracks are reported separately. Current models are naive
baselines; no learned model is claimed to beat them until it has been run through the same protocol.
