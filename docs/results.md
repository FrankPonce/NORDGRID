# What we have found so far

Written 22 December 2026. The site's Research lab page shows the same results from the same files (`research/results/`).
A model counts as better only when the whole 95 % interval of the difference is on its side.

| Question | Answer | Evidence |
|---|---|---|
| Can a market model beat "same price as yesterday"? | Yes: 31.1 against 37.2 EUR/MWh | 2026, untouched by calibration |
| Can we beat Fingrid's demand forecast? | Not shown: 322 against 332 MW, interval includes zero | July-December 2026 |
| Do GRU or liquid networks beat boosted trees? | No clear difference: 327 and 324 against 322 MW | Three seeds each |
| Are 80 % ranges really 80 %? | They held 65 %. Calibrated: 81 % | July-December 2026 |
| Can we forecast small solar? | Yes: 0.128 against 0.331 kWh per site and hour; its 80 % range held 78 % of the hours after calibration, 65 % before | July-December 2026 |
| How much battery value survives uncertainty? | 76 % and 94 % of the maximum with hourly replanning, 52 % and 71 % with one plan a day | Two synthetic homes, 350 days |
| And if it also reacts to its own meter? | 93 % and 96 % of the maximum, by the controller behind the payback figure | The same homes |
| Does a home battery pay back when grid balancing counts? | Usually, but the year decides. An 11.5 kWh, 10 kW battery at €6,700: about 4 years at 2024's prices, 6 to 7 at 2025's; at the last year's, 13 to 15 with solar panels and over 15 without | Three synthetic homes, three years |
| Do solar panels pay back? | Yes, slowly: 18 to 22 years where 6,000 kWh a year is used, 13 to 15 with a heat pump and 18,000 kWh | Two synthetic homes, three years |
| Does the scenario model behave like the market? | Close, but not clearly better than using SE1's price: 15.0 against 16.7 EUR/MWh | 2026 |
| What does Fingrid's CO2 estimate assume per source? | District-heat CHP 265, industry CHP 111, reserve 327, Estonia 428 g/kWh; total reproduced within 2.1 g/kWh | Fitted on 2025, checked on 2026 |

## Three things worth knowing
1. **A plan that knows the future flatters the battery.** The Household page says so beside the saving.
2. **With solar panels, storing your own sun beat a daily plan.** Planning pays only if it is redone through the day.
3. **More advanced networks did not help here.** With one national series and a strong official forecast to correct, trees
   were as good and train in seconds.

## What is missing
Interviews and usability tests, a live record long enough to judge (it starts now that the worker is scheduled), a winter
test for demand, neighbours that respond to scenarios, and real household data.
