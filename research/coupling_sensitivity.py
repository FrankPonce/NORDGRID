"""How much does the hourly-to-quarter-hourly approximation matter?

The market model gives one price change per hour; homes pay quarter-hourly prices. The product adds the hourly change
equally to all four quarter-hours. Nobody knows the true split, so this experiment replaces it with four others that keep
the same hourly mean (domain/coupling.py) and measures what changes for a home, for a small community and for appliances:

* the bill or saving itself, against the size of the scenario's own effect;
* the regret: what the plan made with the flat split costs extra if another split had been the true one.

This tests ONLY the split inside the hour. It says nothing about errors of the market model itself, which are larger.

    uv run python research/coupling_sensitivity.py            # 60 days, 4 processes, about two minutes
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from nordgrid.data.store import iso
from nordgrid.domain import community as C
from nordgrid.domain import coupling
from nordgrid.domain.evaluate import evaluate
from nordgrid.services import community, everyday, home, scenario
from nordgrid.services.common import NordgridError

OUT = Path(__file__).parent / "results" / "coupling_sensitivity.json"
FIRST, LAST = date(2025, 10, 2), date(2026, 9, 30)  # quarter-hourly day-ahead prices start on 1 October 2025
SCENARIOS = {
    "wind_25": {"wind_scale": 0.25},
    "wind_200": {"wind_scale": 2.0},
    "nuclear_minus_900": {"nuclear_outage_mw": 900},
    "demand_110": {"demand_scale": 1.1},
}
HOUSE = {"consumption": {"annual_kwh": 6000}, "solar": {"capacity_kwp": 6},
         "battery": {"capacity_kwh": 10, "max_charge_kw": 5, "max_discharge_kw": 5, "reserve_kwh": 1}}  # fmt: skip
VILLAGE = ("flat", "student", "family", "battery")


def one_day(d: date) -> dict:
    s0, s1 = home._day_bounds(d, 24)
    rows, short = [], 0
    try:
        house = home.build_problem(home._validate(HOUSE), s0, s1)[0]
        village = [home.build_problem(home._validate(community.PRESETS[k][1]), s0, s1)[0] for k in VILLAGE]
        loads = home.build_problem(everyday._home(2000, "none", everyday.PRESETS, None), s0, s1)[0]
    except NordgridError as e:
        return {"day": d.isoformat(), "skipped": e.code, "rows": [], "short": 0}
    if house.n != 4 * 24:  # daylight-saving days and any hourly-priced day
        return {"day": d.isoformat(), "skipped": "not 96 quarter-hours", "rows": [], "short": 0}
    hours = [iso(t) for t in coupling.hour_of(house.starts_utc)]

    def solve(change, shape):
        h, v, a = (scenario.apply(p, change, shape) for p in (house, village[0], loads))
        vs = [scenario.apply(p, change, shape) for p in village]
        r = home.run_all_policies(h, ("no_battery", "optimised"))
        opt, none = r["optimised"], r["no_battery"]
        joint = C.solve_group(vs)
        alone = sum(C.solve_group([p]).cost_eur for p in vs)
        return {
            "h": h, "opt": opt, "bill": opt.ledger.total_eur, "bill_plain": none.ledger.total_eur,
            "sharing": alone - joint.cost_eur, "a": a,
            "runs": [everyday._run_cost(j, a.buy, a.dt_h)[0] for j in a.flex],
        }  # fmt: skip

    zero = solve({h: 0.0 for h in hours}, "flat")
    for name, sc in SCENARIOS.items():
        try:
            change = scenario.price_change(d, sc)["change"]
            flat = solve(change, "flat")
        except NordgridError as e:
            short += e.code == "INFEASIBLE"
            continue
        except KeyError:
            continue
        for shape in coupling.SHAPES[1:]:
            x = solve(change, shape)
            rows.append(
                {
                    "scenario": name,
                    "shape": shape,
                    "effect_bill": flat["bill"] - zero["bill"],
                    "bill": x["bill"] - flat["bill"],
                    "bill_plain": x["bill_plain"] - flat["bill_plain"],
                    "saving": (x["bill_plain"] - x["bill"]) - (flat["bill_plain"] - flat["bill"]),
                    # the plan made for the flat split, billed at the other split, against the best plan for that split
                    "regret": evaluate(x["h"], flat["opt"].schedule).ledger.total_eur - x["opt"].ledger.total_eur,
                    "sharing": x["sharing"] - flat["sharing"],
                    "appliance_regret": float(
                        sum(np.sum((f - b) * x["a"].buy) for f, b in zip(flat["runs"], x["runs"], strict=True)) * x["a"].dt_h
                    ),
                }
            )
    return {"day": d.isoformat(), "rows": rows, "short": short}


def summarise(rows: list[dict]) -> dict:
    def q(k: str) -> dict:
        v = np.abs([r[k] for r in rows])
        return {"median": round(float(np.median(v)), 4), "p95": round(float(np.percentile(v, 95)), 4), "max": round(float(v.max()), 4)}

    keys = ("effect_bill", "bill", "bill_plain", "saving", "regret", "sharing", "appliance_regret")
    return {"cases": len(rows), **{k: q(k) for k in keys}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    span = (LAST - FIRST).days
    days = [FIRST + timedelta(days=round(k * span / (a.days - 1))) for k in range(a.days)]  # evenly spread over the year
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(one_day, days))
    rows = [r for d in res for r in d["rows"]]
    out = {
        "question": "Does the split of an hourly price change inside the hour matter for homes?",
        "method_in_use": coupling.METHOD,
        "days_tried": len(days),
        "days_used": sum(1 for d in res if d["rows"]),
        "period": [min(d["day"] for d in res if d["rows"]), max(d["day"] for d in res if d["rows"])],
        "cases_left_out_short_of_power": sum(d["short"] for d in res),
        "scenarios": SCENARIOS,
        "units": "EUR per day, absolute difference from the flat split",
        "by_shape": {s: summarise([r for r in rows if r["shape"] == s]) for s in coupling.SHAPES[1:]},
        "all": summarise(rows),
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["by_shape"], indent=1), out["days_used"], out["cases_left_out_short_of_power"], out["period"])


if __name__ == "__main__":
    main()
