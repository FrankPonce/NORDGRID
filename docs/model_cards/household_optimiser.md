# Household battery and appliance planner

* **Use:** what a battery, solar panels or movable loads could have saved on a given day, and which limits bind.
* **Not for:** controlling equipment. NORDGRID gives advice only.
* **How it works:** mixed-integer programme (HiGHS). It can minimise cost, CO2 or a weighting of both. A separate checker
  recomputes every energy balance and limit and rejects the schedule if one fails.
* **What it assumes:** it knows the day's use and sunshine in advance, so its savings are an **upper bound**.
* **What survives without that knowledge** (5 January to 20 December 2026, 10 kWh battery, two synthetic homes):

  | Strategy | House with solar | House with heat pump |
  |---|---|---|
  | Perfect knowledge | 207 EUR | 116 EUR |
  | Replan every hour, guess prices beyond the published ones | 158 EUR (76 %) | 109 EUR (94 %) |
  | Replan every hour over five possible futures | 137 EUR | 97 EUR |
  | Plan once a day | 108 EUR (52 %) | 83 EUR (71 %) |
  | Only store own solar | 138 EUR | 0 EUR |
  | Same hours every day | 7 EUR | 3 EUR |

  With solar panels, the simple rule beat planning once a day. The battery's price is not included.
* **Known weaknesses:** homes and disturbances are synthetic; the ranking is the result, not the euros.
* **Reproduce:** `uv run python research/e1_battery_value.py`
