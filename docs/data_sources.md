# Data source audit (roadmap T01)

Checked 2026-12-16. "Verified" means observed in this session; everything else is stated as unverified.

| Source | Data | Access | Verified status | Licence / redistribution | Used for |
|---|---|---|---|---|---|
| Energy-Charts API (Fraunhofer ISE) | FI day-ahead prices, 15-min since 2025-10-01, hourly before | Keyless | **Verified**: archived 2023-01-01 → today with no hourly gaps (8,760 / 8,784 / 8,760 h for 2023–2025). Returns HTTP 429 at ~1 req/s; backfill paced at 6 s | Payload `license_info`: private and internal use only; external or commercial use prohibited; market data licensing via original providers (EPEX/Nord Pool) | Local prototype + archive. **Blocks public real-data release.** |
| ENTSO-E Transparency | Day-ahead prices (A44), generation, load | Token required | Endpoint returns 401 without token. Parser implemented and unit-tested on a hand-written A44/A03 document | Registration required; reuse terms and price ownership unverified | Primary price source once `ENTSOE_TOKEN` is set |
| Fingrid Open Data | Consumption, wind, nuclear, hydro, frequency, flows, forecasts, balancing | API key required | Returns 401 without key. Dataset IDs taken from TaseHinta, which used them against the live API (181, 188, 177, 193, 191, 192, 194) | CC BY 4.0 per Fingrid (re-verify at registration). Brief: 10,000 req/day, ≥2 s spacing | B02–B04 (blocked) |
| Open-Meteo forecast API | Hourly temp, wind 100 m, shortwave, cloud for 4 FI points | Keyless | **Verified**: vintages archived hourly | Data CC BY 4.0; free tier non-commercial only | Weather vintages (retrieval-time keyed) |
| Open-Meteo Single Runs API | Archived NWP runs with true init time | Keyless | Used by TaseHinta; not yet integrated here | CC BY 4.0 | Planned: leak-free weather features |
| Household consumption (Datahub / meters) | Real consumption | Needs user authorisation | Not accessed | Personal data | Synthetic profiles + user CSV instead |
| Nord Pool directly | Day-ahead prices | Commercial licence | Not accessed | Commercial | Needed before public/commercial launch |

## Publication timing rules
* Day-ahead (SDAC): gate closure 12:00 CET on D-1; results treated as public from **13:00 Europe/Brussels on D-1**
  (`published_at_basis = auction_rule`), or first-seen time if earlier.
* Fingrid 3-min real-time: interval end + 30 min (TaseHinta convention), or first-seen time.
* Open-Meteo forecast endpoint: no issue time returned, so the vintage is keyed by retrieval time.

## Blockers for the product owner
1. Register for **ENTSO-E** and **Fingrid** keys; set `ENTSOE_TOKEN`, `FINGRID_API_KEY` in the environment.
2. Decide the price-redistribution route for a public demo (Nord Pool licence, or ENTSO-E terms review).
3. Open-Meteo commercial subscription if NORDGRID is sold (installer/retailer use case).
