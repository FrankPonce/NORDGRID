# ADR-0001 — One Python package, thin adapters, React/R3F web app

Status: accepted (2026-12-16) · Requirements: PR-06, PR-08, TDD §01

## Context
The TDD proposes a monorepo with `services/api`, `packages/domain`, `adapters/mcp`, `sdk/python`, `data/pipelines`.
For a single-developer R0/R1 slice, separate Python distributions add packaging overhead without isolating anything
that a module boundary does not already isolate.

## Decision
* One Python distribution `nordgrid` (`src/nordgrid`) with module boundaries mirroring the TDD:
  `domain` (models, tariff ledger, MILP, checker, policies — no I/O), `data` (store, source adapters),
  `services` (envelope, typed errors, market/home/scene — the only business-logic layer), `api` (FastAPI, thin),
  `mcp` (MCP server, thin), `eval` (continuous evaluation engine + worker).
* Web app in `apps/web` (Vite + React 19 + TypeScript + React Three Fiber/Drei). The UI calls the same REST
  endpoints agents use; the scene is edited through the same `scene.*` operations exposed over MCP.
* No LLM anywhere in the solver or service path.

## Consequences
* UI/REST/MCP parity is structural and is tested (`tests/test_services.py::test_ui_rest_mcp_parity`).
* `domain` can be split into its own distribution later without code changes if an external SDK needs it.
