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

[**▶ Live demo**](https://nord-grid.vercel.app) · [**Overview**](#-overview) · [**In numbers**](#-in-numbers) · [**What you can ask**](#-what-you-can-ask) · [**Results**](#-results) · [**How it works**](#%EF%B8%8F-how-it-works) · [**Quickstart**](#-quickstart) · [**For agents**](#-for-agents-and-scripts) · [**Repo map**](#%EF%B8%8F-repository-map) · [**Data**](#-data-and-credits)

</div>

---

## 🎯 Overview

NORDGRID is an interactive laboratory for the Nordic power system. Switch off a nuclear reactor, and it models the new
electricity price in Finland, what that does to a village sharing solar and batteries, and what it adds to one house's bill.

**[Take the two-minute tour](https://nord-grid.vercel.app/?tour)**, or explore on your own.

You see it as one continuous zoom: from a 3D map of the Nordics lit by its prices, into a village at night, into your own
house. Behind the picture are a market model, a battery optimiser, forecasts tested against Finland's grid operator, and an
API that gives people, programs and AI agents the same numbers.

> *Understand energy. Simulate decisions.*

| | |
|---|---|
| **Problem** | Power prices now change every 15 minutes, and advice about batteries, solar and contracts rarely shows its assumptions or how often it has been right. |
| **Approach** | Model the market, the forecasts and the home in one place. Solve each decision exactly, check the plan with separate code, and show the assumptions beside the result. |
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
| **Does a battery pay back?** | **What the research says** |
| [![Investment page: three battery sizes compared, with none of them paying back](docs/images/showroom.jpg)](https://nord-grid.vercel.app/#simulate/household/investment) | [![Research page: experiments with their answers](docs/images/lab.jpg)](https://nord-grid.vercel.app/#research) |

<sub>Screenshots use synthetic demo data, except Research, whose results are real. Terrain: NOAA ETOPO 2022.</sub>

---

## 🔢 In numbers

| | |
|---:|---|
| **1.4 million** | measurements in the archive, each stamped with the time it became public: prices since 2023, the Finnish grid since 2024 |
| **277,000** | forecast values scored against what really happened, over up to three years |
| **5** | price areas on the map: Finland, northern and central Sweden, northern Norway and Estonia |
| **8** | battery strategies replayed for two synthetic homes over 350 days of real prices, without one broken constraint |
| **Under 50 ms** | to find the best battery plan for a day, at quarter-hour steps |
| **47 and 39** | REST endpoints and MCP tools, on the same services as the web app |
| **206** | automated tests: 146 in Python and 60 in a real browser, with accessibility scans |
| **18** | 3D models, all generated by code in Blender, on measured terrain |

---

## 🔎 What you can ask

| Where | Question | What you get |
|---|---|---|
| 🧭&nbsp;**Explore** | What if the wind stopped, a reactor went offline, or I bought a battery? | Three guided experiments with their findings, any past day, and the day-ahead forecast beside Fingrid's own |
| 🗺️&nbsp;**Simulate:&nbsp;market** | Why is electricity expensive, and what would change that? | Prices and flows by zone; change wind, nuclear, demand or borders and see the modelled price, CO₂ and household bill. Compare up to four scenarios side by side |
| 🏘️&nbsp;**Simulate:&nbsp;community** | What if homes shared their solar and batteries? | A 3D village you build yourself, run alone or together, with four ways to split the gain |
| 🏠&nbsp;**Simulate:&nbsp;household** | How can I cut my electricity bill? | An optimal schedule for solar and battery, the cheapest hours for appliances, spot against fixed price, and whether a battery pays back |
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
| Battery value kept without knowing the future, replanning hourly | **76 % and 94 %** | 52 % and 71 % with one plan a day |
| Fingrid's CO₂ intensity, rebuilt from its sources | **within 2.1 g/kWh** | Fingrid's published series |

<sub>Battery values are for two synthetic homes over 350 days. Periods, methods and limits: [docs/results.md](docs/results.md)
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
- **The best plan, proven.** Batteries, cars, appliances and whole villages are scheduled by a mathematical solver, which finds
  the optimum and not just a good guess. Separate code then checks every physical limit.
- **One experiment, three scales.** A market scenario carries into the village and the house with the same day and settings, and
  an id that reproduces it. The link runs one way, and a sensitivity test shows how much its approximation matters.
- **Forecasts tested without peeking.** A model sees only what was public at the time. Live predictions are stored before the
  market closes, chained by hash so they cannot be edited, and scored later.
- **Built for agents too.** An AI agent can run the same scenarios through MCP, and each answer carries its sources, units,
  assumptions and warnings.
- **Fair sharing.** The gain from a shared battery can be split four ways, and every split adds up to the same total.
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

- **Fingrid Open Data** (CC BY 4.0): demand, generation, flows and CO₂. **Open-Meteo** (CC BY 4.0): weather.
- **Prices on the public site:** [Pörssisähkövahti](https://porssisahkovahti.fi/), [Sähkötin](https://sahkotin.fi/),
  [Elpriset just nu.se](https://www.elprisetjustnu.se/) and [Hva koster strømmen.no](https://www.hvakosterstrommen.no/). Shown with
  their permission; for long price series, ask them. What each source allows: [data sources](docs/data_sources.md).
- **Terrain:** NOAA ETOPO 2022. **3D models:** made for this project in Blender.
- Some Fingrid and Open-Meteo conventions come from the MIT-licensed TaseHinta project (Team EDISS #1, Since AI 2026).
- **Licence:** [MIT](LICENSE) for the code, documentation and 3D models. Data keeps its providers' terms.
