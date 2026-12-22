# Changelog

## Unreleased

### Changed
- **The battery comparison is several times faster.** All sizes are replayed together, and reserve prices load without the rest of the
  grid data. The results are the same.
- Wording: the forecast ledger makes changes detectable, and balancing income needs qualifying equipment and an aggregator.
- **Explore opens on the picture.** The title, one sentence and two buttons over a full-width map; the experiments are a scroll away.
- **The village and the house stand in a landscape.** Uneven grass, asphalt with markings, a stony shore, moving water, pools of lamp
  light and sky reflections; forest beyond the house's price dial. All computed in the browser, no new downloads.
- Small text is about 8 % larger and lighter on every page.
- **Grid balancing counts in the battery's payback.** The battery sells spare power as disturbance reserve (FCR-D) beside lowering
  the bill, within Fingrid's rules and at real hourly prices, after the aggregator's share. The page shows both parts. New setting
  `balancing_share` in the API and MCP; 0 leaves it out. The examples are now packages on sale, with 10 kW inverters, and the default
  lifetime is 15 years instead of 12. The page also shows the payback at 2025's balancing prices (ADR-0014).
- On short price histories the battery verdict says how few days it rests on. On phones the result card is no longer cut off.
- **The solar forecast's range can be trusted more.** Its 80 % range held 65 % of the daylight hours; now 78 % (T20).
- **Battery payback without hindsight.** Every quarter-hour of the last 365 days is replayed. The battery knows only published
  prices, its past week and its meter. Its electronics' own use is counted; wear is no longer subtracted on top of the purchase
  price. This replaces both the 36-day estimate, which was about 40 % too high for the default house, and the slower full-year job.

### Added
- **A one-minute film and slides**, at `/deck`. The film shows the site's own 3D scenes, on published data for 20 March 2026. Behind the slides stand the same 3D models, still; each slide moves the camera to another part of them.
- **Are solar panels worth it?** The Investment page compares sizes of solar roof the way it compares batteries.
- **Guided tour** (`?tour` starts it): the Nordics at night, a drop in Finnish wind, the village that pays the new prices, one house's
  battery plan, and whether the battery is worth its price. It drives the real pages, so every number is computed on the spot.
  Pause, step or leave at any point; with reduced motion it only moves when told to.
- **Only the scene:** one button on every 3D page hides the panels. The finding, the clock and the data label stay.
- **Real data on the public site**, and no longer made-up numbers by default: published prices for Finland, SE1, SE3 and NO4,
  measured demand, generation, flows and carbon intensity, today's and tomorrow's prices, replays from February 2025, and scenarios
  and forecasts built on them. The made-up set is a choice in the header. Sources are credited where their numbers are shown; raw
  prices are limited to two days per request. `NORDGRID_LIVE_DATA=1` gives the same on your own computer, without keys (ADR-0012).
- **One experiment at three scales.** Explore, Simulate and Research replace eight pages. In Simulate, the day, the time, the
  scenario and the example house carry over from market to community to household, and each shows the scenario beside the day as it
  was. Every older address still works.
- Market scenarios reach homes, communities and appliances as a price change (`market_scenario` in the API, MCP and Python client),
  with reproducible ids and an unchanged baseline. A sensitivity test covers the step from hourly model to quarter-hourly prices.
- Moving between scales is one continuous zoom: into the village on the map, then into your own house in the village.
- Finland's towns and roads light up on the market map, as seen from space, and floodlights wash every power station. An illustration,
  labelled as one. The stations stand on the terrain itself, without base plates; the dam is a new model.
- A neighbourhood round the village: painted houses with gardens, birches, street lamps, a sauna by the water and a town behind it.
  Your house has a fixed place in it and is the model of the household view.
- MIT licence.
- Public demo on Vercel (`api/index.py`, `vercel.json`) that runs only on made-up data (`deploy/demo_data.zip`, rebuilt with
  `tools/build_demo_data.py`). Demo servers now credit "synthetic demo data", never a real provider, in every response.
- Saved forecast models run without LightGBM installed: a numpy tree reader with identical output.
- Scenario comparison page: the measured day beside up to four scenarios (price, generation, trade, CO2, household cost), and
  what drove the price against a week earlier. `POST /v1/market/compare`, `GET /v1/market/drivers`.
- Research lab as a full page built from the result files: eight questions with method, limits and command. `GET /v1/lab`.
- Everyday page for homes without solar or a battery: when to run appliances, spot against fixed price, price alerts.
- Community village in 3D: each home on its own plot, cables whose beads show power from neighbours, from the grid and sold,
  a shared square with battery, solar roof and car chargers, a clock for the day and a switch between alone and together.
  Homes can be set up one by one. A table shows the same numbers. Tilt-shift blur, dropped by itself on slow devices.
- Communities can share car chargers and include an apartment building. `POST /v1/community/simulate` takes `shared_chargers`
  and `series` (every home's power per quarter-hour, together and alone).
- Community page: homes alone and together, four ways to split the gain, and who would do better by leaving.
- CO2: Fingrid's intensity series, lowest-CO2 planning, cost against CO2 for a day.
- Alerts with preview, consent, confirmation and retried delivery (app, ntfy, email).
- T19: GRU and closed-form continuous-time networks tested against boosted trees (no clear difference, not used).
- E1: battery value under uncertainty, including hourly replanning.
- Finnish for the overview, everyday and community pages. Automated WCAG 2.1 AA scans of every page.
- Python client (`nordgrid.sdk`), `llms.txt`, model cards, `docs/results.md`.
- Overview page: one question per scale (market, household, investment, forecast, research), each with its current finding.
- Market scenario presets, and what a scenario does to the household's bill: `POST /v1/market/household-impact`, MCP
  `market_household_impact`. No bill is shown when the model runs out of supply, because prices then sit at its ceiling.
- Market map on real terrain (NOAA ETOPO 2022, built by `tools/terrain/build_market_terrain.py`), heights x35.
- Data mode shown on every surface (Replay, Simulation, Forecast, Forecast replay; "Not live"), and a "Demo data" flag from `/v1/health` `synthetic_prices`.
- Research lab shows the demand benchmark (B03); the lead over Fingrid is stated as not statistically clear.

### Fixed
- Clicking a zone's label on the 3D map selects that zone. The click also reached the ground behind the label and undid it.
- A forecast hour without inputs is shown as missing. It used to get an invented flat value.
- 3D scenes prepare their shaders in the background, so the page no longer freezes when the village opens.
- 3D labels no longer lose their first instance or throw when a 3D view is closed.
- The Simulation label appears in the same frame as the simulated numbers.

### Changed
- Demand ranges are calibrated: they held 65 % of the time at a nominal 80 %, now 81 %.
- Household savings say that they assume perfect knowledge, and how much of them a real battery kept in our test.
- Anonymous compute limit is 90 units a minute (was 30). Secondary text is brighter, and larger on phones.
- Control-room redesign of every surface with own Blender models; larger findings, secondary controls under "More settings".
- Opening the site without a hash or day shows the Overview; `Tomorrow` is now `Forecast` (the `#tomorrow` link still works).

### Security
- The web app route could serve files outside the build through an encoded `../` (present since 0.1; the server binds to
  127.0.0.1 by default). Paths are now confined to the build.

### Fixed
- A day whose mean price is negative no longer makes the optimiser unbounded.
- Price source is asked only when a new day can exist, which stops its HTTP 429 refusals.
- Browsers recheck the page after a rebuild instead of showing the previous version.
- Hours without grid data read "no data" instead of 0 MW, averages skip them, and scenarios are held back on such days.
- Every screen opens on the latest day with complete grid data (prices can arrive days before flows).
- Scenario labels compare model with model, and state how far the model is from the published average.
- Sheets take keyboard focus, keep it, close on Escape and return it.
- The receipt's saving uses the service's own figure, so it cannot differ by a cent from the headline.

## 0.9.0 — 2026-12-17 — Day-ahead demand and solar forecasts (T18), benchmark B03, Tomorrow view

### Added
- Point-in-time inputs: Open-Meteo previous_day2 weather vintages (8 Finnish points, 2024-02..), Fingrid 362
  small-scale solar surplus (AV06) stamped available after the 12-day correction window, 2024 demand backfill.
- `nordgrid.forecast`: feature rows from one function for research and live use; leakage test rebuilds them from
  only what was published at each origin (incl. DST). Baselines, ridge, LightGBM (native API, optional `forecast`
  extra) with 10/90 % quantiles and a residual mode.
- `research/t18_forecast.py`: train 2024-03..2025, validate H1 2026, locked test H2 2026 scored once.
  Demand: residual-on-Fingrid LightGBM 322.1 MW MAE vs Fingrid 331.8 (CI includes zero, no superiority claim);
  solar: 0.128 vs naive 0.331 kWh/site-h (−61 %). 80 % intervals under-cover (65-66 %). ADR-0009.
- `GET /v1/grid/forecast?task=demand|solar&day=`, MCP `grid_get_forecast`: p10/p50/p90, Fingrid alongside, weather
  drivers, and the model's locked-test record in every response.
- Benchmark B03 (FI demand) on the prediction ledger: prospective commits within 1 h of the 12:00 origin,
  backtest over the test period (`nordgrid-worker backtest-demand`), scored against Fingrid 124.
- Web "Tomorrow" (`#tomorrow`): a horizon diorama — ridge = median, mist = 80 % range, power line = Fingrid,
  town windows/panels react to the hour, real solar elevation drives sun and light, snow below 0 °C; hour slider;
  flat fan chart + table view.

### Fixed
- Ledger: negative zero hashed as "-0.0" broke `verify_chain` for 6,830 B01 fundamental rows (no content changed);
  values are canonicalised and the legacy form is verified and counted.
- Model cards now record residual mode; a version committed with the broken card is retracted (new append-only
  `retractions` table) and excluded from leaderboards with its reason.

## 0.8.0 — 2026-12-17 — Scene compare, highlight and share links (T15, closes R2)

### Added
- `scene.highlight`: mark up to 5 assets and/or a metric with a plain-text note; presentation only.
- `scene.compare`: two scenes with current runs — cost, savings, peak import, import, battery throughput deltas,
  changed parameters, per-interval cost deltas when both cover the same day.
- Share links (`scene.share`): guarded write (preview -> confirmation bound to exact parameters -> Idempotency-Key),
  frozen snapshot, redacted by default (no consumption, schedule, euro amounts or location), synthetic houses in
  full, user-supplied detail only with explicit `include_details`. Prices only when every source may be
  redistributed. Expiry 1-168 h, owner revocation, audit. HMAC-derived tokens never stored; unknown, tampered,
  expired and revoked links answer identically. ADR-0008.
- REST: `/v1/scenes/{id}/highlight`, `/v1/scenes/compare`, `/v1/scenes/{id}/share/preview`, `/v1/scenes/{id}/share`,
  `/v1/shares`, `/v1/shares/{id}/revoke`, public `/v1/shared/{token}`. MCP: `scene_highlight`, `scene_compare`,
  `scene_share_preview`, `scene_share`, `scene_share_revoke`, `scene_shares_list`.
- Web: `/#shared/<token>` read-only postcard (savings %, equipment, licensed price strip, taped highlight note,
  expiry and redaction notice); dead links say so without revealing whether they existed.
- Runs record `price_source_ids` (licence checks for anything that republishes prices).

## 0.7.0 — 2026-12-17 — Battery showroom (investment, visual)

### Changed
- "Is it worth it" is now a 3D showroom instead of a form: each option is a cabinet stacked from 2.5 kWh modules
  (one power LED per kW) with paper tokens for size, power and quoted price. A coral price line stands at the
  installed price; after comparing, each year's savings stack beside the cabinet using the same yearly cash flows as
  the payback figure (capacity fade, undiscounted), so the pile crossing the line is the payback, and slabs above it
  are profit. Each option carries a verdict flag ("Pays for itself in 8.9 years" / "Doesn't pay back in 12 years,
  at this rate it would take N years", extrapolated by the same rule, capped at 60). CameraControls glides to the
  selected option; the card shows its numbers ("least loss" rather than "best value" when every option loses).
- Phones show one battery at a time with previous/next; a table view keeps every input and result as text.
- Results go stale (and say so) when an option changes after a comparison.

## 0.6.0 — 2026-12-16 — Market map (T14)

### Added
- Market scene service: hourly FI + SE1/SE3/EE/NO4 day-ahead prices, measured interconnector flows (+ = import),
  Finland's generation mix and demand, and the CALIBRATED_V2 reconstruction for a day. REST `GET /v1/market/scene`,
  MCP `market_get_scene`.
- Scenarios: wind, demand, nuclear outage and per-border transfer capacity, bounded inputs, base vs scenario from the
  same model; neighbour prices held fixed (stated in the UI). REST `POST /v1/market/simulate`, MCP `market_simulate`.
- Web `#market`: 3D maquette. Zones are green land tiles whose height and wall colour encode price
  (turquoise -> ivory -> amber -> coral, negative lilac); particle streams per interconnector (density ∝ MW);
  Finland's generation as model plants (nuclear, wind farm, dam, CHP heat/industry, small-scale) sized by MW and
  laid out inside Finland's outline, with vapour/smoke ∝ output and an exact share ring; scenario result as a
  ghost outline; CameraControls glide to a clicked zone. Flat SVG map carries the same data without WebGL.
- Browser tests for the market surface (card and scenario parity with the API, flat map); `?day=` on `#market`.

### Changed
- Synthetic Finland seeding moved to `devtools/fixtures.seed_fi_day` (used by pytest and the e2e server).

## 0.5.0 — 2026-12-16 — Daily market briefing and Power BI export

### Added
- T15: daily market briefing built as structured facts (value, unit, status, source) rendered into text whose every
  number is checked against those facts; REST `/v1/market/briefing`, MCP `market_get_briefing`, worker writes
  `reports/briefings/<day>.md|json` after 14:00 CET, "Market brief" sheet in the web app. Before publication it shows
  the committed forecast, or an indicative fundamental_v2 run labelled as such.
- T16: `nordgrid-worker export` writes a Parquet star schema (fact_price, fact_system, fact_forecast, dim_model,
  dim_source) for Power BI; ~1.46 M rows in 13 MB.
- docs/backlog.md: prioritised list of open items.

## 0.4.0 — 2026-12-16 — Ex-ante fundamental forecast (B01 challenger)

### Added
- `fundamental_v1` / `fundamental_v2`: FI + neighbours zonal dispatch issued at 11:15 CET from information published
  before the origin (Fingrid day-ahead demand/wind/solar forecasts, persisted nuclear/CHP/hydro/neighbour prices).
- v2: price-responsive CHP (must-run + flexible at 40 EUR/MWh) and 7-day hydro budget, chosen among 8 variants on
  2025 only (research/fi_exante_calibrate.py).

### Measured (engine backtest, 2026 = out-of-sample, 348 days)
- fundamental_v2 MAE 31.08 EUR/MWh vs naive_1d 37.21 (CI of difference [-9.7, -2.8]) and mean_7d 37.28;
  RMSE 50.8 vs 61.6; top-10% price intervals 83.0 vs 97.8.
- fundamental_v1 MAE 32.8 but RMSE 90.6: scarcity-price failures from persisted CHP, fixed in v2.
- No prospective (live) record yet: today's window had closed when the model was ready; the worker is not scheduled.

## 0.3.0 — 2026-12-16 — R2 started: fundamental market model (reconstruction stage)

### Added
- T12: Fingrid generation by type, border flows and capacities; Energy-Charts prices for SE1, SE3, EE, NO4 (2025 on).
- T13: zonal economic-dispatch LP with dual prices, congestion, VOLL/spill bounds and hydro energy budgets whose
  duals are water values; Finland + neighbours reconstruction model (ADR-0007).
- T16: 696-day validation (`research/fi_reconstruction.py`).

### Measured (historical reconstruction, diagnostic - uses same-auction neighbour prices)
- MAE 17.75 EUR/MWh vs 19.93 for "FI = SE1" (difference CI [-4.8, +0.6]: not significant), RMSE 35.8 vs 45.2,
  correlation 0.81 vs 0.75. In hours where FI actually decoupled from SE1 (53%): 23.5 vs 37.6.
- Known weakness (v1): predicts decoupling too often (precision 0.63) and over-imports (983 vs 569 MW mean net import).
- v2 (calibrated on 2025, 2026 locked and scored once): MAE 14.99 vs v1 17.52 (CI [-3.95, -1.38]) and vs FI = SE1
  16.72 (CI [-5.0, +1.3], not significant); decoupling share 49.8% vs actual 51.3%; net-import correlation 0.88.
- Also: TaseHinta scored on its October test month (MAE 25.66; ~12% better than "imbalance = spot" over 93 days);
  imbalance persistence baselines (research/).

## 0.2.0 — 2026-12-16 — R1 gaps closed

### Fixed
- **Root cause of intermittent freezes**: HiGHS's native thread pool blocked Python thread creation on Windows
  (test suite hung in ~1 of 2 runs; consistent with the earlier API stall). Solver now uses `highspy` with
  `threads=1`: 8/8 clean runs, solves 2x faster, identical results (ADR-0006).
- Investment runs now store the list of skipped days (it was added only to the response).
- Jobs run in the submitter's context, so their results stay owned by the submitter.

### Added
- Fingrid ingestion live with verified dataset IDs/units/licence; settled series backfilled from 2025-01-01.
- Full-year investment replay as a cancellable background job, with UI progress.
- Access control: bearer tokens (hash-only), scopes, tenant isolation, guarded idempotent profile writes, audit log,
  `nordgrid-admin` CLI.
- Playwright browser tests (8) in Edge/Chromium, `?day=` deep links, API logs to a rotating file.
- Tests: 33 Python (incl. access + concurrency) + 8 browser.

## 0.1.0 — 2026-12-16 — R0 + R1 vertical slice

### Added
- Data: SQLite point-in-time store with revisions, raw payload archive (gzip + SHA-256), source licence registry.
  Energy-Charts FI day-ahead prices archived 2023-01-01 → 2026-12-17 (no gaps); Open-Meteo vintages hourly.
  ENTSO-E A44 parser and Fingrid adapter ready, blocked on credentials.
- Continuous evaluation: B01 FI day-ahead price benchmark; immutable, hash-chained prediction ledger; prospective
  issuance before gate closure; chronological backtest; scoring; daily reports; worker CLI + Windows scheduler +
  compose service.
- Domain: tariff ledger, battery MILP (HiGHS), independent checker, four baselines, synthetic load/solar, CSV import,
  rolling backtest, investment comparison (NPV, payback, break-even, sensitivity), deterministic explanations.
- Agent gateway: REST `/v1` with canonical envelope and typed errors; MCP server with 13 tools and 2 resources;
  headless example client.
- Web: React Three Fiber diorama with solver-driven flows and battery fill, timeline/price ribbon, inspector,
  accessible 2D table view, "Should I buy a battery?" sheet, forecast benchmark Lab.

### Measured (not targets)
- 96-interval household MILP: ~0.12 s on the development laptop.
- B01 backtest, 1,081 delivery days 2024-01-01 → 2026-12-17 (57,771 scored intervals per model), MAE €/MWh:
  naive_1d 36.66, mean_7d 37.19, naive_7d 46.99. Prospective track started 2026-12-16; no live scores yet.
- Tests: 27 passing (`uv run pytest`).

### Fixed during the milestone
- Scoring query was O(n²) (range scan per prediction); now index-ordered `LIMIT 1` (173k rows in ~14 s).
- API readers no longer take the SQLite write lock at start-up; long jobs commit in batches.
- Energy-Charts 429s during backfill: incomplete chunks are re-fetched at 6 s spacing.
