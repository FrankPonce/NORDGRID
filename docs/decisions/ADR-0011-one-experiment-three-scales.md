# ADR-0011: One experiment at three scales

Status: accepted, 2026-12-22

* **Three places: Explore, Simulate, Research.** Simulate has three scales (market, community, household) that look at the same
  experiment: one day, one time of day, one market scenario, one example house. Every older address still opens the right page.
* **A market scenario reaches homes as a price change.** The market model runs with and without the change. The difference per
  hour is added to that day's published price, and the home and community models are solved against the result. With nothing
  changed they get exactly the published prices, so the baseline is untouched.
* **This is a one-way link, not coupled market clearing.** Homes do not change the market back. The model is hourly while prices
  come per quarter-hour, so each hourly change is spread evenly over its four quarters. `research/coupling_sensitivity.py`
  measures what other shapes within the hour would do to the bills; the Research page shows the result.
* **A scenario that runs short of power has no bill.** The model's price is then only a ceiling, so nothing is calculated from it.
* **Identifiers name the calculation.** The market scenario id is a hash of the change, the data version, the model version and its
  settings, and the solver. Home and community runs have ids of their own and name the market scenario they used.
* **Moving between scales is one zoom.** The village stands on the map and the example house stands in the village, so a still of
  the scene being left zooms into (or out of) that spot while the next scene arrives there at the same size
  (`scene/handover.tsx`). A still, because two live 3D scenes are too much for an ordinary laptop. It is skipped for people who
  prefer reduced motion, in table and flat views, and where there is no graphics card.
* **Scenery stands for no data.** Town lights and floodlights on the map, gardens, trees, street lamps, the sauna and the town are there to make the village a place. They
  are kept darker than the homes, and where the village stands on the map is made up. Credits: `public/models/CREDITS.md`.
