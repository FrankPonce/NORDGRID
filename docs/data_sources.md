# Data source audit

Checked 2026-12-22. "Show" means on the public site with a credit. "Pass on" means raw series through the REST API, MCP or files.
The decision and its reasons: [ADR-0012](decisions/ADR-0012-real-data-in-public.md).

| Source | Used for | Terms, as stated by the source | Show | Pass on |
|---|---|---|---|---|
| [Fingrid Open Data](https://data.fingrid.fi/en/about) | Demand, generation, flows, capacities, carbon intensity, day-ahead forecasts, reserve prices | CC BY 4.0. Free key; 10,000 requests a day, one per 2 seconds | Yes | Yes |
| [Pörssisähkövahti](https://porssisahkovahti.fi/api) | Finnish prices, day by day, from 2023 | In every response: free to use with attribution and a link, cache at least 15 minutes | Yes | Two days per request |
| [Sähkötin](https://sahkotin.fi/api) | Finnish prices, long periods, and the reserve for the one above | Open API, free for non-commercial use; says Nord Pool owns the price data | Yes | Two days per request |
| [Elpriset just nu.se](https://www.elprisetjustnu.se/elpris-api) | SE1 and SE3 prices | Free for anyone, for anything; asks for a credit | Yes | Two days per request |
| [Hva koster strømmen.no](https://www.hvakosterstrommen.no/strompris-api) | NO4 prices, hourly | Free for anyone, for anything; asks for a credit | Yes | Two days per request |
| [Elering Live](https://dashboard.elering.ee/en/nps/price) | Estonian price, model input | Open API; "based on NordPool data"; no reuse terms found | **No** | **No** |
| [Open-Meteo](https://open-meteo.com/) | Weather forecasts | Data CC BY 4.0; free API for non-commercial use | Yes | Yes |
| [Energy-Charts](https://api.energy-charts.info/) | Private archive on a developer's own computer | FI, SE1, SE3, EE, NO4: private and internal use only. SE4, NO2, DK, DE-LU and others: CC BY 4.0 | **No** | **No** |
| [ENTSO-E Transparency](https://transparency.entsoe.eu/) | Nothing on the public site; optional locally | Free token. Day-ahead prices are reported to be missing from its CC BY list, so reuse needs the owner's consent. Its own documents could not be opened for this check (HTTP 403) | Not cleared | Not cleared |
| Nord Pool | Nothing | Commercial licence. Not bought | | |
| Household consumption (Datahub) | Nothing | Personal data, needs the user's authorisation | | |

## Do you need a key?
No. The site runs without one. Two keys are optional:

* **Fingrid** (newer grid data than the shipped history): sign up at https://data.fingrid.fi/en/, open your profile and copy the
  API key. Locally put `FINGRID_API_KEY=...` in `.env`. On Vercel: Project, Settings, Environment Variables, add
  `FINGRID_API_KEY` as a sensitive variable for Production and Preview, then redeploy.
* **ENTSO-E** (local archive only; it does not settle the right to publish prices): register at https://transparency.entsoe.eu/, ask
  transparency@entsoe.eu for "Restful API access" from the registered address, then generate the token in the account settings and
  put it in `.env` as `ENTSOE_TOKEN=...`. The steps come from third-party guides, since ENTSO-E's help page refused the check.

## Market-model inputs (R2, verified 2026-12-16)
* Fingrid: consumption (124), production (74), wind (75), nuclear (188), hydro (191), district-heat CHP (201),
  industrial CHP (202), reserve/small-scale (205) - 3-minute series stored as hourly means; measured border flows
  FI-SE1 (60), FI-SE3 (61), FI-EE (55), FI-NO (57); official day-ahead capacities (24-27, 112, 115).
* The official NTC datasets for the Swedish borders contain only sporadic zero rows in 2025-2026 (consistent with
  Nordic flow-based market coupling); FI-EE capacities stop in Oct 2026. The model therefore uses a documented proxy
  (99.5th percentile of the previous 30 days of measured flow per direction) where no official value exists.
* Fingrid hourly reserve prices, EUR/MW per hour: [FCR-D up (318)](https://data.fingrid.fi/en/datasets/318) and
  [FCR-D down (283)](https://data.fingrid.fi/en/datasets/283), published 22:45 the day before. CC BY 4.0, shipped with the site.
* Fingrid once-a-day day-ahead forecasts: consumption (165), wind (246), solar (247), published 12:00 EET on D-1
  per the dataset descriptions; stored with `published_at_basis = publication_rule`.
* Day-ahead prices for SE1, SE3, EE and NO4: from the sources above on the public site, from Energy-Charts in a private archive.

## Terrain
* NOAA ETOPO 2022, 60 arc-second, 54-72N 10-33E, via NOAA OceanWatch ERDDAP (2026-12-22). Free to use and redistribute.
  Raw file in git-ignored `data/external/etopo2022/`; the web app ships only the derived grid. Bidding-zone and national
  land borders are simplified by hand and are not survey data.

## Publication timing rules
* Day-ahead (SDAC): gate closure 12:00 CET on D-1; results treated as public from **13:00 Europe/Brussels on D-1**
  (`published_at_basis = auction_rule`), or first-seen time if earlier.
* Fingrid 3-min real-time: interval end + 30 min; settled 15-min series: interval end + 60 min; forecasts: first-seen time (TaseHinta conventions).
* Open-Meteo forecast endpoint: no issue time returned, so the vintage is keyed by retrieval time.

## Open questions
1. Ask Elering whether its Estonian prices may be shown. Until then the model uses them and the site does not show them.
2. Commercial use would need new terms for Sähkötin and Open-Meteo, and a price licence.

## Example prices on the Investment page (checked 2026-12-22)
* Batteries: 11.5 kWh with a 10 kW inverter 6,700 EUR, 15.4 kWh with 10 kW 8,200 EUR installed ([Savon Aurinkosähkö](https://savonaurinkosahko.fi/kotiakku/)).
  The 5 kWh option is our own estimate. Other sellers and guides give [6,000 to 9,000 EUR for 10 kWh](https://selectra.fi/uusiutuva-energia/kotiakku).
* Solar: guides give 1,000 to 1,800 EUR per kWp ([aurinkopaneeliopas](https://aurinkopaneeliopas.com/)), one seller about 860
  ([Uudenmaan Aurinkovoima](https://uudenmaanaurinkovoima.fi/aurinkopaneelien-hinta)). The page uses 1,050 to 1,375.
