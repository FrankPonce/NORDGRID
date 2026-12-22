---
version: 1
slug: "apps-web-src-app-tsx"
primary_target: "apps/web/src/App.tsx"
related_targets: ["apps/web/src/scene/HouseScene.tsx","apps/web/src/market/Market3D.tsx","apps/web/src/tomorrow/Horizon3D.tsx","apps/web/src/invest/Invest3D.tsx"]
---

# NORDGRID web app (all surfaces)

Scope: Home, Market, Tomorrow, the battery showroom sheet and the shared-link view of apps/web. Visitor mode: Operate (the visitor completes a decision) with an explorable 3D scene as evidence on every surface.
Audience (repositioned 2026-12-22, see PRODUCT.md): researchers, analysts and students first; recruiters from the Overview; households second. Mid-size window first (~750-1400 px), phone usable.
Job: get the decision first, then the evidence. Constraints: every value from the solver/forecast/model runs; honesty labels, licence notes and test records stay; 2D/table views, keyboard paths and reduced motion stay; the four 3D surfaces stay.

## Direction contract

THESIS: A control-room digital twin: each surface leads with the one decision it supports, stated plainly with the analyst detail beneath, and a precise 3D model below proves it. Refuses the toy diorama (paper, tilt-shift, pastel low-poly) and the KPI-card dashboard.
OWN-WORLD: Blue-black instrument ground, matte graphite architectural models with real detail (bevels, frames, seams), data as emitted light in the one-meaning flow colours (turquoise charge, lime discharge, amber import, lilac export, sun yellow solar), smoked-glass panels with hairline borders, Schibsted Grotesk text with JetBrains Mono tabular figures.
STORY: The visitor reads the insight line (what to do, what it is worth), sees the model light up where that happens, scrubs time to check it, and opens the verdict or the table when they want proof.
FIRST VIEWPORT: Insight strip top-left (headline + analyst line), the 3D model filling the centre at a calm three-quarter angle, a slim instrument panel right with the exact figures, the time scrubber bottom; controls in one bottom-left rail.
FORM: seed: none (pinned) — "Go control-room" (user, 2026-12-17), confirming "dark glass surfaces, thin glowing lines and particle flows that carry data, real terrain for the market map instead of paper cutouts, crisp monospace numbers, restrained motion and much less decoration"; "Each one should lead with the decision it supports, in one line, with the visual as evidence"; models authored in Blender ("maybe not even threejs but actual blender? up to you").
Signature interaction: scrubbing time relights the twin (flows as moving light along the conductors) and the insight's hours are marked on the timeline. Motion grammar: data particles only; one eased camera move per selection; nothing else moves on its own.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
