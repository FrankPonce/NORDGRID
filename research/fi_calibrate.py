"""Calibrate the Finland reconstruction model on 2025, then score 2026 once (locked test year).

Grid search over the v2 knobs in domain/fi_market.py (nuclear offer price, neighbour curve depth, flexible CHP share,
price-responsive demand share, capacity-proxy quantile). Objective: hourly MAE vs the actual FI day-ahead price on
2025 days only. The frozen winner, v1 and the naive "FI = neighbour" baselines are then scored on 2026, with
paired daily-block bootstrap CIs.

Still a historical reconstruction (same-auction neighbour prices): it explains, it does not forecast.

    uv run python research/fi_calibrate.py
"""

from __future__ import annotations

import itertools
import json
import pickle
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from nordgrid.data.store import Store
from nordgrid.domain.fi_market import ASSUMPTIONS, prepare_day, solve_prepared

CACHE = Path("data/cache/fi_days.pkl")
TRAIN = (date(2025, 1, 8), date(2025, 12, 31))
TEST = (date(2026, 1, 1), date(2026, 12, 15))
GRID = {
    "nuclear_mc": [0.0, 4.0, 8.0],
    "neighbour_block_mw": [None, 300.0, 800.0],
    "chp_flex_share": [0.0, 0.3],
    "demand_flex_share": [0.0, 0.06],
    "cap_quantile": [0.995, 0.95],
}


def days(a: date, b: date) -> list[date]:
    return [a + timedelta(days=k) for k in range((b - a).days + 1)]


def load_inputs() -> dict:
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    store = Store()
    out = {}
    for d in days(TRAIN[0], TEST[1]):
        p = prepare_day(store, d)
        if not np.isnan(p["price_FI"]).any():
            out[d] = p
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(out))
    return out


def run(inputs: dict, period: tuple[date, date], a: dict):
    model, actual, se1, se3, ee, imp_m, imp_a, daily = [], [], [], [], [], [], [], []
    for d in days(*period):
        if d not in inputs:
            continue
        try:
            r = solve_prepared(inputs[d], a)
        except Exception:  # noqa: BLE001 - counted as skipped
            r = None
        if r is None:
            continue
        model.append(r.price_model)
        actual.append(r.price_actual)
        se1.append(r.neighbour_prices["SE1"])
        se3.append(r.neighbour_prices["SE3"])
        ee.append(r.neighbour_prices["EE"])
        imp_m.append(r.net_import_model)
        imp_a.append(r.net_import_measured)
        daily.append((float(np.mean(np.abs(r.price_model - r.price_actual))),
                      float(np.mean(np.abs(r.neighbour_prices["SE1"] - r.price_actual)))))
    cat = lambda xs: np.concatenate(xs)  # noqa: E731
    return {"model": cat(model), "actual": cat(actual), "se1": cat(se1), "se3": cat(se3), "ee": cat(ee),
            "imp_m": cat(imp_m), "imp_a": cat(imp_a), "daily": np.array(daily)}


def summarise(R: dict) -> dict:
    y, m, se1 = R["actual"], R["model"], R["se1"]
    act_dec, mod_dec = np.abs(y - se1) > 1, np.abs(m - se1) > 1
    tp = int(np.sum(act_dec & mod_dec))
    ok = ~np.isnan(R["imp_a"])
    return {
        "hours": int(len(y)), "days": int(len(R["daily"])),
        "mae": round(float(np.mean(np.abs(m - y))), 2), "rmse": round(float(np.sqrt(np.mean((m - y) ** 2))), 2),
        "bias": round(float(np.mean(m - y)), 2), "corr": round(float(np.corrcoef(m, y)[0, 1]), 3),
        "decoupling": {"actual_share": round(float(act_dec.mean()), 3), "model_share": round(float(mod_dec.mean()), 3),
                       "precision": round(tp / max(1, int(mod_dec.sum())), 3), "recall": round(tp / max(1, int(act_dec.sum())), 3)},
        "mae_when_decoupled": round(float(np.mean(np.abs(m - y)[act_dec])), 2),
        "mae_when_coupled": round(float(np.mean(np.abs(m - y)[~act_dec])), 2),
        "net_import": {"model_mean": round(float(R["imp_m"][ok].mean()), 1), "measured_mean": round(float(R["imp_a"][ok].mean()), 1),
                       "corr": round(float(np.corrcoef(R["imp_m"][ok], R["imp_a"][ok])[0, 1]), 3)},
    }


def block_ci(diff: np.ndarray, block: int = 7, n: int = 4000) -> list[float]:
    nb = len(diff) // block
    b = diff[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(3)
    s = [b[rng.integers(0, nb, nb)].mean() for _ in range(n)]
    return [round(float(x), 2) for x in np.percentile(s, [2.5, 97.5])]


def main() -> None:
    t0 = time.perf_counter()
    inputs = load_inputs()
    print(f"inputs ready: {len(inputs)} days ({time.perf_counter() - t0:.0f}s)", file=sys.stderr, flush=True)
    trials = []
    for values in itertools.product(*GRID.values()):
        a = {**ASSUMPTIONS, **dict(zip(GRID, values, strict=True))}
        R = run(inputs, TRAIN, a)
        mae = float(np.mean(np.abs(R["model"] - R["actual"])))
        trials.append((mae, dict(zip(GRID, values, strict=True))))
    trials.sort(key=lambda t: t[0])
    best = {**ASSUMPTIONS, **trials[0][1]}
    print(f"grid done ({time.perf_counter() - t0:.0f}s); best train MAE {trials[0][0]:.2f}", file=sys.stderr, flush=True)

    # the locked test year, scored once
    v1_test, v2_test = run(inputs, TEST, ASSUMPTIONS), run(inputs, TEST, best)
    v1_train, v2_train = run(inputs, TRAIN, ASSUMPTIONS), run(inputs, TRAIN, best)
    y = v2_test["actual"]
    out = {
        "protocol": {"train": [str(TRAIN[0]), str(TRAIN[1])], "test_locked": [str(TEST[0]), str(TEST[1])],
                     "objective": "hourly MAE on train", "grid": {k: [str(x) for x in v] for k, v in GRID.items()}},
        "best_params": trials[0][1], "top5_train": [{"train_mae": round(m, 2), **p} for m, p in trials[:5]],
        "train": {"v1": summarise(v1_train), "v2": summarise(v2_train)},
        "test": {"v1": summarise(v1_test), "v2": summarise(v2_test),
                 "baselines_mae": {"FI=SE1": round(float(np.mean(np.abs(v2_test["se1"] - y))), 2),
                                   "FI=SE3": round(float(np.mean(np.abs(v2_test["se3"] - y))), 2),
                                   "FI=EE": round(float(np.mean(np.abs(v2_test["ee"] - y))), 2)},
                 "v2_minus_v1_daily_mae_ci95": block_ci(v2_test["daily"][:, 0] - v1_test["daily"][:, 0]),
                 "v2_minus_FI=SE1_daily_mae_ci95": block_ci(v2_test["daily"][:, 0] - v2_test["daily"][:, 1])},
        "kind": "historical reconstruction (diagnostic; uses same-auction neighbour prices)",
    }
    Path("research/results/fi_calibration.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
