"""Score TaseHinta's submitted forecasts (Team EDISS #1, MIT licence) against Fingrid actuals.

Metrics reimplemented from the TaseHinta evaluation report (the organisers' score.py is not public):
  MAE of p50; pinball = mean of pinball(p10, 0.1) and pinball(p90, 0.9); spike Brier = mean of the Brier scores for
  P(imb > spot + 50) and P(imb < spot - 50); direction Brier = sum over {up, down, none} of squared errors;
  coverage of [p10, p90].
Actuals: Fingrid 319 (imbalance price), 369 (mFRR dominating direction), Energy-Charts day-ahead spot (internal use).
The scorer is validated by reproducing the official August and September scores before the October (test) score
is trusted. Forecast files live in data/external/tasehinta/ (git-ignored).

    uv run python research/score_tasehinta.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from nordgrid.data.store import Store

DIR = Path("data/external/tasehinta")
FILES = {
    "august": "blend_august.csv",          # official 27.05 / 6.22 / 0.0648 / 0.4202
    "september": "blend_validation.csv",   # official 40.19 / 11.07 / 0.0840 / 0.3799
    "october_test": "forecast_backtest.csv",  # never scored publicly
}
WINDOW = ("2026-07-30", "2026-11-04")


def latest(store: Store, metric: str, source: str) -> dict[str, tuple[float, str]]:
    with store.connect() as c:
        rows = c.execute(
            "SELECT interval_start_utc, interval_end_utc, value, revision FROM observations WHERE metric=? AND source_id=? "
            "AND interval_start_utc BETWEEN ? AND ? ORDER BY revision", (metric, source, *WINDOW)).fetchall()
    return {r[0]: (r[2], r[1]) for r in rows}  # later revisions overwrite earlier ones


def quarter_hours(d: dict[str, tuple[float, str]]) -> dict[str, float]:
    """Expand any interval to the 15-minute grid the forecasts use."""
    out = {}
    for s, (v, e) in d.items():
        t, end = datetime.fromisoformat(s.replace("Z", "+00:00")), datetime.fromisoformat(e.replace("Z", "+00:00"))
        while t < end:
            out[t.strftime("%Y-%m-%dT%H:%M:%SZ")] = v
            t += timedelta(minutes=15)
    return out


def pinball(y, q, tau):
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def block_ci(daily: np.ndarray, block: int = 7, n: int = 4000) -> list[float]:
    nb = len(daily) // block
    blocks = daily[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(7)
    boots = [blocks[rng.integers(0, nb, nb)].mean() for _ in range(n)]
    return [round(float(x), 2) for x in np.percentile(boots, [2.5, 97.5])]


def score(path: Path, imb: dict, dirn: dict, spot: dict) -> dict:
    cols = defaultdict(list)
    missing = 0
    daily = defaultdict(list)
    for r in csv.DictReader(path.open(encoding="utf-8")):
        t = r["delivery_start_utc"]
        if t not in imb or t not in spot or t not in dirn:
            missing += 1
            continue
        for k in ("p10", "p50", "p90", "p_up", "p_down", "p_none", "p_spike_high", "p_spike_low"):
            cols[k].append(float(r[k]))
        cols["y"].append(imb[t])
        cols["spot"].append(spot[t])
        cols["dir"].append(dirn[t])
        cols["step"].append(int(r["step"]))
        daily[t[:10]].append(abs(imb[t] - float(r["p50"])))
    a = {k: np.array(v, float) for k, v in cols.items()}
    y, sp = a["y"], a["spot"]
    hi, lo = (y > sp + 50).astype(float), (y < sp - 50).astype(float)
    up, dn, no = (a["dir"] > 0).astype(float), (a["dir"] < 0).astype(float), (a["dir"] == 0).astype(float)
    err = np.abs(y - a["p50"])
    dm = np.array([np.mean(v) for _, v in sorted(daily.items())])
    return {
        "mae": round(float(err.mean()), 2),
        "pinball": round(float(np.mean((pinball(y, a["p10"], 0.1) + pinball(y, a["p90"], 0.9)) / 2)), 2),
        "spike_brier": round(float(np.mean(((a["p_spike_high"] - hi) ** 2 + (a["p_spike_low"] - lo) ** 2) / 2)), 4),
        "direction_brier": round(float(np.mean((a["p_up"] - up) ** 2 + (a["p_down"] - dn) ** 2 + (a["p_none"] - no) ** 2)), 4),
        "coverage_p10_p90": round(float(np.mean((y >= a["p10"]) & (y <= a["p90"]))), 3),
        "mae_baseline_imbalance_equals_spot": round(float(np.mean(np.abs(y - sp))), 2),
        "mae_by_hour_ahead": {h: round(float(err[(a["step"] > (h - 1) * 4) & (a["step"] <= h * 4)].mean()), 2) for h in (1, 2, 5, 10)},
        "share_spike_quarters": round(float(np.mean(hi + lo)), 3),
        "mean_abs_gap_to_spot": round(float(np.mean(np.abs(y - sp))), 2),
        "daily_mae_ci95": block_ci(dm),
        "worst3_days_share_of_error": round(float(np.sort(dm)[-3:].sum() / dm.sum()), 3),
        "days": len(dm), "rows_scored": int(len(y)), "rows_missing_actuals": missing,
    }


def main() -> None:
    store = Store()
    imb = quarter_hours(latest(store, "imbalance_price_eur_mwh", "fingrid"))
    dirn = quarter_hours(latest(store, "mfrr_direction", "fingrid"))
    spot = quarter_hours(latest(store, "da_price", "energy_charts"))
    out = {name: score(DIR / f, imb, dirn, spot) for name, f in FILES.items()}
    Path("research/results").mkdir(parents=True, exist_ok=True)
    Path("research/results/tasehinta_scores.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
