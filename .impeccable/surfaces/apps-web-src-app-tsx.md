---
version: 1
slug: "apps-web-src-app-tsx"
primary_target: "apps/web/src/App.tsx"
related_targets: ["apps/web/src/scene/HouseScene.tsx"]
---

# Home scene (apps/web)

Scope: the Home surface of the NORDGRID web app. Visitor mode: Experience (the visitor is inside the model), with Operate controls.
Audience: installer + homeowner together, or homeowner alone (PRODUCT.md). Job: see what a battery would have done on a real day, then decide whether it is worth it.
Constraints: every value on screen comes from the solver run; 2D view, keyboard scrubbing, reduced motion preserved; Polyfork CC BY credits visible.

## Direction contract

THESIS: The house is a tabletop architect's maquette you turn through a day, not a dashboard you read. Refuses the category default of a sidebar of sliders, KPI cards and a chart strip floating over a canvas.
OWN-WORLD: Deep-navy night table, a round snow (winter) or moss (summer) island with a navy plinth edge, ivory-walled low-poly house with navy roof, forest spruce and birch, electric turquoise for stored energy, amber import, lilac export, warm window light. Ivory paper receipt with tabular figures. Schibsted Grotesk throughout.
STORY: Visitor sees the house living through a real price day, drags the sun round the rim to watch charging in cheap hours and discharging in dear ones, reads the receipt (with vs without battery), changes the parts tray, then presses "Is it worth it for this house?" for the 12-month verdict.
FIRST VIEWPORT: Island fills the centre-left ~70% at telephoto near-isometric angle; 96-bar price rim encircles it as a clock dial with a draggable sun marker; receipt pinned top-right; parts tray bottom-left; slim wordmark/nav line top-left; time readout + arrow keys bottom-centre. Primary action sits on the receipt.
FORM: pinned world (master spec §09–10, confirmed with user 2026-12-16). seed: none (pinned) — "Nordic miniature dioramas: stylised low-poly Scandinavian architecture, soft ambient lighting, subtle shadows, clean geometry and restrained motion"; "Home opens to a full-screen Nordic miniature diorama, compact Market/Home/Community navigation, contextual inspector and bottom timeline".
Signature interaction: dragging the sun around the price rim relights the model and moves every flow. Motion grammar: flows as particles along leader paths, density ∝ kW; one relight transition per scrub; nothing else moves on its own.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
