"""B01 head-to-head: fundamental_v2 vs fundamental_v1 and naive baselines on identical targets (backtest track).

Only targets that every compared model forecast are used. Each delivery day weighs equally (15-minute days would
otherwise count four times an hourly day). 2025 and 2026 are reported separately: fundamental models were
calibrated / chosen on 2025, so only 2026 is fully out-of-sample. CIs: paired 7-day block bootstrap.

    uv run python research/b01_compare.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from nordgrid.data.store import Store

MODELS = ("fundamental_v2", "naive_1d", "mean_7d", "naive_7d")


def block_ci(diff: np.ndarray, block: int = 7, n: int = 4000) -> list[float]:
    nb = len(diff) // block
    b = diff[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(5)
    s = [b[rng.integers(0, nb, nb)].mean() for _ in range(n)]
    return [round(float(x), 2) for x in np.percentile(s, [2.5, 97.5])]


def main() -> None:
    store = Store()
    q = ("SELECT p.model, p.target_start_utc, p.value, s.actual FROM predictions p JOIN scores s ON s.prediction_id=p.id "
         "WHERE p.track='backtest' AND p.benchmark='B01_fi_da_price' AND p.target_start_utc >= '2025-01-08' "
         f"AND p.model IN ({','.join('?' * len(MODELS))})")
    by_target: dict[str, dict] = defaultdict(dict)
    with store.connect() as c:
        for m, t, v, a in c.execute(q, MODELS):
            by_target[t][m] = v
            by_target[t]["_actual"] = a
    common = sorted(t for t, d in by_target.items() if all(m in d for m in MODELS))
    out = {"common_targets": len(common), "periods": {}}
    for label, (lo, hi) in {"2025 (calibration year: in-sample params)": ("2025", "2026"),
                            "2026 (out-of-sample)": ("2026", "2027"), "all": ("2025", "2027")}.items():
        ts = [t for t in common if lo <= t[:4] < hi]
        if not ts:
            continue
        day_err = defaultdict(lambda: defaultdict(list))
        for t in ts:
            d = by_target[t]
            for m in MODELS:
                day_err[t[:10]][m].append(abs(d[m] - d["_actual"]))
        days = sorted(day_err)
        dm = {m: np.array([np.mean(day_err[k][m]) for k in days]) for m in MODELS}
        y = np.array([by_target[t]["_actual"] for t in ts])
        res = {"days": len(days), "day_weighted_mae": {m: round(float(dm[m].mean()), 2) for m in MODELS},
               "rmse": {m: round(float(np.sqrt(np.mean([(by_target[t][m] - by_target[t]["_actual"]) ** 2 for t in ts]))), 2)
                        for m in MODELS},
               "fundamental_v2_minus": {m: {"mae_diff": round(float((dm["fundamental_v2"] - dm[m]).mean()), 2),
                                            "ci95": block_ci(dm["fundamental_v2"] - dm[m])} for m in MODELS[1:]}}
        hi_mask = y > np.percentile(y, 90)
        res["mae_top10pct_price_intervals"] = {m: round(float(np.mean([abs(by_target[t][m] - by_target[t]["_actual"])
                                                                         for t, h in zip(ts, hi_mask, strict=True) if h])), 2)
                                               for m in MODELS}
        out["periods"][label] = res
    Path("research/results/b01_compare.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
