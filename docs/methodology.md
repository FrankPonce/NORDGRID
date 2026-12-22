# NORDGRID methodology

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
`year_without_hindsight_v2`: the last 365 complete days in quarter-hours, one after another. The battery decides from the prices
published so far (the next day's arrive at 14:00), the average of its past seven days and its own meter. The saving is the
difference between two electricity bills. It includes 20 W for the battery's electronics
([HTW Berlin measured 4 to 64 W](https://solar.htw-berlin.de/studien/stromspeicher-inspektion-2026/)). Wear guides the control but
is not charged as money, because the purchase price already pays for the battery. Savings fade 2 %/yr over 15 years, NPV at 4 %, payback only if
reached within the lifetime. `perfect` knows the whole year and is the upper bound. Synthetic homes vary from day to day around
their profile; one year of prices is one sample, so other years can differ (ADR-0013).

**Grid balancing** is part of the saving (`balancing_income_eur`; `balancing_share=0` leaves it out). The battery offers spare power
as FCR-D up and down, the disturbance reserves Finnish home-battery aggregators sell. An offer keeps the power and the 20 minutes of
energy in table 10 of the [Nordic requirements](https://www.fingrid.fi/globalassets/dokumentit/fi/sahkomarkkinat/reservit/technical-requirements-for-frequency-containment-reserve-provision-in-the-nordic-synchronous-area_14.5.2025.pdf)
and is one amount for a whole hour. The controller weighs it against the bill, expecting the past week's average price for that hour;
it is paid the real hourly price. The household gets 75 % after the aggregator and is in the market 83 % of the time. Energy from
the short activations, taxes and FCR-N are left out. Last year's price level is carried through the whole lifetime, which is the
weakest assumption here, so the page also gives the payback at 2025's level. See the table in ADR-0014.

**Solar panels** use the same replay: the house without panels against the house with them. 25 years, 0.5 % fade a year, 60 EUR a year
put aside for one new inverter. Power the house cannot use is sold at the spot price less a margin.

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
Forecasts of the next delivery day's 15-minute prices are stored append-only before gate closure (12:00 CET) and
scored against the published price. Backtest and live tracks are reported separately. See `docs/results.md`
for the results and `docs/model_cards/` for each model.
