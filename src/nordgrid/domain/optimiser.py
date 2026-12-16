"""Deterministic battery scheduling MILP (TDD §03), solved with HiGHS via SciPy.

Decision variables per interval t (powers in kW, interval-average, AC side):
    imp, exp      grid import / export
    ch, dis       battery charge / discharge
    pv            solar used (<= available; the remainder is curtailed)
    u             binary: 1 = battery may charge, 0 = may discharge
    v             binary: 1 = grid may import, 0 = may export
State: E[0..n] stored energy (kWh). Scalars: s terminal shortfall (kWh), P peak import (kW).

    imp + pv + dis = load + ch + exp                       (energy balance)
    E[t+1] = E[t] + eta_c*ch*dt - dis*dt/eta_d             (SOC dynamics)
    reserve <= E[t] <= capacity, E[0] = E0
    ch <= Pch*u, dis <= Pdis*(1-u)                          (no simultaneous charge/discharge)
    imp <= Gi*v, exp <= Ge*(1-v)                            (no simultaneous import/export)
    s >= E0 - E[n]                                          (same terminal rule as baselines)
    P >= imp                                                (peak for demand charges)

    min  sum_t dt*(buy*imp - sell*exp + wear*dis) + terminal_value*s + demand_charge*P
         + eps*dt*(ch + dis)                                (tie-break against pointless cycling)

The binaries matter with negative prices, where the LP relaxation would otherwise
"burn" energy by charging and discharging simultaneously.
"""

from __future__ import annotations

import time

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from .problem import Problem, Schedule

CYCLE_TIE_BREAK_EUR_PER_KWH = 1e-5


class InfeasibleError(Exception):
    """Raised when no schedule satisfies the physical constraints. Never return an unsafe schedule."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.details = details or {}


def optimise(problem: Problem, time_limit_s: float = 20.0, mip_rel_gap: float = 1e-6) -> Schedule:
    n, dt = problem.n, problem.dt_h
    b = problem.battery if problem.has_battery else None
    cap = b.capacity_kwh if b else 0.0
    reserve = b.reserve_kwh if b else 0.0
    pch = b.max_charge_kw if b else 0.0
    pdis = b.max_discharge_kw if b else 0.0
    eta_c = b.eta_charge if b else 1.0
    eta_d = b.eta_discharge if b else 1.0
    wear = b.wear_eur_per_kwh if b else 0.0
    e0 = problem.start_energy
    gi, ge = problem.grid.import_limit_kw, problem.grid.export_limit_kw

    if np.any(problem.load_kw > gi + pdis + problem.pv_kw + 1e-9):
        bad = np.nonzero(problem.load_kw > gi + pdis + problem.pv_kw + 1e-9)[0].tolist()
        raise InfeasibleError(
            "Load exceeds import limit plus available battery and solar power",
            {"intervals": bad[:20], "constraint": "import_limit_kw"},
        )

    I_IMP, I_EXP, I_CH, I_DIS, I_PV, I_U, I_V, I_E = (k * n for k in range(8))
    I_S = I_E + n + 1
    I_P = I_S + 1
    nv = I_P + 1
    idx = np.arange(n)

    c = np.zeros(nv)
    c[I_IMP : I_IMP + n] = dt * problem.buy
    c[I_EXP : I_EXP + n] = -dt * problem.sell
    c[I_DIS : I_DIS + n] = dt * (wear + CYCLE_TIE_BREAK_EUR_PER_KWH)
    c[I_CH : I_CH + n] = dt * CYCLE_TIE_BREAK_EUR_PER_KWH
    c[I_S] = problem.terminal_value_eur_per_kwh
    c[I_P] = problem.tariff.demand_charge_eur_per_kw

    lb = np.zeros(nv)
    ub = np.full(nv, np.inf)
    ub[I_IMP : I_IMP + n] = gi
    ub[I_EXP : I_EXP + n] = ge
    ub[I_CH : I_CH + n] = pch
    ub[I_DIS : I_DIS + n] = pdis
    ub[I_PV : I_PV + n] = problem.pv_kw
    ub[I_U : I_U + n] = 1
    ub[I_V : I_V + n] = 1
    lb[I_E : I_E + n + 1] = reserve
    ub[I_E : I_E + n + 1] = cap
    lb[I_E] = ub[I_E] = e0
    integrality = np.zeros(nv)
    integrality[I_U : I_U + 2 * n] = 1

    rows, cols, vals, rlo, rhi = [], [], [], [], []
    r = 0

    def add(block_cols: list[tuple], lo: np.ndarray | float, hi: np.ndarray | float) -> None:
        nonlocal r
        for entry in block_cols:
            col0, coef = entry[0], entry[1]
            scalar_col = len(entry) > 2 and entry[2]
            rows.append(r + idx)
            cols.append(np.full(n, col0) if scalar_col else col0 + idx)
            vals.append(np.broadcast_to(np.asarray(coef, float), (n,)))
        rlo.append(np.broadcast_to(np.asarray(lo, float), (n,)))
        rhi.append(np.broadcast_to(np.asarray(hi, float), (n,)))
        r += n

    # energy balance
    add([(I_IMP, 1), (I_PV, 1), (I_DIS, 1), (I_CH, -1), (I_EXP, -1)], problem.load_kw, problem.load_kw)
    # SOC dynamics: E[t+1] - E[t] - eta_c*dt*ch + dt/eta_d*dis = 0
    add([(I_E + 1, 1), (I_E, -1), (I_CH, -eta_c * dt), (I_DIS, dt / eta_d)], 0.0, 0.0)
    # mutual exclusion
    add([(I_CH, 1), (I_U, -pch)], -np.inf, 0.0)
    add([(I_DIS, 1), (I_U, pdis)], -np.inf, pdis)
    add([(I_IMP, 1), (I_V, -gi)], -np.inf, 0.0)
    add([(I_EXP, 1), (I_V, ge)], -np.inf, ge)
    if b and not b.allow_export_from_battery:
        add([(I_EXP, 1), (I_PV, -1)], -np.inf, 0.0)
    if b and not b.allow_grid_charging:
        add([(I_CH, 1), (I_PV, -1)], -np.inf, 0.0)
    # peak: P - imp >= 0
    add([(I_P, 1, True), (I_IMP, -1)], 0.0, np.inf)

    A = sparse.coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r + 1, nv)
    ).tolil()
    # terminal shortfall: s + E[n] >= e0
    A[r, I_S] = 1.0
    A[r, I_E + n] = 1.0
    lo = np.concatenate(rlo + [np.array([e0])])
    hi = np.concatenate(rhi + [np.array([np.inf])])

    t0 = time.perf_counter()
    res = milp(
        c,
        constraints=LinearConstraint(A.tocsr(), lo, hi),
        integrality=integrality,
        bounds=Bounds(lb, ub),
        options={"time_limit": time_limit_s, "mip_rel_gap": mip_rel_gap, "disp": False},
    )
    elapsed = time.perf_counter() - t0
    if res.x is None:
        raise InfeasibleError(f"Solver found no feasible schedule: {res.message}", {"status": int(res.status)})

    x = res.x
    sched = Schedule(
        policy="optimised",
        import_kw=_clean(x[I_IMP : I_IMP + n]),
        export_kw=_clean(x[I_EXP : I_EXP + n]),
        charge_kw=_clean(x[I_CH : I_CH + n]),
        discharge_kw=_clean(x[I_DIS : I_DIS + n]),
        pv_used_kw=_clean(x[I_PV : I_PV + n]),
        soc_kwh=x[I_E : I_E + n + 1].copy(),
        solver_status="optimal" if res.status == 0 else f"status_{res.status}:{res.message}",
        mip_gap=float(getattr(res, "mip_gap", 0.0) or 0.0),
        solve_seconds=elapsed,
    )
    sched.binding = binding_constraints(problem, sched)
    return sched


def _clean(a: np.ndarray) -> np.ndarray:
    a = a.copy()
    a[np.abs(a) < 1e-7] = 0.0
    return a


def binding_constraints(problem: Problem, s: Schedule, tol: float = 1e-4) -> list[dict]:
    """Summarise which physical limits are active, for explanations (PR-06 explain_schedule)."""
    out: list[dict] = []

    def rec(name: str, mask: np.ndarray, limit: float, unit: str) -> None:
        ids = np.nonzero(mask)[0]
        if ids.size:
            out.append({"constraint": name, "limit": round(limit, 4), "unit": unit, "intervals": ids.tolist()})

    if problem.has_battery:
        b = problem.battery
        e = s.soc_kwh[1:]
        rec("soc_at_capacity", e >= b.capacity_kwh - tol, b.capacity_kwh, "kWh")
        rec("soc_at_reserve", (e <= b.reserve_kwh + tol) & (b.reserve_kwh > 0), b.reserve_kwh, "kWh")
        rec("charge_at_power_limit", s.charge_kw >= b.max_charge_kw - tol, b.max_charge_kw, "kW")
        rec("discharge_at_power_limit", s.discharge_kw >= b.max_discharge_kw - tol, b.max_discharge_kw, "kW")
    rec("import_at_limit", s.import_kw >= problem.grid.import_limit_kw - tol, problem.grid.import_limit_kw, "kW")
    rec("export_at_limit", (s.export_kw >= problem.grid.export_limit_kw - tol) & (problem.grid.export_limit_kw > 0),
        problem.grid.export_limit_kw, "kW")
    rec("solar_curtailed", s.pv_used_kw < problem.pv_kw - tol, 0.0, "kW")
    return out
