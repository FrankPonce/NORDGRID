# Consolidation plan: one energy system, three scales

Status: built and merged, 2026-12-22, with the changes in section 9. Sections 1 to 8 are the plan as it was approved; "today" there means
before the change. How it works now: ADR-0011.

## 1. What is wrong today

- **Eight destinations, one level.** Overview, Market, Household, Everyday, Community, Forecast, Investment and Research
  lab sit side by side in the navigation. Compare is a ninth page, reachable only from Market.
- **Nothing is carried over.** Market, Compare, Community, Everyday and Forecast each keep their own day. The market
  scenario is lost as soon as you leave the Market page. Community and Everyday do not know the house you set up.
- **The home page is a list of links** with a map behind it.
- **Most of the coupling is missing.** A market scenario can already reach one home's cost, but only as a figure on the
  Market and Compare pages. The household, community and appliance screens always use published prices.

## 2. The new structure

| Place | Address | What it holds | Built from |
|---|---|---|---|
| **Explore** | `#explore` | "Everything is connected.", the live map, one timeline from past days to tomorrow, 3 guided scenarios, the market brief | Overview, `Market3D` and its replay, `TomorrowView`, the brief |
| **Simulate: Market** | `#simulate/market` | Wind, nuclear, demand and border controls, baseline against scenario | `MarketView` controls and results |
| | `#simulate/market/compare` | Up to four scenarios side by side, and why the price moved | `ComparePage` |
| **Simulate: Community** | `#simulate/community` | The village, sharing, who gains | `CommunityPage`, `VillageScene` |
| **Simulate: Household** | `#simulate/household` | The 3D house, circular timeline, battery plan | Household screen, `HouseScene` |
| | `#simulate/household/appliances` | When to run things, spot or fixed price, alerts | `EverydayPage` |
| | `#simulate/household/investment` | Is a battery worth buying? | `InvestSheet`, `Invest3D` |
| **Research** | `#research` | Results, model cards, method, limits, the coupling table below, how to reproduce, REST, MCP and SDK | `LabPage`, plus links to existing docs |

The market appears twice on purpose. **Explore shows what happened or is forecast, with no controls. Simulate is where
you change something.** Both use the same map component.

### Old addresses keep working

| Old | New |
|---|---|
| `#overview`, or no address | `#explore` |
| `#market` | `#simulate/market` |
| `#compare` | `#simulate/market/compare` |
| `#home`, `?day=` with no hash | `#simulate/household` |
| `#everyday` | `#simulate/household/appliances` |
| `#community` | `#simulate/community` |
| `#tomorrow` | `#explore`, opened on the forecast |
| `#lab`, `?sheet=lab` | `#research` |
| `?sheet=invest` | `#simulate/household/investment` |
| `?sheet=brief` | `#explore`, with the brief open |
| `#shared/<token>`, `?day=`, `?lang=` | unchanged |

Every row becomes a browser test.

## 3. The scenario that follows you

One shared state replaces the separate copies: **day, time, wind, nuclear, demand, borders, household**.

- **In the address:** day, time and the four market inputs, so a scenario can be bookmarked and sent. Household details
  stay out of the address because they are personal; they remain in the page's memory, as today.
- **A scenario bar** on every Simulate screen, for example: *Calm day · wind 25% · 2 April 2026 · simulated · ID 7f3a…*,
  with "Back to the day as it was". On a screen the scenario does not reach, the bar says so.
- **Baseline** always means the same thing: the same day with nothing changed. It is shown next to every scenario result.
- **ID:** a short code worked out by the server from the day, the inputs and the model version. The same scenario always
  gets the same ID in the app, REST and MCP.
- **Timeline:** one control. The market is hourly and homes are quarter-hourly, so the control keeps a quarter-hour and
  the market shows the hour containing it. The screen states which step it is showing.
- **Units and source:** one shared line under each result, with the unit and whether it is published, forecast,
  simulated or synthetic.

## 4. What is really connected

This table will also be published in Research.

| From → to | Today | After this plan | Assumption |
|---|---|---|---|
| Market → one home's cost | Yes, as a figure on Market and Compare | Also on the house itself | Published price plus the model's hourly change |
| Market → community | No | **Yes, small addition** | The same price change for every home |
| Market → appliance timing | No | **Yes, small addition** | The same price change |
| Household → community | No | Your house can be one of the homes | It must use the same tariff as the others |
| Market → investment | No | **No.** The screen says so | One changed day cannot stand for a year of prices |
| Market → spot or fixed contract | No | **No** | Uses 12 months of past prices |
| Market → forecast | No | **No** | Scenarios need a day with measured data |
| Homes or community → market | No | **No** | A few homes are too small to move the price; no feedback is modelled |
| Finland → neighbours' prices | No | **No** | Neighbour prices stay at their published values |

Safeguards:

- The hourly change is applied equally to the four quarter-hours in each hour. This is stated as an assumption.
- If the market model runs short of power, its price is only a ceiling. Community and household results are then
  **withheld with an explanation**, not calculated from that ceiling.
- Under a scenario the "lowest emissions" plan is switched off, because it uses the measured carbon intensity of the real
  day.
- Household consumption does not react to the price. Only the battery and movable appliances do.
- "Everything is connected" describes the real energy system. Close to it, the page says which way the *model* connects:
  market to homes, not back.

### Backend change

One shared function returns the hourly price change for a scenario. `home.optimise`, `community.simulate` and
`everyday.plan_day` get an optional `market_scenario`. Without it, their results are identical to today's, and a test
will check that. No existing endpoint or MCP tool is removed or renamed.

## 5. The look

Taken from the four reference pictures as direction only. They belong to other companies, so none is used in the app.

- **The scale is the navigation:** Market, Community and Household as large tabs above a full-width scene, each with one
  question. Changing scale keeps the scenario and the time of day.
- **One visual thread:** the same glowing line runs through the map's connections, the village cables and the house
  wiring, with the same colour meaning on all three.
- **Explore opens on the picture**, with one heading, one sentence and the timeline. I recommend our existing Nordic
  terrain instead of a globe: it shows real price zones, while a globe would mostly be decoration.
- **Less at once:** the finding first, then controls, then "How this was worked out". Tables and assumptions fold away
  but stay reachable by keyboard.
- **Text:** fewer sizes, nothing important below 14 px, contrast checked on every screen.
- **Every 3D scene keeps its flat or table version.** Phones get the same three places and three scales.

### Guided scenarios

Each starts in the market and has "Follow it to the community" and "Follow it home".

1. **The wind drops:** wind at 25%.
2. **A reactor trips:** 1,600 MW of nuclear lost.
3. **Twice the wind:** wind at 200%.

On the two days tested (10 March and 2 April 2026), all three change the modelled price and none runs short of power.
"Is a battery worth it?" is linked separately, since it is not part of the connected chain.

## 6. Order of work

Each step leaves a working site and is tested before it is pushed.

1. **Structure.** New addresses, three-item navigation, scale tabs, redirects. The pages inside barely change.
2. **Shared state.** One day, time and scenario; the scenario bar; the shared timeline. Duplicate controls are removed.
3. **Coupling.** The backend change above, then scenario against baseline on Community, Household and Appliances.
4. **Explore.** New opening, joined past and forecast timeline, guided scenarios.
5. **Research and finish.** Coupling table, API and MCP section, text and contrast pass, Finnish, README pictures,
   contact sheet.

Checks at every step: all Python and browser tests, automatic accessibility checks on each new address, sideways overflow
from phone to desktop, and speed of the 3D scenes. Step 3 also checks that a scenario with nothing changed gives exactly
the baseline.

## 7. Risks

- **Two 3D scenes at once** would be too heavy for ordinary laptops. Only the visible scale draws; the house stays loaded
  but paused, as now.
- **Finnish** covers Overview, Everyday and Community today. The new navigation, scale tabs and scenario bar will be
  translated. The detailed market and research text stays in English, and marked as English, until it is translated.
- **Browser tests** use the old addresses. They stay as redirect tests, and new ones are added.

## 8. Not included

No new models, no fuel-price or storage scenarios, no feedback from homes to the market, no changed investment method. The
public demo stays on synthetic data.

## 9. Changes agreed after approval

- **Explore leads with questions** and guided experiments, not figures. Each finding says whether it is published, synthetic,
  forecast or simulated.
- **The three scales are views of one experiment**, with the same timeline, scenario line and comparison with the day as it was.
- **Ids** cover data version, model version, settings and solver. Community and home runs have ids of their own.
- **The hourly to quarter-hourly step** is documented as an approximation and sensitivity-tested. Never call it coupled clearing.
- **Seamless moves between scales** were added, with the scenery they need: the village on the map, your house in the village, a
  neighbourhood with gardens and a town behind it. This replaces "no new models" in section 8.

Built as described in ADR-0011.
