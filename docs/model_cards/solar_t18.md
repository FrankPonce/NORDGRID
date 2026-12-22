# Small-scale solar fed to the grid, day ahead (`t18_solar`)

* **Use:** hourly surplus per small solar site in Finland.
* **Not for:** the output of one particular roof. Energy that homes use themselves is not in the data.
* **How it works:** LightGBM on weather forecasts issued 48 h ahead, sun position and calendar.
* **Result, 1 July to 14 December 2026:** mean absolute error 0.128 kWh per site and daylight hour, repeating last week
  0.331. The whole 95 % interval of the difference is below zero.
* **Known weaknesses:** the 80 % range is not calibrated yet and holds about 66 % of the time. The test has no spring.
* **Reproduce:** `research/t18_forecast.py`
