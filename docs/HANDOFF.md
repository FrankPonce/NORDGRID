# Handoff (updated 2026-12-22)

Read this first if you are picking up. Larger work happens on a branch with a Vercel preview and is
merged to `main` once the tests pass.
`00_Master_Specification_v3.docx` at the repository root is deliberately never committed (a copy lives in `docs/spec`).

## Where things stand
- Roadmap: R0 to R2 done. R3 done except tests with people. R4 simulation done, interviews open.
  Three places (Explore, Simulate, Research) and three scales, see ADR-0011.
  Details: `docs/requirements_traceability.md`. Open items: `docs/backlog.md`. Findings: `docs/results.md`.
- The worker runs every 15 minutes as the Windows task `NORDGRID-worker` (`scripts/install_worker_task.ps1`, log
  `data/logs/worker.log`). The live forecast record starts on 2026-12-22.
- Direction of the look is settled (control-room twin, DESIGN.md). The redesign is finished; next are prospective
  benchmarking, validation and tests with people.

## Rules that are easy to break
- Energy-Charts prices, and so the archive in `data/`, are for private use. Anything public uses `NORDGRID_LIVE_DATA=1`, whose
  sources allow showing prices (ADR-0012), or the synthetic server (`python -m nordgrid.devtools.e2e_server`). Never commit prices.
- `uv run` without `--no-sync` removes the forecast extra. Use `uv run --no-sync ...` or `uv sync --extra forecast`.
- `reports/` holds real prices and is ignored on purpose.
- Every number on the lab page comes from `research/results/*.json`. Rerun the experiment; do not edit the file.

## Checking your work
- Python: `uv run --no-sync pytest`. Web: `cd apps/web; npx playwright test` (starts its own server on :8020).
- The API on :8000 serves `apps/web/dist`, so run `npm run build` after a change.
- A hidden browser pane draws no frames, so WebGL looks blank there. That is not a bug.
- `tour/Tour.tsx` is the guided tour: it only changes the address and the shared experiment, never a page's contents.
- `scene/surface.tsx` holds the computed ground, water and weathering; `scene/alone.ts` tells a scene that the panels are hidden.
- `scene/handover.tsx` moves between scales. A scene that joins in needs a `<Handover>` with the spots it shares.
- Models are built by `tools/blender/build_models.py`, terrain by `tools/terrain/build_market_terrain.py`.

## Public demo (Vercel)

- https://nord-grid.vercel.app, project `nordgrid`, production branch `main`: a push to `main` redeploys it.
- `api/index.py` serves real data through `data/live.py`; `?data=demo` chooses the made-up set in `deploy/demo_data.zip`.
- Grid history ships in `deploy/grid_history.npz`. Newer days need `FINGRID_API_KEY` in the project's settings; otherwise refresh the
  file with `tools/build_real_data.py` and push.
- After a schema or fixture change: `uv run --extra forecast python tools/build_demo_data.py`, then commit the zip.
- Each server instance keeps its own scenes in temporary storage. The web app rebuilds a scene that has vanished.
- No access keys exist there, so alerts, private profiles and share links cannot be created.
- Browser tests against it: the test days are in the made-up set, so they run against the synthetic server only.
