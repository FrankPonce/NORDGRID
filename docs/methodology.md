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

## Market scenarios in homes and communities
A scenario changes wind, nuclear, demand or border capacity in the hourly market model. The model runs with and without the
change, and the difference is added to the published price of every quarter-hour in that hour. Neighbouring countries' prices are
held fixed and homes do not influence the market, so this is a one-way link and not a coupled market clearing.

Two approximations matter: the model's price level is off on some days (so read changes, not levels), and an hour's change is
spread evenly over its four quarters. `research/coupling_sensitivity.py` repeats the household, community and appliance
calculations with gentle and harsh shapes inside the hour that keep the hourly average. Over 113 days the scenario itself changes
a daily bill by €0.04 in the median and €0.61 at the 95th percentile; the even split shifts it by at most €0.025 (gentle) or
€0.22 (harsh) at the 95th percentile. Results: `research/results/coupling_sensitivity.json` and the Research page.

If the model runs short of power, its price is only a ceiling, and no household or community result is given.

## Forecast benchmark (B01)
Forecasts of the next delivery day's 15-minute prices are stored immutably before gate closure (12:00 CET) and
scored against the published price. Backtest and live tracks are reported separately. See `docs/results.md`
for the results and `docs/model_cards/` for each model.
