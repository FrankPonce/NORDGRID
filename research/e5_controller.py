"""Research E5: does the fast controller of ADR-0013 match the solver-based planners of E1 on the same homes?

Same homes, disturbance, prices, battery and cost rule as E1 (hourly, 2026-01-05..2026-12-20). The controller differs in one way
that matters: it reads its own meter in the present hour, while E1's planners fix their set-point from the forecast.

    uv run --no-sync python research/e5_controller.py
"""

from __future__ import annotations

import json
import time
from datetime import timedelta

import e1_battery_value as e1
import numpy as np

from nordgrid.data.store import ROOT
from nordgrid.domain import controller
from nordgrid.domain.checker import check_schedule
from nordgrid.domain.policies import simulate


def main() -> None:
    old = json.loads((ROOT / "research/results/e1_battery_value.json").read_text(encoding="utf-8"))["homes"]
    out = {}
    for home in e1.HOMES:
        inp = e1.load_inputs(home)
        i, j = inp["starts"].index(e1.utc(e1.FIRST)), inp["starts"].index(e1.utc(e1.LAST + timedelta(days=1)))
        s, hour = slice(i, j), np.array([t.astimezone(e1.HEL).hour for t in inp["starts"]])
        p = e1.prob(inp, i, j, e1.BAT, None)
        net = p.load_kw - p.pv_kw
        ref = float(np.where(net > 0, net * p.buy, net * p.sell).sum())
        out[home] = {"e1_saving_eur": {k: old[home]["policies"][k]["saving_eur"] for k in ("daily_plan", "mpc_extended", "perfect")}}
        for name in ("without_hindsight", "perfect"):
            t0 = time.time()
            sp = (
                controller.replay_perfect(p)
                if name == "perfect"
                else controller.replay(p, inp["day"][s], hour[s], inp["load_fc"][s], inp["pv_fc"][s])
            )
            seconds = time.time() - t0
            q = simulate(p, sp, name)
            wear = q.discharge_kw * e1.BAT.wear_eur_per_kwh
            cost = float((q.import_kw * p.buy - q.export_kw * p.sell + wear).sum())
            cost += (p.start_energy - float(q.soc_kwh[-1])) * float(p.buy.mean())
            out[home][name] = {"saving_eur": round(ref - cost, 2), "violations": len(check_schedule(p, q)), "seconds": round(seconds, 1)}
        out[home]["share_of_perfect"] = round(out[home]["without_hindsight"]["saving_eur"] / out[home]["perfect"]["saving_eur"], 3)
    (ROOT / "research/results/e5_controller.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
