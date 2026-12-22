# Data source audit (roadmap T01)

Checked 2026-12-16. "Verified" means observed in this session; everything else is stated as unverified.

| Source | Data | Access | Verified status | Licence / redistribution | Used for |
|---|---|---|---|---|---|
| Energy-Charts API (Fraunhofer ISE) | FI day-ahead prices, 15-min since 2025-10-01, hourly before | Keyless | **Verified**: archived 2023-01-01 → today with no hourly gaps (8,760 / 8,784 / 8,760 h for 2023–2025). Returns HTTP 429 at ~1 req/s; backfill paced at 6 s | Payload `license_info`: private and internal use only; external or commercial use prohibited; market data licensing via original providers (EPEX/Nord Pool) | Local prototype + archive. **Blocks public real-data release.** |
| ENTSO-E Transparency | Day-ahead prices (A44), generation, load | Token required | Endpoint returns 401 without token. Parser implemented and unit-tested on a hand-written A44/A03 document | Registration required; reuse terms and price ownership unverified | Primary price source once `ENTSOE_TOKEN` is set |
| Fingrid Open Data | Consumption (124), wind (75), imbalance price (319), consumption/wind forecasts (165/245), real-time series (181, 188, 191, 193, 194, 177) | API key (in git-ignored `.env`) | **Verified 2026-12-16**: metadata for every dataset fetched with the key (names, units, 15-min/3-min resolution). Settled series backfilled from 2025-01-01 (~68.5k quarter-hours each; imbalance price 63.1k) with no errors | **Creative Commons Attribution** per each dataset's metadata | B02–B04 inputs; forecast vintages collected live only (the API keeps only the final revision, so history would leak) |
| Open-Meteo forecast API | Hourly temp, wind 100 m, shortwave, cloud for 4 FI points | Keyless | **Verified**: vintages archived hourly | Data CC BY 4.0; free tier non-commercial only | Weather vintages (retrieval-time keyed) |
| Open-Meteo Single Runs API | Archived NWP runs with true init time | Keyless | Used by TaseHinta; not yet integrated here | CC BY 4.0 | Planned: leak-free weather features |
| Household consumption (Datahub / meters) | Real consumption | Needs user authorisation | Not accessed | Personal data | Synthetic profiles + user CSV instead |
| Nord Pool directly | Day-ahead prices | Commercial licence | Not accessed | Commercial | Needed before public/commercial launch |

## Market-model inputs (R2, verified 2026-12-16)
* Fingrid: consumption (124), production (74), wind (75), nuclear (188), hydro (191), district-heat CHP (201),
  industrial CHP (202), reserve/small-scale (205) - 3-minute series stored as hourly means; measured border flows
  FI-SE1 (60), FI-SE3 (61), FI-EE (55), FI-NO (57); official day-ahead capacities (24-27, 112, 115).
* The official NTC datasets for the Swedish borders contain only sporadic zero rows in 2025-2026 (consistent with
  Nordic flow-based market coupling); FI-EE capacities stop in Oct 2026. The model therefore uses a documented proxy
  (99.5th percentile of the previous 30 days of measured flow per direction) where no official value exists.
* Fingrid once-a-day day-ahead forecasts: consumption (165), wind (246), solar (247), published 12:00 EET on D-1
  per the dataset descriptions; stored with `published_at_basis = publication_rule`.
* Energy-Charts day-ahead prices for SE1, SE3, EE and NO4 (same internal-use licence as FI prices), 2025-01-01 onward.

## Terrain
* NOAA ETOPO 2022, 60 arc-second, 54-72N 10-33E, via NOAA OceanWatch ERDDAP (2026-12-22). Free to use and redistribute.
  Raw file in git-ignored `data/external/etopo2022/`; the web app ships only the derived grid. Bidding-zone and national
  land borders are simplified by hand and are not survey data.

## Publication timing rules
* Day-ahead (SDAC): gate closure 12:00 CET on D-1; results treated as public from **13:00 Europe/Brussels on D-1**
  (`published_at_basis = auction_rule`), or first-seen time if earlier.
* Fingrid 3-min real-time: interval end + 30 min; settled 15-min series: interval end + 60 min; forecasts: first-seen time (TaseHinta conventions).
* Open-Meteo forecast endpoint: no issue time returned, so the vintage is keyed by retrieval time.

## Blockers for the product owner
1. Register for **ENTSO-E** and set `ENTSOE_TOKEN` (Fingrid is done: key read from the git-ignored `.env`).
2. Decide the price-redistribution route for a public demo (Nord Pool licence, or ENTSO-E terms review).
3. Open-Meteo commercial subscription if NORDGRID is sold (installer/retailer use case).
