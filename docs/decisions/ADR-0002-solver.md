# ADR-0002 — Battery MILP on HiGHS via `scipy.optimize.milp`, independent checker

Status: accepted (2026-12-16) · Requirements: PR-02, TDD §03

## Decision
* Formulate the household dispatch as a MILP (formulation in `src/nordgrid/domain/optimiser.py` docstring) with
  binaries preventing simultaneous charge/discharge and import/export (necessary under negative prices).
* Solve with HiGHS through SciPy (`scipy.optimize.milp`, sparse constraint matrix). Avoids Pyomo's modelling
  overhead; HiGHS is the solver the TDD names. Solver status and MIP gap are returned with every schedule.
* An **independent constraint checker** (`domain/checker.py`) re-derives every physical rule from the arrays.
  Any policy result with a violation is rejected with `INFEASIBLE`; no unsafe schedule leaves the service layer.
* Identical terminal rule for every policy: stored energy below the initial level is charged at the horizon mean
  buy price; excess receives no credit.
* Tie-break of 1e-5 EUR/kWh on battery throughput suppresses pointless cycling when the economics are flat.

## Measured
96-interval (15-min) day: ~0.12 s per solve on the development laptop (Windows, Python 3.12). One year of daily
solves is therefore ~45 s per configuration, which is why investment comparison samples days (ADR-0005).

## Alternatives
Pyomo + HiGHS (heavier, slower model build); LP relaxation with post-hoc fixing (unsafe with negative prices);
PyPSA (designed for system models, reserved for the market solver in R2).
