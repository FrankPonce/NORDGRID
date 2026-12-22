"""Baseline policies (research E1) and a shared physical simulator.

Every heuristic produces battery *set-points*; :func:`simulate` clips them to the
physical limits so that every baseline is feasible by construction. The
independent checker still verifies each result.

Policies
--------
no_battery        same house with no battery (the reference for savings)
self_consumption  charge from solar surplus, discharge to cover deficit (typical default mode)
fixed_window      charge at full power 02:00-05:00 local, cover load 17:00-21:00 local
cheapest_period   per local day: charge in the k cheapest intervals, cover load in the k most expensive
optimised         deterministic MILP on published prices (see optimiser.py)
"""

from __future__ import annotations

import math
from dataclasses import replace
from zoneinfo import ZoneInfo

import numpy as np

from .optimiser import optimise
from .problem import Problem, Schedule

HEL = ZoneInfo("Europe/Helsinki")
POLICIES = ("no_battery", "self_consumption", "fixed_window", "cheapest_period", "optimised")
# only when the household has movable loads: how much of the saving needs no battery at all
SHIFT_ONLY = "shift_only"
POLICY_LABELS = {
    "no_battery": "No battery",
    "self_consumption": "Solar self-consumption (rule)",
    "fixed_window": "Fixed night-charge schedule",
    "cheapest_period": "Cheapest-period heuristic",
    "optimised": "NORDGRID optimiser (MILP)",
    "shift_only": "Moving loads only, no battery",
}


def simulate(
    p: Problem, setpoint_kw: np.ndarray, policy: str, load_following_discharge: bool = True
) -> Schedule:
    """Apply battery set-points (+charge / -discharge, kW) under physical limits."""
    n, dt = p.n, p.dt_h
    ch = np.zeros(n)
    dis = np.zeros(n)
    imp = np.zeros(n)
    exp = np.zeros(n)
    pv_used = p.pv_kw.copy()
    soc = np.zeros(n + 1)
    soc[0] = p.start_energy
    b = p.battery if p.has_battery else None
    gi, ge = p.grid.import_limit_kw, p.grid.export_limit_kw

    for t in range(n):
        e = soc[t]
        sp = float(setpoint_kw[t]) if b else 0.0
        surplus = p.pv_kw[t] - p.load_kw[t]
        if b and sp > 0:
            c = min(sp, b.max_charge_kw, max(0.0, (b.capacity_kwh - e) / (b.eta_charge * dt)))
            if not b.allow_grid_charging:
                c = min(c, max(0.0, surplus))
            # do not breach the import limit by charging
            c = min(c, max(0.0, gi - (p.load_kw[t] - p.pv_kw[t])))
            ch[t] = max(0.0, c)
        elif b and sp < 0:
            d = min(-sp, b.max_discharge_kw, max(0.0, (e - b.reserve_kwh) * b.eta_discharge / dt))
            if load_following_discharge or not b.allow_export_from_battery:
                d = min(d, max(0.0, -surplus))
            dis[t] = max(0.0, d)
        net = p.load_kw[t] + ch[t] - dis[t] - p.pv_kw[t]
        if net >= 0:
            imp[t] = net
        else:
            exp[t] = min(-net, ge)
            pv_used[t] = p.pv_kw[t] - (-net - exp[t])  # curtail what cannot be exported
        soc[t + 1] = e + b.eta_charge * ch[t] * dt - dis[t] * dt / b.eta_discharge if b else 0.0
        if b:
            soc[t + 1] = min(max(soc[t + 1], b.reserve_kwh), b.capacity_kwh)  # guard float drift only
    return Schedule(policy, imp, exp, ch, dis, pv_used, soc)


def _local_hours(p: Problem) -> np.ndarray:
    return np.array([s.astimezone(HEL).hour + s.astimezone(HEL).minute / 60 for s in p.starts_utc])


def _local_days(p: Problem) -> np.ndarray:
    return np.array([s.astimezone(HEL).date().toordinal() for s in p.starts_utc])


def policy_setpoints(p: Problem, policy: str) -> np.ndarray:
    n = p.n
    if policy == "no_battery" or not p.has_battery:
        return np.zeros(n)
    b = p.battery
    if policy == "self_consumption":
        return p.pv_kw - p.load_kw
    if policy == "fixed_window":
        h = _local_hours(p)
        sp = np.zeros(n)
        sp[(h >= 2) & (h < 5)] = b.max_charge_kw
        sp[(h >= 17) & (h < 21)] = -b.max_discharge_kw
        return sp
    if policy == "cheapest_period":
        sp = np.zeros(n)
        buy = p.buy
        days = _local_days(p)
        k = max(1, math.ceil((b.capacity_kwh - b.reserve_kwh) / (b.max_charge_kw * b.eta_charge * p.dt_h)))
        for d in np.unique(days):
            ids = np.nonzero(days == d)[0]
            order = ids[np.argsort(buy[ids], kind="stable")]
            cheap, dear = order[:k], order[::-1][:k]
            # only arbitrage if the spread beats losses and wear
            if np.mean(buy[dear]) * b.round_trip_efficiency - np.mean(buy[cheap]) > b.wear_eur_per_kwh:
                sp[cheap] = b.max_charge_kw
                sp[dear] = -b.max_discharge_kw
        return sp
    raise ValueError(f"unknown heuristic policy {policy!r}")


def problem_for(p: Problem, policy: str) -> Problem:
    """The no-battery reference is the same house with the battery removed."""
    if policy == "optimised":
        return p
    if policy == SHIFT_ONLY:
        return replace(p, battery=None, e0_kwh=None)
    if policy == "no_battery":
        return replace(p, battery=None, e0_kwh=None).without_planning()
    return p.without_planning()  # rule-based policies do not plan movable loads


def run_policy(p: Problem, policy: str) -> Schedule:
    if policy not in POLICIES and policy != SHIFT_ONLY:
        raise ValueError(f"unknown policy {policy!r}; expected one of {POLICIES}")
    q = problem_for(p, policy)
    if policy in ("optimised", SHIFT_ONLY):
        s = optimise(q)
        s.policy = policy
        return s
    if policy == "no_battery":
        return simulate(q, np.zeros(p.n), "no_battery")
    return simulate(q, policy_setpoints(q, policy), policy)
