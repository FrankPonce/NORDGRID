<div align="center">

<a href="https://nord-grid.vercel.app"><img src="docs/images/banner.jpg" alt="NORDGRID. Understand energy. Simulate decisions. A miniature village at night, with homes sharing power over glowing cables." width="100%"></a>

<br>

[![Live demo](https://img.shields.io/badge/live%20demo-nord--grid.vercel.app-22e1cf?style=for-the-badge&labelColor=070b10)](https://nord-grid.vercel.app)
[![CI](https://img.shields.io/github/actions/workflow/status/FrankPonce/NORDGRID/ci.yml?branch=main&style=for-the-badge&label=CI&labelColor=070b10&color=22e1cf)](https://github.com/FrankPonce/NORDGRID/actions/workflows/ci.yml)
![Status](https://img.shields.io/badge/status-live%20research%20project-f5a83b?style=for-the-badge&labelColor=070b10)
<br>
![Python](https://img.shields.io/badge/python-3.12%20·%20FastAPI%20·%20HiGHS-e8eef3?style=for-the-badge&logo=python&logoColor=22e1cf&labelColor=070b10)
![React](https://img.shields.io/badge/react%2019-three.js-e8eef3?style=for-the-badge&logo=react&logoColor=22e1cf&labelColor=070b10)
![MCP](https://img.shields.io/badge/MCP-39%20tools-e8eef3?style=for-the-badge&labelColor=070b10)
[![Licence](https://img.shields.io/badge/licence-MIT-e8eef3?style=for-the-badge&labelColor=070b10)](LICENSE)
![Languages](https://img.shields.io/badge/english-suomi-e8eef3?style=for-the-badge&labelColor=070b10)

[**▶ Live demo**](https://nord-grid.vercel.app) · [**Film**](https://nord-grid.vercel.app/deck/nordgrid-film.mp4) · [**Slides**](https://nord-grid.vercel.app/deck) · [**Overview**](#-overview) · [**In numbers**](#-in-numbers) · [**What you can ask**](#-what-you-can-ask) · [**Results**](#-results) · [**How it works**](#%EF%B8%8F-how-it-works) · [**Quickstart**](#-quickstart) · [**For agents**](#-for-agents-and-scripts) · [**Repo map**](#%EF%B8%8F-repository-map) · [**Data**](#-data-and-credits)

</div>

---

## 🎯 Overview

NORDGRID is an interactive laboratory for the Nordic power system. Switch off a nuclear reactor, and it models the new
electricity price in Finland, what that does to a village sharing solar and batteries, and what it adds to one house's bill.
Ask whether a battery or a solar roof is worth buying, and it replays a year of real prices for your house to find out.

<a href="https://nord-grid.vercel.app/deck/nordgrid-film.mp4"><img src="docs/images/film.jpg" alt="Play the one-minute film" width="100%"></a>

Watch the [one-minute film](https://nord-grid.vercel.app/deck/nordgrid-film.mp4), step through the [slides](https://nord-grid.vercel.app/deck),
or take the [guided tour](https://nord-grid.vercel.app/?tour) of the site itself.

You see it as one continuous zoom: from a 3D map of the Nordics lit by its prices, into a village at night, into your own
house. Underneath are a market model, a battery controller that earns from both the electricity and the grid-balancing market,
forecasts tested against Finland's grid operator, and an API that gives people, programs and AI agents the same numbers.

> *Understand energy. Simulate decisions.*

| | |
|---|---|
| **Problem** | Power prices now change every 15 minutes, and advice about batteries, solar and contracts rarely shows its assumptions or how often it has been right. |
| **Approach** | Model the market, the forecasts and the home in one place. Find the best plan with a solver, check it with separate code, and show the assumptions beside the result. |
| **The twist** | People, the REST API and AI agents call the same services, so all three get the same numbers. |
| **Live** | [nord-grid.vercel.app](https://nord-grid.vercel.app), on real data: published prices, and measured demand, generation, flows and carbon intensity. A made-up demo set is one click away. |
| **Status** | Deployed and tested on every push. A research project, advisory only: it controls no devices, and the savings it shows are simulations. |
| **Built by** | [Frank Ponce](https://github.com/FrankPonce) · [frankponce.dev](https://frankponce.dev) |
| **Stack** | Python 3.12 · FastAPI · HiGHS (LP and MILP) · LightGBM · SQLite · MCP · React 19 · TypeScript · React Three Fiber · Blender · Playwright · uv · Vercel |

| The market on real terrain | One house, one day |
|---|---|
| [![Market page: zone prices and flows between Finland, Sweden, Norway and Estonia on a 3D map](docs/images/market.jpg)](https://nord-grid.vercel.app/#simulate/market) | [![Household page: a 3D house inside a ring of the day's prices, showing when to charge the battery](docs/images/home.jpg)](https://nord-grid.vercel.app/#simulate/household) |
| **A village that shares** | **What if the wind doubled?** |
| [![Community page: six homes at night sharing a battery, solar roof and car chargers](docs/images/village-evening.jpg)](https://nord-grid.vercel.app/#simulate/community) | [![Market scenario: twice the wind, with the new prices and the effect on one house's bill](docs/images/scenario.jpg)](https://nord-grid.vercel.app/?wind=200#simulate/market) |
| **Do a battery or solar panels pay back?** | **What the research says** |
| [![Investment page: three battery sizes compared, with the years each takes to pay for itself](docs/images/showroom.jpg)](https://nord-grid.vercel.app/#simulate/household/investment) | [![Research page: experiments with their answers](docs/images/lab.jpg)](https://nord-grid.vercel.app/#research) |

<sub>Screenshots use synthetic demo data, except Research, whose results are real. The film and slides use the live site's data. Voice and music: ElevenLabs. Terrain: NOAA ETOPO 2022.</sub>

---

## 🔢 In numbers

| | |
|---:|---|
| **1.5 million** | measurements in the archive, each stamped with the time it became public: prices since 2023, the Finnish grid since 2024 |
| **277,000** | forecast values scored against what really happened, over up to three years |
| **5** | price areas on the map: Finland, northern and central Sweden, northern Norway and Estonia |
| **35,040** | quarter-hours replayed for every battery you compare: a full year, in which it never sees the future |
| **8** | battery strategies replayed for two synthetic homes over 350 days of real prices, without one broken constraint |
| **Under 50 ms** | to find the best battery plan for a day, at quarter-hour steps |
| **47 and 39** | REST endpoints and MCP tools, on the same services as the web app |
| **243** | automated tests: 175 in Python and 68 in a real browser, with accessibility scans |
| **18** | 3D models, all generated by code in Blender, on measured terrain |

---

## 🔎 What you can ask

| Where | Question | What you get |
|---|---|---|
| 🧭&nbsp;**Explore** | What if the wind stopped, a reactor went offline, or I bought a battery? | Three guided experiments with their findings, any past day, and the day-ahead forecast beside Fingrid's own |
| 🗺️&nbsp;**Simulate:&nbsp;market** | Why is electricity expensive, and what would change that? | Prices and flows by zone; change wind, nuclear, demand or borders and see the modelled price, CO₂ and household bill. Compare up to four scenarios side by side |
| 🏘️&nbsp;**Simulate:&nbsp;community** | What if homes shared their solar and batteries? | A 3D village you build yourself, run alone or together, with four ways to split the gain |
| 🏠&nbsp;**Simulate:&nbsp;household** | How can I cut my electricity bill? | An optimal schedule for solar and battery, the cheapest hours for appliances, and spot against fixed price |
| 💶&nbsp;**Simulate:&nbsp;investment** | Is a battery or a solar roof worth buying? | Payback for the sizes and prices you were quoted, from lower bills and grid-balancing income, at last year's balancing prices and at 2025's |
| 🧪&nbsp;**Research** | How far can you trust this? | Every experiment with its answer, method, limits and the command that reproduces it |

---

## 📊 Results

Measured on periods the models had not been fitted to. A model counts as better only when the whole 95 % interval of the
difference is on its side.

| Question | Result | Compared with |
|---|---:|---|
| Day-ahead price, average error | **31.1 €/MWh** | 37.2 for "same price as yesterday" |
| Small solar, average error per site and hour | **0.128 kWh** | 0.331 for the baseline |
| How often the 80 % demand range holds, after calibration | **81 %** | 65 % before |
| National demand, average error | 322 MW | 332 for Fingrid's forecast; too close to call |
| Battery value kept without knowing the future | **93 % and 96 %** | 52 % and 71 % with one plan a day |
| Payback of an 11.5 kWh, 10 kW battery at €6,700, home with solar | **3.8 and 6.0 years** at 2024 and 2025 prices | 14.7 at the last 12 months' prices |
| Payback of 6 kWp of solar at €7,000 | **12.6 years** with a heat pump and 18,000 kWh a year | 18.1 in a home using 6,000 kWh |
| Fingrid's CO₂ intensity, rebuilt from its sources | **within 2.1 g/kWh** | Fingrid's published series |

The battery's payback swings because the market it earns from does. Keeping 1 kW on standby in both directions all year paid about
€297 in 2024, €196 in 2025 and €60 in 2026, before the aggregator's share. The income is not guaranteed: it takes a battery and
inverter that qualify for the reserve, and a contract with an aggregator.

<sub>Homes are synthetic, prices are real, and paybacks are simulations. "Value kept" covers two homes over 350 days. The payback
home uses 6,000 kWh a year and has 6 kWp of solar; the solar row uses the last 12 months' prices. Periods, methods and limits: [docs/results.md](docs/results.md)
and the [model cards](docs/model_cards).</sub>

---

## ⚙️ How it works

```mermaid
flowchart LR
  S["Fingrid · price sources · Open-Meteo"] --> D[("Point-in-time archive")]
  D --> M["Market model"]
  D --> F["Forecasts, scored every day"]
  M --> V["Shared services"]
  F --> V
  O["Home and community optimiser"] --> C["Independent checker"] --> V
  V --> W["Web app"]
  V --> R["REST API and Python client"]
  V --> A["MCP server"]
```

- **A market you can change.** A linear program meets Finland's demand from its power plants and the cables to four neighbouring
  areas. The price comes out of the solution, so removing a reactor or doubling the wind changes it for a reason you can trace.
  Neighbours' prices are inputs and stay as they were.
- **The best plan, checked.** A mathematical solver schedules batteries, cars, appliances and whole villages for the lowest cost.
  Separate code then checks every physical limit.
- **Payback without hindsight.** The battery decides from published prices, its past week and its own meter. It weighs the bill against
  standing by for Fingrid's disturbance reserve, within Fingrid's power and energy rules, and is paid the real hourly price. On a
  test home, a separate optimisation of the same year came within 3 % ([ADR-0014](docs/decisions/ADR-0014-grid-balancing-income.md)).
- **One experiment, three scales.** A market scenario carries into the village and the house with the same day and settings, and
  an id that reproduces it. The link runs one way, and a sensitivity test shows how much its approximation matters.
- **Forecasts tested without peeking.** A model sees only what was public at the time. Live predictions are stored before the
  market closes and scored later. Each record carries the hash of the one before it, so changing an old one shows.
- **Built for agents too.** An AI agent can run the same scenarios through MCP, and each answer carries its sources, units,
  assumptions and warnings.
- **Fair sharing.** Neighbours can split the gain from a shared battery four ways, and every split adds up to the same total.
- **For everyone.** English and Finnish, phone to desktop. The 3D views have a table or flat view, and pages are scanned for
  WCAG 2.1 AA in CI.

The reasoning behind the design is in the [decision records](docs/decisions), the equations in the [methodology](docs/methodology.md).

---

## 🚀 Quickstart

You need [uv](https://docs.astral.sh/uv/) and Node 22. This runs the whole app on real data, with no keys:

```bash
git clone https://github.com/FrankPonce/NORDGRID && cd NORDGRID
uv sync
npm --prefix apps/web ci
npm --prefix apps/web run build
NORDGRID_LIVE_DATA=1 uv run nordgrid-api   # open http://localhost:8000
```

For your own archive, scheduled forecasts, access tokens and tests, see [docs/operations.md](docs/operations.md).

---

## 🤖 For agents and scripts

The MCP server has 39 tools and 3 prompts. Start it with `uv run nordgrid-mcp`, or add it to an MCP client:

```json
{ "mcpServers": { "nordgrid": { "command": "uv", "args": ["run", "--project", "/path/to/NORDGRID", "nordgrid-mcp"] } } }
```

From Python, with the API running (`uv run nordgrid-api`) and prices archived:

```python
from nordgrid.sdk import Client

client = Client("http://127.0.0.1:8000")
print(client.compare_scenarios([{"label": "Calm", "wind_scale": 0.25}], day="2026-12-10"))
```

---

## 🗂️ Repository map

| Path | What is in it |
|---|---|
| [`src/nordgrid/domain`](src/nordgrid/domain) | Market model, optimiser, community solver, tariffs, independent checker |
| [`src/nordgrid/data`](src/nordgrid/data) | Point-in-time store and source adapters |
| [`src/nordgrid/forecast`](src/nordgrid/forecast), [`src/nordgrid/eval`](src/nordgrid/eval) | Demand and solar models; benchmarks, prediction ledger, scoring worker |
| [`src/nordgrid/services`](src/nordgrid/services) | The one layer of business logic, shared by everything below |
| [`src/nordgrid/api`](src/nordgrid/api), [`mcp`](src/nordgrid/mcp), [`sdk`](src/nordgrid/sdk) | REST API, MCP server, Python client |
| [`apps/web`](apps/web) | The web app, in English and Finnish |
| [`research`](research) | Experiments and their result files; the Research page is built from these |
| [`tools`](tools) | Blender models, terrain and demo data, all built from code |
| [`docs`](docs) | [Results](docs/results.md) · [methodology](docs/methodology.md) · [decisions](docs/decisions) · [data sources](docs/data_sources.md) · [backlog](docs/backlog.md) · [changelog](CHANGELOG.md) |

---

## 🔐 Data and credits

- **Fingrid Open Data** (CC BY 4.0): demand, generation, flows, CO₂ and reserve prices. **Open-Meteo** (CC BY 4.0): weather.
- **Prices on the public site:** [Pörssisähkövahti](https://porssisahkovahti.fi/), [Sähkötin](https://sahkotin.fi/),
  [Elpriset just nu.se](https://www.elprisetjustnu.se/) and [Hva koster strømmen.no](https://www.hvakosterstrommen.no/). Their terms
  allow showing the prices; for long series, ask them. What each source allows: [data sources](docs/data_sources.md).
- **Terrain:** NOAA ETOPO 2022. **3D models:** made for this project in Blender.
- Some Fingrid and Open-Meteo conventions come from the MIT-licensed TaseHinta project (Team EDISS #1, Since AI 2026).
- **Licence:** [MIT](LICENSE) for the code, documentation and 3D models. Data keeps its providers' terms.
