# ADR-0014: Grid-balancing income counts in the battery payback, and solar panels get the same comparison

Status: accepted (2026-12-22) · Requirements: PR-03 · Extends ADR-0013

## Problem
Households with a battery can sell standby power to Fingrid through an aggregator. Leaving it out understated what a battery earns.

## Decision
* `year_without_hindsight_v2` counts it by default. Results show both parts, and the payback if balancing paid nothing.
* Product: FCR-D up and down. FCR-N needs an hour of energy each way for every kW, which would take over a home battery.
* One controller decides for both markets, within the power, energy and connection limits. Income is settled afterwards from the
  schedule that was really run, at the lowest offer of the hour's four quarters and the real hourly price.
* Prices: Fingrid Open Data 318 and 283 (CC BY 4.0), shipped with the site. Offers are made from earlier days' prices only.
* `balancing_share` 0.75: aggregators keep [20 to 30 %](https://grivolt.fi/blog/kotiakku-reservimarkkina-2026-elisa-enion-checkwatt-powera-vertailu).
  Availability 0.83, [as reported for Finnish home batteries](https://omawatti.fi/blogit/miksi-kotiakkujen-reservimarkkinatuotot-ovat-romahtaneet-omawatti-kertoo-mita-markkinoilla-on-tapahtunut/).

* Lifetime 15 years by default (12 before): batteries are [usually rated for 6,000 cycles](https://www.energiaeki.fi/aurinkopaneelit/aurinkoakun-kapasiteetti-ja-takuu/),
  about 16 years at one a day. Most warranties end at 10 years.
* The page starts from [packages on sale in September 2026](https://savonaurinkosahko.fi/kotiakku/), which have 10 kW inverters.
  Power decides the balancing income, so the earlier 5 and 6 kW examples halved it.
* **Solar panels** on the same page: the house without panels against the house with them, over 25 years, 0.5 % fade a year and
  60 EUR a year for one new inverter (`upkeep_eur_per_year`). No household tax credit is counted for either.

## Check
Saving in EUR a year (the balancing part in brackets) and payback, from `research/e6_balancing.py`. Homes are synthetic; battery prices are examples.

| Year | Home | 11.5 kWh, 10 kW at €6,700 | 15.4 kWh, 10 kW at €8,200 |
|---|---|---|---|
| 2024 | 6,000 kWh, no solar | 1679 (1614), 4.1 years | 1697 (1618), 5.0 years |
| 2024 | 6,000 kWh, 6 kWp solar | 1797 (1599), 3.8 years | 1837 (1612), 4.6 years |
| 2024 | 18,000 kWh with heat pump, 8 kWp solar | 1805 (1574), 3.8 years | 1894 (1602), 4.5 years |
| 2025 | 6,000 kWh, no solar | 1073 (982), 6.6 years | 1083 (987), 8.1 years |
| 2025 | 6,000 kWh, 6 kWp solar | 1182 (975), 6.0 years | 1224 (988), 7.1 years |
| 2025 | 18,000 kWh with heat pump, 8 kWp solar | 1211 (938), 5.8 years | 1297 (954), 6.7 years |
| last 365 days | 6,000 kWh, no solar | 395 (282), over 15 years | 398 (284), over 15 years |
| last 365 days | 6,000 kWh, 6 kWp solar | 523 (273), 14.7 years | 547 (282), over 15 years |
| last 365 days | 18,000 kWh with heat pump, 8 kWp solar | 582 (249), 12.9 years | 664 (258), 14.1 years |

The page also shows the payback if balancing paid as in 2025, by scaling only that part. For the home with 6 kWp and the smaller
battery this gives 6.3 years; a real replay of 2025 gives 6.0.

An installer reports [226 EUR before fees for January to September 2026](https://savonaurinkosahko.fi/artikkelit/kannattaako-kotiakku/)
from one 15.4 kWh, 10 kW battery at 40 % of its capacity. The replay gives about 280 EUR after the aggregator for a whole year.

A separate linear program that knows every price in advance (hourly, 10 kWh and 5 kW in a home using 40,000 kWh, last 365 days) reaches 360 EUR a year; the
controller's quarter-hour replay with full knowledge reaches 370 and without hindsight 361.

## Solar panels
Saving in EUR a year and payback, for homes without panels before. Same script.

| Year | Home | 4 kWp at €5,500 | 6 kWp at €7,000 | 10 kWp at €10,500 |
|---|---|---|---|---|
| 2024 | 6,000 kWh | 276, 20.9 years | 369, 19.9 years | 530, 20.8 years |
| 2024 | 18,000 kWh with heat pump | 382, 14.9 years | 535, 13.5 years | 771, 14.1 years |
| 2025 | 6,000 kWh | 268, 21.6 years | 355, 20.7 years | 503, 22.0 years |
| 2025 | 18,000 kWh with heat pump | 378, 15.1 years | 522, 13.8 years | 743, 14.6 years |
| last 365 days | 6,000 kWh | 301, 19.1 years | 404, 18.1 years | 582, 18.9 years |
| last 365 days | 18,000 kWh with heat pump | 411, 13.8 years | 572, 12.6 years | 826, 13.1 years |

## Limits
* The price of 1 kW offered both ways all year fell from 297 EUR (2024) to 196 (2025) and 60 (2026). Any payback figure rests on
  what this market does next, and nobody knows that.
* The income is not guaranteed. The battery and inverter must qualify for the reserve, and an aggregator must accept the home.
* A household's offer is assumed to be accepted at the market price and too small to change it.
* Fixed monthly fees, taxes, activation energy and the wear it causes are not counted. The aggregator must allow bill optimisation
  beside the reserve.
