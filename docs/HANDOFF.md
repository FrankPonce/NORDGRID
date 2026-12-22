# Handoff — control-room frontend redesign (updated 2026-12-22)

Read this first if you are picking up. Last commit: `7cce74d` (T18). **Everything below is uncommitted** in the
working tree (`git status`); nothing has been pushed. `00_Master_Specification_v3.docx` is deliberately never committed.

## What the user asked for
- Frontend felt "far too cartoony and not high/tech enough" with "no immediately visible actionable insights".
  User chose a **control-room digital twin** direction ("Go control-room"): dark glass, thin glowing lines and
  particle flows carrying data, real terrain on the market map, crisp mono numbers, restrained motion, every surface
  leads with the decision it supports (one line) with the 3D as evidence. 3D models made in **Blender**.
- Confirmed answers: design for a **laptop mid-size window first (~750–1400 px; the user's pane is ~749 px)**;
  insight headlines **layered** (plain headline + analyst line beneath); **keep the four 3D surfaces**
  (Home, Market, Tomorrow, Showroom). DESIGN.md choice: **overwrite** (done).
- Direction contract: `.impeccable/surfaces/apps-web-src-app-tsx.md` (process: impeccable skill, new-work flow,
  code-led, no image generation available). FINISH line there is binding: review + verdict + DESIGN.md.

## What is built (uncommitted)
- `apps/web/src/index.css` rewritten: tokens (ground #070b10, glass panels, text #e8eef3/#a3b4c3/#93a5b5,
  flow colours charge #22e1cf, discharge #a4e04a, import #f0a43a, export #b39df5, solar #ffd27a), JetBrains Mono
  figures (`@fontsource/jetbrains-mono` added), 12 px text floor, slim control rail (`.tray`), scrubber track,
  layouts >1180 / 961–1180 / 640–960 (grid: scene + panel + docked scrubber on the first screen) / <640 (column).
- `apps/web/src/insight.tsx`: `Insight` strip + pure functions `homeInsight`, `marketInsight`, `tomorrowInsight`,
  `investInsight`, `insightWindows` (wired into App/MarketView/TomorrowView/InvestSheet; scrubber in Chrome.tsx).
- Blender: `tools/blender/build_models.py` (house, battery_module, turbine, nuclear (detailed), chp, dam) →
  `apps/web/public/models/twin/*.glb`; `tools/blender/preview.py` renders look-dev PNGs. Blender is at
  `C:/Program Files (x86)/Steam/steamapps/common/Blender/blender.exe` (5.3.1, run headless `-b --factory-startup
  --python <script> -- <outdir>`). The Blender MCP add-on is NOT running; not needed.
  Polyfork assets removed (`git rm`); `public/models/CREDITS.md` rewritten (own work).
- Scenes restyled: `scene/HouseScene.tsx` (twin house, instrument floor + grid, SOC light column, kiosk, sun ring,
  no post-processing), `market/Market3D.tsx` (real ETOPO terrain + contours, price as light, amber/lilac flows,
  Blender fleet, no plumes), `tomorrow/Horizon3D.tsx` (rewritten: three-quarter, labelled axis floor, neutral
  whites), `invest/Invest3D.tsx` (Blender modules, price as light line). `palette.ts` price ramp = steel-blue
  luminance, negative pink. `?sheet=invest|lab|brief` deep link added in App.tsx.
- DESIGN.md + `.impeccable/design.json` overwritten by the documenter to describe the shipped control-room system.
- Tests: 19 Playwright e2e pass (e2e/market.spec.ts heading check updated), full pytest passes, `impeccable detect`
  returns []. Rebuild after any change: `cd apps/web && npm run build` (the API at :8000 serves `dist`).

## Verification gotchas (important)
- The in-app Browser pane is often **hidden** → no animation frames → WebGL canvases look blank. Not a bug.
  Capture with `cd apps/web && node scripts-capture.mjs <url> ../../.impeccable/review/<name> 1280x800,749x730,390x844`
  (Playwright + msedge, waits for WebGL). Useful URLs: `/#home`, `/?day=2026-12-15#market`,
  `/?day=2026-12-15#tomorrow`, `/?sheet=invest`.
- Preview servers: `.claude/launch.json` has `api` (:8000, real data) and `e2e` (:8020, synthetic data + tiny models).
  Playwright starts its own :8020 server — stop the `e2e` preview first.

## Where it stopped (updated 2026-12-22)
Findings 2-4 of the second finish review are fixed (still uncommitted): compact-window layout (640-960 px), colours
(discharge is now lime #a4e04a, CHP terracotta, everything in `palette.ts`), label collisions, hour tracks on Market and
Tomorrow, decision headline on Tomorrow, one number and date style (`format.ts`), donut and sun torus removed. Also:
Home and Market open on the last archived price day instead of an error when the archive lags.
14 Playwright tests pass (`npx playwright test --fully-parallel --workers=4`, ~30 s).

Later on 2026-12-22 (user approved the terrain download and passed on a critique): real market terrain, Overview page,
question-led screens, scenario presets with household impact, data modes, demo-data flag. See CHANGELOG "Unreleased" and
PRODUCT.md. A finish review found eight issues; all are fixed. 19 Playwright tests and the full pytest suite pass.
Opening day: `apps/web/src/start.ts`. The archive's grid data is complete to 15 Dec 2026 and prices to 16 Dec because the
worker is not scheduled (needs the user). Ask before committing.

## Contact sheet
`docs/contact-sheet.png`, made by `apps/web/scripts-contact-sheet.mjs` from the e2e server (synthetic data). Never make a
shareable image from the :8000 server: Energy-Charts prices are licensed for private/internal use only.

## Broader project state (unchanged by this work)
- Roadmap: R0–R2 done; R3 T18 done (demand/solar forecasts, B03 ledger); open: T17, T19 (CfC/GRU), T20 alerts,
  T21, T22; R4 not started. Backlog: `docs/backlog.md`. Worker scheduling still awaits the user's approval.
- Known T18 follow-ups: pre-noon fallback model for the demand forecast (residual model is empty before Fingrid
  publishes at 12:00 Helsinki), interval calibration (80 % ranges cover 65–66 %).
