# ADR-0005 — Investment sampling, synthetic household data, procedural scene assets, MCP tool names

Status: accepted (2026-12-16) · Requirements: PR-01, PR-03, PR-04, PR-06

## Investment comparison: `sampled_days_v1` (replaced by ADR-0013)
Days 5, 15 and 25 of each of the last 12 complete months (36 days) are solved independently from reserve SOC;
the monthly mean daily saving × days in month is summed and scaled to 12 months. ~5 s per option, so the UI can
call it synchronously. Days with incomplete published prices are skipped and listed, never imputed. Full-year
replay is the follow-up (async job). Wear cost is charged in dispatch, so no replacement cost is added in NPV
(no double counting). Simple payback is `null` when cumulative savings never reach capex.

## Synthetic household
Load and solar are deterministic synthetic generators (seeded by date) and labelled `synthetic` on every
surface. CSV import (`timestamp,kWh`, 15/60-min, offset required) replaces the load when supplied.

## Tariff defaults
Illustrative Finnish structure: spot + margin, distribution fee, electricity tax class I (2.253 c/kWh incl.
security-of-supply fee, excl. VAT), VAT 25.5 % applied to the signed energy component, export = spot − margin.
These are inputs, not a quote; verify current tax rates before relying on them.

## Scene assets
The R0 asset licence decision: the house, panels, battery, pole and trees are **procedural geometry written in
code** (own work), so there is no third-party licence to clear for the vertical slice. GLB packs (Kenney,
Quaternius, Poly Haven) remain candidates when visual fidelity justifies the licence audit.

## MCP tool names
The spec catalogue uses dotted names (`home.optimise`). Several MCP clients reject dots, so the server exposes
`home_optimise`, `scene_set_time`, etc. Mapping is 1:1 (dot → underscore).

## Update 2026-12-16 — scene redesign and third-party models
* The spec's unresolved "Polyfork" is **polyfork.dev**: free low-poly GLBs under CC BY 4.0 (or the Polyfork licence
  without redistribution). We self-host eight unmodified free GLBs under CC BY 4.0 with per-asset credit lines in
  `apps/web/public/models/CREDITS.md` and a visible credit in the app footer. Checked via the asset API `license`
  and `credit` fields; no compression extensions, so no external decoder fetch.
* **threejsassets.com** was rejected: its licence forbids redistributing asset files "as standalone files", so they
  cannot be committed to a public repository.
* The house, solar array, battery and price rim stay procedural because they are driven by solver output.
* Tilt-shift and vignette post-processing (`@react-three/postprocessing`, MIT) give the miniature look; they can be
  turned off with `?notilt` for low-end devices until FPS has been measured on named devices.
