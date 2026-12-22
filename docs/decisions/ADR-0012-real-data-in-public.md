# ADR-0012: Real data on the public site

Date: 2026-12-22. Status: accepted.

## Context
The public site ran on made-up numbers, because the price source used in development (Energy-Charts) allows Finnish prices
for private and internal use only. That restriction belongs to that provider and those zones, not to every source.

## Decision
1. **Real data is the default.** The made-up set stays as a choice: `?data=demo`, or the data chip in the header.
2. **Each source is used within its own terms** ([data sources](../data_sources.md)). `redistribution` gains the value
   `display`: may be shown with a credit, is not passed on in bulk.
3. **Showing and passing on are separate rights.** Where prices come from `display` sources, `/v1/market/prices` and the
   MCP tool return at most two days per request. Charts, replays, scenarios and simulated results are not limited. The full
   series is one link away, at the source.
4. **Estonia's price is used, not shown.** Elering's API is open, but states no terms for republishing. The model reads it; the
   API returns no value and gives the reason. If Elering confirms reuse, removing one line shows it.
5. **Grid data ships with the site**: Fingrid history and Open-Meteo forecasts, both CC BY 4.0, in `deploy/grid_history.npz`
   (0.8 MB). With `FINGRID_API_KEY` set, newer days are fetched on demand; without it the grid data ends where the file ends.
   Prices are never written to a file in the repository.
6. **Gaps stay gaps.** A failed source leaves missing values, with a retry after a minute. Nothing falls back to made-up data.

## Load on the sources
A complete day is fetched once per server instance, an incomplete one at most every 15 minutes, a year in one request. Shared
caches keep the public answers for 15 minutes. Fingrid gets one request per 2 seconds and one request covers all series of a day.

## Checked
For six days between March 2025 and December 2026, including both clock changes, the inputs from these sources were compared
with the archive. Finnish prices differ by at most 0.08 EUR/MWh (the service rounds), and the modelled price is identical on
five days and within 0.2 EUR/MWh on the sixth, a clock-change day.

## Risk that remains
The exchanges may claim rights in the underlying auction results. The site relies on services that state their own permission for
public use, credits them, and does not republish the series. If a service changes its terms, remove it in `data/live.py`.
