"""Linear zonal economic dispatch (TDD §04, master §02), solved with HiGHS single-threaded (ADR-0006).

For every time step t independently (no intertemporal constraints in v1):

    min  sum_u mc[u,t] g[u,t]  -  sum_c bid[c,t] d[c,t]  +  VOLL * sum_z s[z,t]  +  spill_cost * sum_z x[z,t]
    s.t. sum_{u in z} g[u,t] + sum_{l into z} f[l,t] - sum_{l out of z} f[l,t] - sum_{c in z} d[c,t]
             + s[z,t] - x[z,t] = load[z,t]                                  (balance; dual = zone price)
         pmin[u,t] <= g[u,t] <= pmax[u,t]
         0 <= d[c,t] <= dmax[c,t]                                            (price-responsive demand / export bids)
         -cap_back[l,t] <= f[l,t] <= cap_fwd[l,t]                            (f > 0 means from -> to)
         s, x >= 0                                                           (unserved energy, spilled surplus)

The zone price is the dual of the balance row: the cost of serving one more MWh of load in that zone, in EUR/MWh
for hourly steps. This is a simplified marginal-cost clearing: it is NOT the coupled day-ahead market (no bid
curves, block orders, hydro water values or unit commitment), and that limitation is reported with every result.
"""

from __future__ import annotations

from dataclasses import dataclass, field  # noqa: I001

import highspy
import numpy as np
from scipy import sparse

VOLL_EUR_MWH = 4000.0  # SDAC harmonised max clearing price (indicative ceiling for unserved energy)


@dataclass
class Unit:
    name: str
    zone: str
    mc: np.ndarray            # EUR/MWh per step
    pmax: np.ndarray          # MW per step
    pmin: np.ndarray | None = None
    kind: str = "other"


@dataclass
class FlexDemand:
    """Demand (or an export bid into a price-taking neighbour) served only while the price is below its bid."""

    name: str
    zone: str
    bid: np.ndarray           # EUR/MWh
    dmax: np.ndarray          # MW


@dataclass
class Line:
    name: str
    frm: str
    to: str
    cap_fwd: np.ndarray       # MW, frm -> to
    cap_back: np.ndarray      # MW, to -> frm


@dataclass
class EnergyBudget:
    """sum_{t in steps} g[unit, t] * dt == energy_mwh (e.g. a hydro plant's daily water). Its dual is a water value."""

    unit: str
    steps: np.ndarray         # indices into the time axis
    energy_mwh: float


@dataclass
class DispatchResult:
    zones: list[str]
    prices: dict[str, np.ndarray]
    flows: dict[str, np.ndarray]
    dispatch: dict[str, np.ndarray]
    demand_served: dict[str, np.ndarray]
    unserved: dict[str, np.ndarray]
    spilled: dict[str, np.ndarray]
    congested: dict[str, np.ndarray]        # +1 at forward limit, -1 at backward limit, 0 otherwise
    budget_values: list[float]              # EUR/MWh, dual of each EnergyBudget (water value)
    status: str
    objective: float
    notes: list[str] = field(default_factory=list)


def solve_dispatch(zones: list[str], load: dict[str, np.ndarray], units: list[Unit], lines: list[Line],
                   flex: list[FlexDemand] | None = None, spill_cost: float = 0.0, voll: float = VOLL_EUR_MWH,
                   dt_h: float = 1.0, budgets: list[EnergyBudget] | None = None) -> DispatchResult:
    flex = flex or []
    budgets = budgets or []
    T = len(next(iter(load.values())))
    zi = {z: k for k, z in enumerate(zones)}
    nU, nC, nL, nZ = len(units), len(flex), len(lines), len(zones)
    # column blocks, each of length T
    off_g, off_d, off_f, off_s, off_x = 0, nU * T, (nU + nC) * T, (nU + nC + nL) * T, (nU + nC + nL + nZ) * T
    nv = (nU + nC + nL + 2 * nZ) * T
    c = np.zeros(nv)
    lb = np.zeros(nv)
    ub = np.zeros(nv)
    rows, cols, vals = [], [], []
    tt = np.arange(T)

    def put(row_zone: int, col0: int, coef: float) -> None:
        rows.append(row_zone * T + tt)
        cols.append(col0 + tt)
        vals.append(np.full(T, coef))

    for k, u in enumerate(units):
        col0 = off_g + k * T
        c[col0: col0 + T] = dt_h * np.asarray(u.mc, float)
        lb[col0: col0 + T] = 0.0 if u.pmin is None else np.asarray(u.pmin, float)
        ub[col0: col0 + T] = np.asarray(u.pmax, float)
        put(zi[u.zone], col0, 1.0)
    for k, d in enumerate(flex):
        col0 = off_d + k * T
        c[col0: col0 + T] = -dt_h * np.asarray(d.bid, float)
        ub[col0: col0 + T] = np.asarray(d.dmax, float)
        put(zi[d.zone], col0, -1.0)
    for k, ln in enumerate(lines):
        col0 = off_f + k * T
        lb[col0: col0 + T] = -np.asarray(ln.cap_back, float)
        ub[col0: col0 + T] = np.asarray(ln.cap_fwd, float)
        put(zi[ln.frm], col0, -1.0)
        put(zi[ln.to], col0, 1.0)
    for z in range(nZ):
        col_s, col_x = off_s + z * T, off_x + z * T
        c[col_s: col_s + T] = dt_h * voll
        c[col_x: col_x + T] = dt_h * spill_cost
        ub[col_s: col_s + T] = np.inf
        ub[col_x: col_x + T] = np.inf
        put(z, col_s, 1.0)
        put(z, col_x, -1.0)
    if np.any(lb > ub + 1e-9):
        raise ValueError("inconsistent bounds (pmin > pmax or negative capacity)")
    ui = {u.name: k for k, u in enumerate(units)}
    for b, bud in enumerate(budgets):
        st = np.asarray(bud.steps, int)
        rows.append(np.full(len(st), nZ * T + b))
        cols.append(off_g + ui[bud.unit] * T + st)
        vals.append(np.full(len(st), dt_h))
    nR = nZ * T + len(budgets)
    A = sparse.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(nR, nv)).tocsc()
    rhs = np.concatenate([np.asarray(load[z], float) for z in zones] + [np.array([b.energy_mwh for b in budgets], float)])

    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    lp = highspy.HighsLp()
    inf = highspy.kHighsInf
    lp.num_col_, lp.num_row_ = nv, nR
    lp.col_cost_ = c
    lp.col_lower_ = lb
    lp.col_upper_ = np.where(np.isinf(ub), inf, ub)
    lp.row_lower_ = rhs
    lp.row_upper_ = rhs
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = A.indptr.astype(np.int32)
    lp.a_matrix_.index_ = A.indices.astype(np.int32)
    lp.a_matrix_.value_ = A.data.astype(float)
    h.passModel(lp)
    h.run()
    ms = h.getModelStatus()
    if ms != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError(f"dispatch LP not optimal: {h.modelStatusToString(ms)}")
    sol = h.getSolution()
    x = np.asarray(sol.col_value)
    # HiGHS row duals give d(objective)/d(rhs) for this minimisation: the marginal cost of one more MWh of load
    duals = np.asarray(sol.row_dual) / dt_h

    def block(off: int, k: int) -> np.ndarray:
        return x[off + k * T: off + (k + 1) * T]

    flows = {ln.name: block(off_f, k) for k, ln in enumerate(lines)}
    congested = {}
    for ln in lines:
        f = flows[ln.name]
        congested[ln.name] = np.where(f >= np.asarray(ln.cap_fwd) - 1e-6, 1, np.where(f <= -np.asarray(ln.cap_back) + 1e-6, -1, 0))
    return DispatchResult(
        zones=zones,
        prices={z: duals[zi[z] * T: (zi[z] + 1) * T] for z in zones},
        flows=flows,
        dispatch={u.name: block(off_g, k) for k, u in enumerate(units)},
        demand_served={d.name: block(off_d, k) for k, d in enumerate(flex)},
        unserved={z: block(off_s, zi[z]) for z in zones},
        spilled={z: block(off_x, zi[z]) for z in zones},
        congested=congested,
        budget_values=[float(v) / dt_h for v in duals[nZ * T:]] if budgets else [],
        status="optimal",
        objective=float(h.getInfo().objective_function_value),
    )
