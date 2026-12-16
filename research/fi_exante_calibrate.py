"""Choose the ex-ante input treatment for the fundamental forecast on 2025 only; score the winner once on 2026.

Variants (domain/fi_market.materialise): CHP persisted from the previous day vs split into must-run (10th pct) +
flexible (to 90th pct) offered at chp_flex_mc; hydro from the previous day vs the 7-day mean. Every input is read
point-in-time at the 11:15 CET origin on D-1. Day-weighted MAE vs the actual FI price (hourly mean). Baseline:
naive_1d at hourly resolution (same CET hour of the origin's delivery day).

    uv run python research/fi_exante_calibrate.py
"""

from __future__ import annotations

import json
import pickle
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from nordgrid.data.store import Store
from nordgrid.domain.fi_market import (
    CALIBRATED_V2,
    EXANTE_ORIGIN_CET,
    hourly,
    materialise,
    prepare_exante,
    solve_prepared,
)

BRU = ZoneInfo("Europe/Brussels")
CACHE = Path("data/cache/fi_exante_days.pkl")
TRAIN, TEST = (date(2025, 1, 9), date(2025, 12, 31)), (date(2026, 1, 1), date(2026, 12, 17))
VARIANTS = {
    "v1 persist/prev": {"exante_chp": "persist", "exante_hydro": "prev"},
    "persist/mean7": {"exante_chp": "persist", "exante_hydro": "mean7"},
    **{f"split@{mc:.0f}/{hy}": {"exante_chp": "split", "chp_flex_mc": mc, "exante_hydro": hy}
       for mc in (40.0, 70.0, 110.0) for hy in ("prev", "mean7")},
}


def days(a: date, b: date) -> list[date]:
    return [a + timedelta(days=k) for k in range((b - a).days + 1)]


def load(store: Store) -> dict:
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    out = {}
    for d in days(TRAIN[0], TEST[1]):
        origin = datetime.combine(d - timedelta(days=1), EXANTE_ORIGIN_CET, BRU)
        p = prepare_exante(store, d, origin)
        start = p["hours"][0]
        actual = hourly(store, "da_price", "FI", start, start + timedelta(hours=len(p["hours"])), "energy_charts")
        # naive_1d at hourly resolution: same CET hour on the origin's delivery day (known at origin)
        prev_start = datetime.combine(d - timedelta(days=1), datetime.min.time(), BRU).astimezone(start.tzinfo)
        prev = hourly(store, "da_price", "FI", prev_start, prev_start + timedelta(hours=25), "energy_charts", origin)
        naive = np.array([prev[min(h.astimezone(BRU).hour, len(prev) - 1)] for h in p["hours"]])
        out[d] = (p, actual, naive)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(out))
    return out


def evaluate(cache: dict, period, a: dict) -> dict:
    model_d, naive_d, sq_m, sq_n, n, abst = [], [], 0.0, 0.0, 0, 0
    for d in days(*period):
        if d not in cache:
            continue
        p, actual, naive = cache[d]
        try:
            r = solve_prepared(materialise(p, a), a)
        except Exception:  # noqa: BLE001
            r = None
        if r is None or r.skipped_hours or np.isnan(actual).any() or np.isnan(naive).any():
            abst += 1
            continue
        e_m, e_n = r.price_model - actual, naive - actual
        model_d.append(float(np.mean(np.abs(e_m))))
        naive_d.append(float(np.mean(np.abs(e_n))))
        sq_m += float(np.sum(e_m ** 2))
        sq_n += float(np.sum(e_n ** 2))
        n += len(actual)
    m, b = np.array(model_d), np.array(naive_d)
    return {"days": len(m), "abstained_days": abst, "mae": round(float(m.mean()), 2), "naive_1d_mae": round(float(b.mean()), 2),
            "rmse": round((sq_m / n) ** 0.5, 2), "naive_1d_rmse": round((sq_n / n) ** 0.5, 2), "_daily": (m, b)}


def block_ci(diff: np.ndarray, block: int = 7, n: int = 4000) -> list[float]:
    nb = len(diff) // block
    bl = diff[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(9)
    s = [bl[rng.integers(0, nb, nb)].mean() for _ in range(n)]
    return [round(float(x), 2) for x in np.percentile(s, [2.5, 97.5])]


def main() -> None:
    cache = load(Store())
    train = {name: evaluate(cache, TRAIN, {**CALIBRATED_V2, **v}) for name, v in VARIANTS.items()}
    best = min(train, key=lambda k: train[k]["mae"])
    a_best, a_v1 = {**CALIBRATED_V2, **VARIANTS[best]}, {**CALIBRATED_V2, **VARIANTS["v1 persist/prev"]}
    t_best, t_v1 = evaluate(cache, TEST, a_best), evaluate(cache, TEST, a_v1)
    out = {
        "protocol": "variants ranked on 2025 day-weighted MAE only; winner scored once on 2026",
        "train_2025": {k: {kk: vv for kk, vv in v.items() if kk != "_daily"} for k, v in train.items()},
        "winner": best, "winner_params": VARIANTS[best],
        "test_2026": {"winner": {k: v for k, v in t_best.items() if k != "_daily"},
                      "v1": {k: v for k, v in t_v1.items() if k != "_daily"},
                      "winner_minus_naive_ci95": block_ci(t_best["_daily"][0] - t_best["_daily"][1]),
                      "winner_minus_v1_ci95": block_ci(t_best["_daily"][0] - t_v1["_daily"][0])
                      if len(t_best["_daily"][0]) == len(t_v1["_daily"][0]) else None},
    }
    Path("research/results/fi_exante_calibration.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
