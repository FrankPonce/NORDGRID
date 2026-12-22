# Handoff (updated 2026-12-22)

Read this first if you are picking up. Work happens on branches and reaches `main` through a pull request.
`00_Master_Specification_v3.docx` at the repository root is deliberately never committed (a copy lives in `docs/spec`).

## Where things stand
- Roadmap: R0 to R2 done. R3 done except tests with people. R4 simulation done, interviews open.
  Details: `docs/requirements_traceability.md`. Open items: `docs/backlog.md`. Findings: `docs/results.md`.
- The worker runs every 15 minutes as the Windows task `NORDGRID-worker` (`scripts/install_worker_task.ps1`, log
  `data/logs/worker.log`). The live forecast record starts on 2026-12-22.
- Direction of the look is settled (control-room twin, DESIGN.md). No further large visual changes are planned.

## Rules that are easy to break
- Energy-Charts prices are for private use. Never publish real prices, or images that show them. Anything public runs on the
  synthetic server (`python -m nordgrid.devtools.e2e_server`). `docs/contact-sheet.png` is made from it.
- `uv run` without `--no-sync` removes the forecast extra. Use `uv run --no-sync ...` or `uv sync --extra forecast`.
- `reports/` holds real prices and is ignored on purpose.
- Every number on the lab page comes from `research/results/*.json`. Rerun the experiment; do not edit the file.

## Checking your work
- Python: `uv run --no-sync pytest`. Web: `cd apps/web; npx playwright test` (starts its own server on :8020).
- The API on :8000 serves `apps/web/dist`, so run `npm run build` after a change.
- A hidden browser pane draws no frames, so WebGL looks blank there. That is not a bug.
- Models are built by `tools/blender/build_models.py`, terrain by `tools/terrain/build_market_terrain.py`.
