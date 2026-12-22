"""Research E1/E4: what is a schedule worth when load, sun and future prices are not known?

Setup (fixed before running):
* Real FI day-ahead prices, hourly means, Helsinki days 2026-01-05..2026-12-20. Two synthetic homes.
* The home's true load and solar are the synthetic profiles with seeded disturbance: load x AR(1) lognormal noise
  (sd 0.30, 0.7/h), solar x a daily cloud factor (Beta(2,1.3)/mean) x hourly noise. Policies see only forecasts:
  load = mean of the same hour on the previous 7 days, solar = profile without the disturbance.
* Prices for day D+1 become known at 14:00 on day D. Every policy carries its own battery level all year.
* Policies: no battery; three rules; one plan per day at midnight (`daily_plan`); re-planning every hour on known
  prices (`mpc_known`); the same with yesterday's prices repeated beyond the known hours, 36 h horizon
  (`mpc_extended`); five joint scenarios with a common first hour (`mpc_scenarios`); perfect foresight in 7-day
  blocks (`perfect`), an upper bound nobody can reach.
* Cost: grid cost + 3 c/kWh wear + change in stored energy at the year's mean price. Infeasible steps are rejected.
* Paired weekly block bootstrap for differences. Sensitivity: 5/10/15 kWh, round trip 80/90/95 %, wear 0/3/6 c/kWh.

    uv run --no-sync python research/e1_battery_value.py
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime, timedelta

import numpy as np
from scipy import sparse

from nordgrid.data.store import ROOT, Store
from nordgrid.domain.checker import check_schedule
from nordgrid.domain.fi_market import hourly
from nordgrid.domain.models import Battery, Consumption, GridConnection, Location, Solar, Tariff
from nordgrid.domain.optimiser import _solve_highs, optimise
from nordgrid.domain.policies import HEL, policy_setpoints, simulate
from nordgrid.domain.problem import Problem
from nordgrid.domain.synthetic import load_profile_kw, solar_profile_kw
from nordgrid.forecast.models import block_ci

FIRST, LAST = date(2026, 1, 5), date(2026, 12, 20)
HOMES = {
    "solar_house": (Consumption(annual_kwh=6000), Solar(capacity_kwp=6)),
    "heat_pump_house": (Consumption(annual_kwh=9000, heating="heat_pump"), Solar()),
}
BAT = Battery(capacity_kwh=10, reserve_kwh=1)
GRID, TARIFF = GridConnection(), Tariff()
S, H = 5, 36


def utc(d: date) -> datetime:
    return datetime.combine(d, datetime.min.time(), HEL).astimezone(UTC)


def load_inputs(home: str) -> dict:
    c, sol = HOMES[home]
    a, b = utc(FIRST - timedelta(days=8)), utc(LAST + timedelta(days=3))
    n = int((b - a).total_seconds() // 3600)
    starts = [a + timedelta(hours=k) for k in range(n)]
    price = hourly(Store(ROOT / "data"), "da_price", "FI", a, b, "energy_charts")
    base, sun = load_profile_kw(starts, 1.0, c), solar_profile_kw(starts, 1.0, sol, Location())
    rng = np.random.default_rng(20261222)
    z = np.zeros(n)
    for k in range(1, n):
        z[k] = 0.7 * z[k - 1] + np.sqrt(1 - 0.49) * rng.normal()
    load = base * np.exp(0.30 * z - 0.045)
    day = np.array([t.astimezone(HEL).date().toordinal() for t in starts])
    clouds = {d: rng.beta(2, 1.3) / (2 / 3.3) for d in np.unique(day)}
    pv = sun * np.array([clouds[d] for d in day]) * np.clip(1 + 0.15 * rng.normal(size=n), 0, None)
    pv = np.minimum(pv, sol.capacity_kwp)
    load_fc = np.array([np.mean(load[[k - 24 * j for j in range(1, 8) if k - 24 * j >= 0]]) if k >= 24 else base[k] for k in range(n)])
    return dict(starts=starts, price=price, load=load, pv=pv, load_fc=load_fc, pv_fc=sun, day=day)


def prob(inp, i, j, bat, e0, load=None, pv=None, price=None):
    s = slice(i, j)
    return Problem(inp["starts"][s], 1.0, inp["load"][s] if load is None else load, inp["pv"][s] if pv is None else pv, inp["price"][s] if price is None else price, bat, GRID, TARIFF, e0_kwh=e0)


def scenario_step(buy, sell, load, pv, b: Battery, e0: float) -> float:
    """First-hour battery power (+ charge) minimising the mean cost over scenarios that share that first hour."""
    ns, n = load.shape
    w = 1 / ns
    size = 6 * n + 2  # imp exp pv ch dis u E(1..n) short ; E0 fixed
    size = 7 * n + 1
    nv = ns * size
    c, lb, ub, integ = np.zeros(nv), np.zeros(nv), np.full(nv, np.inf), np.zeros(nv)
    need_bin = bool(np.any(buy <= 0) or np.any(buy < sell))
    R, C, V, lo, hi, r, t = [], [], [], [], [], 0, np.arange(n)

    def add(entries, low, high, m=n):
        nonlocal r
        for col, v in entries:
            R.append(r + np.arange(m))
            C.append(np.asarray(col))
            V.append(np.full(m, float(v)))
        lo.append(np.broadcast_to(np.asarray(low, float), (m,)))
        hi.append(np.broadcast_to(np.asarray(high, float), (m,)))
        r += m

    for s in range(ns):
        o = s * size
        imp, exp, p, ch, dis, u, e = (o + k * n + t for k in range(7))
        short = o + 7 * n
        c[imp], c[exp], c[dis], c[short] = w * buy[s], -w * sell[s], w * b.wear_eur_per_kwh, w * max(0.0, buy[s].mean())
        ub[imp], ub[exp], ub[p], ub[ch], ub[dis], ub[u] = GRID.import_limit_kw, GRID.export_limit_kw, pv[s], b.max_charge_kw, b.max_discharge_kw, 1
        lb[e], ub[e] = b.reserve_kwh, b.capacity_kwh
        if need_bin:
            integ[u] = 1
        add([(imp, 1), (p, 1), (dis, 1), (ch, -1), (exp, -1)], load[s], load[s])
        add([(exp, 1), (p, -1)], -np.inf, 0)
        add([(ch, 1), (u, -b.max_charge_kw)], -np.inf, 0)
        add([(dis, 1), (u, b.max_discharge_kw)], -np.inf, b.max_discharge_kw)
        add([(e[1:], 1), (e[:-1], -1), (ch[1:], -b.eta_charge), (dis[1:], 1 / b.eta_discharge)], 0, 0, n - 1)
        add([(e[:1], 1), (ch[:1], -b.eta_charge), (dis[:1], 1 / b.eta_discharge)], e0, e0, 1)
        add([([short], 1), (e[-1:], 1)], e0, np.inf, 1)
        if s:
            add([([ch[0]], 1), ([3 * n], -1)], 0, 0, 1)
            add([([dis[0]], 1), ([4 * n], -1)], 0, 0, 1)
    A = sparse.coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(r, nv)).tocsc()
    x, _, _ = _solve_highs(c, A, np.concatenate(lo), np.concatenate(hi), lb, ub, integ, 5.0, 1e-4)
    return float(x[3 * n] - x[4 * n])


def day_task(args):
    """All causal policies need the battery level of the day before, so one worker runs one policy on one home."""
    home, policy, bat = args
    inp = load_inputs(home)
    n = len(inp["starts"])
    i0 = next(k for k, t in enumerate(inp["starts"]) if t == utc(FIRST))
    i1 = next(k for k, t in enumerate(inp["starts"]) if t == utc(LAST + timedelta(days=1)))
    from nordgrid.domain.tariff import buy_price_eur_per_kwh as buyf
    from nordgrid.domain.tariff import sell_price_eur_per_kwh as sellf

    imp, exp, dis = np.zeros(n), np.zeros(n), np.zeros(n)
    soc, k, bad = bat.e0 if bat else 0.0, i0, 0
    t0, solves = time.time(), 0
    rng = np.random.default_rng(7)
    bounds = [x for x in range(i0, i1 + 1) if x == i1 or inp["day"][x] != inp["day"][x - 1]]
    price = inp["price"]

    def apply(i, j, sp):
        nonlocal soc, bad
        q = prob(inp, i, j, bat, soc)
        s = simulate(q, sp, policy)
        bad += len(check_schedule(q, s))
        imp[i:j], exp[i:j], dis[i:j] = s.import_kw, s.export_kw, s.discharge_kw
        soc = float(s.soc_kwh[-1])

    if policy == "perfect":
        for x in range(0, len(bounds) - 1, 7):
            i, j = bounds[x], bounds[min(x + 7, len(bounds) - 1)]
            q = prob(inp, i, j, bat, soc)
            s = optimise(q, 10.0, 1e-4)
            bad += len(check_schedule(q, s))
            solves += 1
            imp[i:j], exp[i:j], dis[i:j] = s.import_kw, s.export_kw, s.discharge_kw
            soc = float(s.soc_kwh[-1])
    elif policy.startswith("mpc"):
        for k in range(i0, i1):
            here = inp["day"][k]
            known_to = here + (1 if inp["starts"][k].astimezone(HEL).hour >= 14 else 0)
            end = k
            while end < n and inp["day"][end] <= known_to:
                end += 1
            pr = price[k:end]
            if policy != "mpc_known" and end < k + H:
                m = k + H - end  # beyond the known hours: the price 24 or 48 h earlier, whichever is known
                ext = [price[t - 24] if t - 24 < end else price[t - 48] for t in range(end, end + m)]
                pr, end = np.r_[pr, ext], end + m
            elif policy != "mpc_known":
                pr, end = pr[:H], k + H
            lf, pf = inp["load_fc"][k:end].copy(), inp["pv_fc"][k:end].copy()
            solves += 1
            if policy == "mpc_scenarios":
                m = len(pr)
                known = np.array([inp["day"][t] <= known_to for t in range(k, end)])
                lo = lf * np.exp(0.3 * rng.normal(size=(S, 1)) + 0.15 * rng.normal(size=(S, m)))
                su = pf * (rng.beta(2, 1.3, size=(S, 1)) / (2 / 3.3))
                hist = [np.array([price[t - 24 * j] if t - 24 * j <= k else price[t - 24 * (j + 1)] if t - 24 * (j + 1) <= k else np.nan for t in range(k, end)]) for j in range(1, S + 1)]
                ps = np.array([np.where(known, pr, np.where(np.isnan(h), pr, h)) for h in hist])
                sp = scenario_step(np.array([buyf(TARIFF, x) for x in ps]), np.array([sellf(TARIFF, x) for x in ps]), lo, su, bat, soc)
            else:
                s = optimise(prob(inp, k, end, bat, soc, lf, pf, pr), 5.0, 1e-4)
                sp = float(s.charge_kw[0] - s.discharge_kw[0])
            apply(k, k + 1, np.array([sp]))
    else:
        for i, j in zip(bounds, bounds[1:], strict=False):
            q = prob(inp, i, j, bat, soc, inp["load_fc"][i:j], inp["pv_fc"][i:j])
            if policy == "daily_plan":
                s = optimise(q, 10.0, 1e-4)
                sp = s.charge_kw - s.discharge_kw
                solves += 1
            elif policy == "self_consumption":
                sp = inp["pv"][i:j] - inp["load"][i:j]  # reacts to the meter, needs no forecast
            else:
                sp = policy_setpoints(q, policy) if bat else np.zeros(j - i)
            apply(i, j, sp)
    buy, sell = buyf(TARIFF, price), sellf(TARIFF, price)
    cost = imp * buy - exp * sell + dis * (bat.wear_eur_per_kwh if bat else 0)
    daily = np.array([cost[i:j].sum() for i, j in zip(bounds, bounds[1:], strict=False)])
    end_value = ((bat.e0 if bat else 0) - soc) * float(np.mean(buy[i0:i1]))
    return dict(home=home, policy=policy, daily=daily.tolist(), end_value=end_value, violations=bad,
                discharged_kwh=float(dis[i0:i1].sum()), peak_kw=float(imp[i0:i1].max()), seconds=round(time.time() - t0, 1), solves=solves)  # fmt: skip


def sens_task(args):
    cap, eff, wear = args
    e = float(np.sqrt(eff))
    b = Battery(capacity_kwh=cap, max_charge_kw=5, max_discharge_kw=5, reserve_kwh=0.1 * cap, eta_charge=e, eta_discharge=e, wear_eur_per_kwh=wear)
    r = day_task(("solar_house", "daily_plan", b))
    return cap, eff, wear, sum(r["daily"]) + r["end_value"], r["violations"]


def main():
    policies = ["no_battery", "self_consumption", "fixed_window", "cheapest_period", "daily_plan", "mpc_known", "mpc_extended", "mpc_scenarios", "perfect"]
    tasks = [(h, p, None if p == "no_battery" else BAT) for p in reversed(policies) for h in HOMES]
    t0 = time.time()
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        runs = list(ex.map(day_task, tasks))
        sens = list(ex.map(sens_task, [(c, e, w) for c in (5, 10, 15) for e in (0.8, 0.9, 0.95) for w in (0.0, 0.03, 0.06)]))
    days = len(runs[0]["daily"])
    out = {"period": [FIRST.isoformat(), LAST.isoformat()], "days": days, "battery": BAT.model_dump(), "homes": {}, "seconds": 0}
    for h in HOMES:
        R = {r["policy"]: r for r in runs if r["home"] == h}
        base = np.array(R["no_battery"]["daily"])
        best = base.sum() - sum(R["perfect"]["daily"]) - R["perfect"]["end_value"]
        plan = np.array(R["daily_plan"]["daily"])
        out["homes"][h] = {"cost_without_battery_eur": round(float(base.sum()), 2), "policies": {}}
        for p in policies[1:]:
            d = np.array(R[p]["daily"])
            save = float(base.sum() - d.sum() - R[p]["end_value"])
            out["homes"][h]["policies"][p] = {
                "saving_eur": round(save, 2),
                "share_of_perfect": round(save / best, 3),
                "saving_ci95_eur": [round(-x * days, 1) for x in reversed(block_ci(d - base))],
                "vs_daily_plan_eur_ci95": None if p == "daily_plan" else [round(-x * days, 1) for x in reversed(block_ci(d - plan))],
                "discharged_kwh": round(R[p]["discharged_kwh"]),
                "peak_import_kw": round(R[p]["peak_kw"], 2),
                "violations": R[p]["violations"],
                "ms_per_solve": None if not R[p]["solves"] else round(1000 * R[p]["seconds"] / R[p]["solves"], 1),
            }
    base = out["homes"]["solar_house"]["cost_without_battery_eur"]
    out["sensitivity_daily_plan_solar_house"] = [
        {"capacity_kwh": c, "round_trip": e, "wear_eur_per_kwh": w, "saving_eur": round(base - cost, 2), "violations": v} for c, e, w, cost, v in sens
    ]
    out["seconds"] = round(time.time() - t0)
    (ROOT / "research/results/e1_battery_value.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["homes"], indent=1), out["seconds"])


if __name__ == "__main__":
    main()
