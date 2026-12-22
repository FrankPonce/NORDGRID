# ADR-0010: Movable loads, communities, CO2 and alerts

Status: accepted, 2026-12-22

* **Movable loads are part of the optimiser**, not a second tool. Appliances run in one block, cars charge freely within
  their window. "Usual time" is the reference, so a saving always has something to be compared with.
* **CO2 uses Fingrid's published average.** We do not claim marginal emissions. Scenarios show the measured level plus the
  model's change, because the model's own level is biased by its Estonian imports.
* **A community is solved as one problem and compared with the same equipment used alone.** The gain is therefore cooperation
  only. Four ways to split it are shown side by side with who loses; none is recommended. It is not a settlement.
* **The village draws the solver's result, not an animation of its own.** Beads, lit windows, panels and battery columns follow
  each quarter-hour of the run. Where power comes from inside the village is an even split: every home that takes power gets
  the same share from its neighbours, because electricity behind one connection cannot be traced to a sender.
* **Alone, shared equipment is divided equally between the homes.** The plots are schematic; no real place is shown.
* **Alerts need a person's consent.** Preview, confirmation token, idempotency key, then create. Messages are stored before
  sending, sent at least once, and never contain market prices, because the price licence forbids passing them on.
  Deleting an alert erases its address.
* **Finnish covers the pages meant for everyone** (overview, everyday, community). The other pages say that they are only in
  English. Keys are the English sentences, so a missing translation shows English.
