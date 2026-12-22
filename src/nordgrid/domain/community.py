"""Several homes behind one shared connection (PR-12, T23/T24): joint schedule and ways to split the gain.

The joint problem pools consumption and solar and schedules every battery together:

    imp + pv + sum_k dis_k = load + sum_k ch_k + exp      E_k as in optimiser.py, one per battery

Energy passed between homes inside the connection carries no transfer fee or tax. That is an assumption about the
metering arrangement, not a statement of what a contract, a grid company or the law would allow.

Without binaries this LP is exact while buying costs more than nothing and at least as much as selling pays; when
any interval breaks that, charge/discharge and import/export binaries are added.

Cars are charged where it is cheapest inside their windows, alone and together alike. Appliances keep their usual times.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import combinations
from math import factorial

import numpy as np
from scipy import sparse

from .flex import Job
from .models import Battery
from .optimiser import CYCLE_TIE_BREAK_EUR_PER_KWH, InfeasibleError, _clean, _solve_highs
from .problem import Problem

METHODS = ("equal", "consumption", "contribution", "marginal")


@dataclass
class GroupSchedule:
    cost_eur: float  # grid cost + battery wear + terminal rule, as in the single-home ledger
    import_kw: np.ndarray
    export_kw: np.ndarray
    pv_used_kw: np.ndarray
    charge_kw: np.ndarray  # (batteries, intervals)
    discharge_kw: np.ndarray
    soc_kwh: np.ndarray  # (batteries, intervals + 1)
    car_kw: np.ndarray = field(default_factory=lambda: np.zeros((0, 0)))  # (cars, intervals), order of cars()


def cars(problems: list[Problem], shared_cars: list[Job] | None = None) -> list[Job]:
    """Car charging jobs: each home's own, in home order, then those at shared chargers."""
    return [j for p in problems for j in p.flex if j.run_steps == 0] + list(shared_cars or [])


def base_load(p: Problem) -> np.ndarray:
    """What a home uses apart from car charging, with its appliances at their usual times."""
    return p.load_kw + sum((j.default_kw for j in p.flex if j.run_steps), np.zeros(p.n))


def pool(problems: list[Problem], shared: Battery | None = None, shared_pv: np.ndarray | None = None):
    """Total load without car charging, total solar and the list of batteries."""
    load = sum(base_load(p) for p in problems)
    pv = sum(p.pv_kw for p in problems) + (shared_pv if shared_pv is not None else 0.0)
    bats = [p.battery for p in problems if p.has_battery]
    if shared is not None and shared.capacity_kwh > 0:
        bats.append(shared)
    return load, pv, bats


def solve_group(
    problems: list[Problem],
    shared: Battery | None = None,
    shared_pv: np.ndarray | None = None,
    shared_cars: list[Job] | None = None,
) -> GroupSchedule:
    p0 = problems[0]
    n, dt = p0.n, p0.dt_h
    load, pv, bats = pool(problems, shared, shared_pv)
    ev = cars(problems, shared_cars)
    buy, sell = p0.buy, p0.sell
    gi = sum(p.grid.import_limit_kw for p in problems)
    ge = sum(p.grid.export_limit_kw for p in problems)
    K = len(bats)
    exact_lp = bool(np.all(buy > 0) and np.all(buy >= sell))
    # columns: imp, exp, pv, then per battery ch, dis, E(n+1), shortfall; cars; binaries last when needed
    I_IMP, I_EXP, I_PV = 0, n, 2 * n
    at = [3 * n + k * (3 * n + 2) for k in range(K)]
    I_EV = 3 * n + K * (3 * n + 2)
    nv = I_EV + len(ev) * n
    I_BIN = nv
    if not exact_lp:
        nv += n * (K + 1)
    c, lb, ub = np.zeros(nv), np.zeros(nv), np.full(nv, np.inf)
    c[I_IMP : I_IMP + n], ub[I_IMP : I_IMP + n] = dt * buy, gi
    c[I_EXP : I_EXP + n], ub[I_EXP : I_EXP + n] = -dt * sell, ge
    ub[I_PV : I_PV + n] = pv
    integrality = np.zeros(nv)
    rows, cols, vals, lo, hi = [], [], [], [], []
    r, idx = 0, np.arange(n)

    def add(entries, low, high):
        nonlocal r
        for col, coef in entries:
            rows.append(r + idx)
            cols.append(col + idx)
            vals.append(np.full(n, float(coef)))
        lo.append(np.broadcast_to(np.asarray(low, float), (n,)))
        hi.append(np.broadcast_to(np.asarray(high, float), (n,)))
        r += n

    balance = [(I_IMP, 1), (I_PV, 1), (I_EXP, -1)]
    for a in at:
        balance += [(a, -1), (a + n, 1)]
    for k, j in enumerate(ev):
        col = I_EV + k * n
        balance.append((col, -1))
        ub[col : col + n] = np.where(j.allowed, j.power_kw, 0.0)
        # later is worse by a hair, so equal prices give one answer
        c[col : col + n] = 1e-7 * idx
    add(balance, load, load)
    add([(I_EXP, 1), (I_PV, -1)], -np.inf, 0.0)  # only solar is exported, as for a single home
    tail_rows = []
    for k, (a, b) in enumerate(zip(at, bats, strict=True)):
        e = a + 2 * n
        s = e + n + 1
        ub[a : a + n], ub[a + n : a + 2 * n] = b.max_charge_kw, b.max_discharge_kw
        c[a : a + n] = dt * CYCLE_TIE_BREAK_EUR_PER_KWH
        c[a + n : a + 2 * n] = dt * (b.wear_eur_per_kwh + CYCLE_TIE_BREAK_EUR_PER_KWH)
        lb[e : e + n + 1], ub[e : e + n + 1] = b.reserve_kwh, b.capacity_kwh
        lb[e] = ub[e] = b.e0
        c[s] = p0.terminal_value_eur_per_kwh
        add([(e + 1, 1), (e, -1), (a, -b.eta_charge * dt), (a + n, dt / b.eta_discharge)], 0.0, 0.0)
        tail_rows.append((s, e + n, b.e0))
        if not exact_lp:
            u = I_BIN + k * n
            add([(a, 1), (u, -b.max_charge_kw)], -np.inf, 0.0)
            add([(a + n, 1), (u, b.max_discharge_kw)], -np.inf, b.max_discharge_kw)
    if not exact_lp:
        v = I_BIN + K * n
        integrality[I_BIN:], ub[I_BIN:] = 1, 1
        add([(I_IMP, 1), (v, -gi)], -np.inf, 0.0)
        add([(I_EXP, 1), (v, ge)], -np.inf, ge)
    for s, e_end, e0 in tail_rows:
        rows.append(np.array([r, r]))
        cols.append(np.array([s, e_end]))
        vals.append(np.ones(2))
        lo.append(np.array([e0]))
        hi.append(np.array([np.inf]))
        r += 1
    for k, j in enumerate(ev):
        rows.append(np.full(n, r))
        cols.append(I_EV + k * n + idx)
        vals.append(np.full(n, dt))
        lo.append(np.array([j.energy_kwh]))
        hi.append(np.array([j.energy_kwh]))
        r += 1
    A = sparse.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, nv)).tocsc()
    x, _, _ = _solve_highs(c, A, np.concatenate(lo), np.concatenate(hi), lb, ub, integrality, 20.0, 1e-6)
    imp, exp, used = _clean(x[I_IMP : I_IMP + n]), _clean(x[I_EXP : I_EXP + n]), _clean(x[I_PV : I_PV + n])
    ch = np.array([_clean(x[a : a + n]) for a in at]).reshape(K, n)
    dis = np.array([_clean(x[a + n : a + 2 * n]) for a in at]).reshape(K, n)
    soc = np.array([x[a + 2 * n : a + 3 * n + 1] for a in at]).reshape(K, n + 1)
    car = np.array([_clean(x[I_EV + k * n : I_EV + (k + 1) * n]) for k in range(len(ev))]).reshape(len(ev), n)
    g = GroupSchedule(0.0, imp, exp, used, ch, dis, soc, car)
    bad = check_group(problems, g, shared, shared_pv, shared_cars=shared_cars)
    if bad:
        raise InfeasibleError("Joint schedule violates physical limits", {"violations": bad[:10]})
    wear = sum(float(np.sum(dis[k])) * dt * b.wear_eur_per_kwh for k, b in enumerate(bats))
    short = sum(max(0.0, soc[k, 0] - soc[k, -1]) for k in range(K)) * p0.terminal_value_eur_per_kwh
    g.cost_eur = float(np.sum(imp * buy - exp * sell) * dt) + wear + short
    return g


def check_group(
    problems: list[Problem], g: GroupSchedule, shared=None, shared_pv=None, tol: float = 1e-4, shared_cars=None
) -> list[str]:
    """Conservation and limits, re-derived from the inputs and the schedule alone."""
    load, pv, bats = pool(problems, shared, shared_pv)
    dt, bad = problems[0].dt_h, []
    res = g.import_kw + g.pv_used_kw + g.discharge_kw.sum(0) - load - g.car_kw.sum(0) - g.charge_kw.sum(0) - g.export_kw
    if np.max(np.abs(res)) > tol:
        bad.append("energy_balance")
    if np.any(g.pv_used_kw > pv + tol):
        bad.append("solar_available")
    if np.any((g.import_kw > tol) & (g.export_kw > tol)):
        bad.append("simultaneous_import_export")
    for k, j in enumerate(cars(problems, shared_cars)):
        kw = g.car_kw[k]
        if np.any(kw < -tol) or np.any(kw > np.where(j.allowed, j.power_kw, 0.0) + tol):
            bad.append(f"car_{k}_window")
        if abs(float(kw.sum()) * dt - j.energy_kwh) > 1e-3:
            bad.append(f"car_{k}_energy")
    for k, b in enumerate(bats):
        c, d, e = g.charge_kw[k], g.discharge_kw[k], g.soc_kwh[k]
        if np.any(c > b.max_charge_kw + tol) or np.any(d > b.max_discharge_kw + tol):
            bad.append(f"battery_{k}_power")
        if np.any((c > tol) & (d > tol)):
            bad.append(f"battery_{k}_simultaneous")
        if np.any(e < b.reserve_kwh - tol) or np.any(e > b.capacity_kwh + tol):
            bad.append(f"battery_{k}_level")
        if np.max(np.abs(np.diff(e) - b.eta_charge * c * dt + d * dt / b.eta_discharge)) > tol:
            bad.append(f"battery_{k}_dynamics")
    return bad


def slice_battery(b: Battery | None, share: float) -> Battery | None:
    """A virtual share of a battery: every size-like quantity scales, efficiencies and wear do not."""
    if b is None or b.capacity_kwh <= 0 or share <= 0:
        return None
    return b.model_copy(
        update={
            "capacity_kwh": b.capacity_kwh * share,
            "max_charge_kw": b.max_charge_kw * share,
            "max_discharge_kw": b.max_discharge_kw * share,
            "reserve_kwh": b.reserve_kwh * share,
            "initial_soc_kwh": None if b.initial_soc_kwh is None else b.initial_soc_kwh * share,
        }
    )


def slice_cars(js: list[Job] | None, share: float) -> list[Job]:
    """A virtual share of the charging done at shared chargers."""
    return [replace(j, power_kw=j.power_kw * share, energy_kwh=j.energy_kwh * share, default_kw=j.default_kw * share) for j in js or []]


def coalition_costs(
    problems: list[Problem], shared: Battery | None, shared_pv: np.ndarray, shared_cars: list[Job] | None = None
) -> dict[tuple, float]:
    """Joint cost of every group of members, each group bringing its equal share of the shared equipment.

    A group of one is a home acting alone with its share, so savings compare identical total resources.
    """
    n = len(problems)
    out = {(): 0.0}
    for size in range(1, n + 1):
        frac = size / n
        for s in combinations(range(n), size):
            group = [problems[i] for i in s]
            out[s] = solve_group(group, slice_battery(shared, frac), shared_pv * frac, slice_cars(shared_cars, frac)).cost_eur
    return out


def shapley(costs: dict[tuple, float], n: int) -> np.ndarray:
    """Each member's average marginal saving over all joining orders. Sums exactly to the total saving."""

    def v(s: tuple) -> float:
        return sum(costs[(i,)] for i in s) - costs[s]

    phi = np.zeros(n)
    for i in range(n):
        others = [j for j in range(n) if j != i]
        for size in range(n):
            w = factorial(size) * factorial(n - size - 1) / factorial(n)
            for s in combinations(others, size):
                phi[i] += w * (v(tuple(sorted((*s, i)))) - v(s))
    return phi


def allocate(method: str, saving: float, load_kwh: np.ndarray, contributed_kwh: np.ndarray, phi: np.ndarray) -> np.ndarray:
    n = len(load_kwh)
    if method == "marginal":
        return phi
    w = {"equal": np.ones(n), "consumption": load_kwh, "contribution": contributed_kwh}[method]
    if w.sum() <= 1e-9:
        w = np.ones(n)  # nobody brings equipment: contribution has nothing to weigh, so split equally
    return saving * w / w.sum()


def groups_better_apart(alloc: np.ndarray, costs: dict[tuple, float], tol: float = 0.005) -> list[tuple]:
    """Groups that would save more by leaving together than this split gives them (outside the core)."""
    out = []
    for s in costs:
        if 1 <= len(s) < len(alloc):
            alone = sum(costs[(i,)] for i in s) - costs[s]
            if alone > sum(alloc[i] for i in s) + tol:
                out.append(s)
    return out


def gini(x: np.ndarray) -> float | None:
    """0 = everyone gets the same share of the saving. Undefined when the total is not positive."""
    x = np.sort(np.maximum(x, 0))
    if x.sum() <= 1e-9:
        return None
    n = len(x)
    return float((2 * np.sum(np.arange(1, n + 1) * x) / (n * x.sum())) - (n + 1) / n)


def standalone(p: Problem) -> Problem:
    return replace(p, battery=None).without_planning()
