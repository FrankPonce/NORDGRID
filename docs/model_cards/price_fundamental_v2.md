# Day-ahead price: market model (`fundamental_v2`)

* **Use:** forecast of tomorrow's Finnish spot price (benchmark B01), and the engine behind market scenarios.
* **Not for:** trading, bidding, or any decision that depends on price spikes.
* **How it works:** least-cost linear programme for Finland with trade to SE1, SE3, EE and NO4. The price is the cost of
  one more MWh. Details: ADR-0007.
* **Inputs at 11:15 CET the day before:** Fingrid's demand, wind and solar forecasts, last week's hydro and CHP output,
  neighbours' latest published prices.
* **Result on 2026 (calibrated on 2025, scored once):** mean absolute error 31.08 EUR/MWh, yesterday's price 37.21.
  Difference -6.13, 95 % interval -9.67 to -2.80.
* **Known weaknesses:** misses most spikes (error about 83 EUR/MWh in the dearest tenth of quarter-hours). Neighbours'
  prices are carried over, not forecast. As a scenario engine it holds neighbours fixed and imports too much Estonian
  power, so read changes, not levels.
* **Reproduce:** `uv run python research/fi_exante_calibrate.py`, `uv run python research/b01_compare.py`
