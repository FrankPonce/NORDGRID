# Finnish demand, day ahead (`t18_demand`)

* **Use:** hourly demand forecast with an 80 % range (benchmark B03).
* **Not for:** balancing or operational decisions. Fingrid publishes the official forecast.
* **How it works:** LightGBM learns the error of Fingrid's own day-ahead forecast. Separate models give the 10 % and 90 %
  edges, which are then widened by 137 MW and 159 MW (conformal calibration on January-June 2026).
* **Inputs at 12:00 Helsinki the day before:** Fingrid's forecast, weather forecasts issued 48 h ahead, calendar, lagged
  demand. Tests rebuild every feature from what was published at that time.
* **Result, 1 July to 14 December 2026:** mean absolute error 322 MW, Fingrid 332 MW. The interval of the difference
  (-21.7 to +1.5) includes zero, so **no lead over Fingrid is claimed**.
* **Ranges:** held 65 % before calibration and 81 % after, and became 41 % wider.
* **Tried and not used:** GRU (327 MW) and closed-form continuous-time network (324 MW), three seeds each. Neither differs
  clearly from the trees.
* **Known weaknesses:** the test has no January-March. Before Fingrid publishes at noon the model has no base to correct.
* **Reproduce:** `research/t18_forecast.py`, `research/t19_residual.py`
