"""Point-in-time baselines for the FI imbalance price, on TaseHinta's exact forecast origins and horizons.

Same task as TaseHinta: every full hour, forecast the next 40 quarter-hours (P10/P50/P90, direction probabilities,
spike probabilities at spot +/- 50 EUR/MWh). Everything is built from the gap to spot (imbalance - spot), because
spot is known a day ahead.

Information rule (conservative): an imbalance quarter and its mFRR direction become usable AVAIL_MIN minutes after
the quarter ends (default 60; TaseHinta's files show a 45-minute data cutoff). Spot for the target quarter is known.

Models
  spot        P50 = spot; band/probabilities from trailing 28-day climatology of the gap.
  persist     P50 = spot + last known gap.
  decay       P50 = spot + last_gap * exp(-h / tau) + (1 - exp(-h / tau)) * trailing median gap   (tau tuned)
  decay_dir   decay, and direction probabilities = last known direction decaying (same tau) to climatology.
Bands and spike probabilities: trailing 28-day empirical quantiles/frequencies of the gap, shifted by the P50 gap.

Protocol: tau and the band shrink factor are tuned on August + September ONLY (TaseHinta's own validation months);
October (TaseHinta's test month) is scored once with the frozen settings.

    uv run python research/imbalance_baselines.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_tasehinta import FILES, latest, quarter_hours, score  # noqa: E402

from nordgrid.data.store import Store  # noqa: E402

TDIR = Path("data/external/tasehinta")
OUT = Path("data/external/nordgrid_baselines")
Q = timedelta(minutes=15)
TRAIL = 28 * 96


def ts(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    store = Store()
    imb = quarter_hours(latest(store, "imbalance_price_eur_mwh", "fingrid"))
    dirn = quarter_hours(latest(store, "mfrr_direction", "fingrid"))
    spot = quarter_hours(latest(store, "da_price", "energy_charts"))
    start = datetime(2026, 6, 1)
    n = int((datetime(2026, 11, 3) - start) / Q)
    grid = [start + k * Q for k in range(n)]
    gap = np.array([imb.get(ts(t), np.nan) - spot.get(ts(t), np.nan) for t in grid])
    d = np.array([dirn.get(ts(t), np.nan) for t in grid])
    sp = np.array([spot.get(ts(t), np.nan) for t in grid])
    return start, grid, gap, d, sp, imb, dirn, spot


def origins(path: Path):
    by = {}
    for r in csv.DictReader(path.open(encoding="utf-8")):
        by.setdefault(r["forecast_origin_utc"], []).append((r["delivery_start_utc"], int(r["step"])))
    return by


def forecast(model: str, tau: float, shrink: float, avail_min: int, start, gap, d, sp, origin: str, targets):
    o = datetime.fromisoformat(origin[:-1])
    # last quarter whose end + avail is <= origin
    last = int(((o - timedelta(minutes=avail_min)) - start) / Q) - 1
    hist = gap[max(0, last - TRAIL + 1): last + 1]
    hd = d[max(0, last - TRAIL + 1): last + 1]
    ok = ~np.isnan(hist)
    hist, hd = hist[ok], hd[~np.isnan(hd)]
    med = float(np.median(hist))
    q10, q90 = np.percentile(hist, [10, 90])
    clim = np.array([np.mean(hd > 0), np.mean(hd < 0), np.mean(hd == 0)])
    lg = gap[last] if not np.isnan(gap[last]) else med
    ld = d[last]
    rows = []
    for t_s, step in targets:
        k = int((datetime.fromisoformat(t_s[:-1]) - start) / Q)
        h = (k - last) * 0.25  # hours since the last known quarter
        w = math.exp(-h / tau) if tau > 0 else 0.0
        if model == "spot":
            g = 0.0
        elif model == "persist":
            g = lg
        else:
            g = lg * w + (1 - w) * med
        s = sp[k]
        center = med if model == "spot" else g
        lo, hi = s + g + shrink * (q10 - center), s + g + shrink * (q90 - center)
        lo, hi = min(lo, s + g), max(hi, s + g)
        if model == "decay_dir" and not np.isnan(ld):
            onehot = np.array([ld > 0, ld < 0, ld == 0], float)
            pd_ = w * onehot + (1 - w) * clim
        else:
            pd_ = clim
        # spike probabilities: trailing frequency of large gaps, shifted by the expected gap
        p_hi = float(np.mean(hist + (g - med) > 50))
        p_lo = float(np.mean(hist + (g - med) < -50))
        rows.append({"forecast_origin_utc": origin, "delivery_start_utc": t_s, "step": step, "p10": lo, "p50": s + g,
                     "p90": hi, "p_up": pd_[0], "p_down": pd_[1], "p_none": pd_[2], "p_spike_high": p_hi,
                     "p_spike_low": p_lo})
    return rows


def run(model, tau, shrink, avail, data, month_file, name):
    start, grid, gap, d, sp, imb, dirn, spot = data
    rows = []
    for origin, targets in origins(TDIR / month_file).items():
        rows += forecast(model, tau, shrink, avail, start, gap, d, sp, origin, targets)
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{name}.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return score(p, imb, dirn, spot)


POINTS = {"mae": 30, "pinball": 20, "spike_brier": 20, "direction_brier": 10}


def gain(base: dict, m: dict) -> float:
    """Points-weighted % by which m beats base (TaseHinta's scoreboard formula)."""
    return sum(w * (base[k] - m[k]) / base[k] for k, w in POINTS.items()) / sum(POINTS.values()) * 100


def main() -> None:
    data = load()
    tune = {"august": FILES["august"], "september": FILES["september"]}
    # 1) tune tau and band shrink on Aug+Sep only (objective: TaseHinta's points-weighted score vs 'spot')
    grid = [(tau, sh) for tau in (0.5, 1, 2, 3, 4, 6, 8) for sh in (0.6, 0.8, 1.0)]
    best, best_val = None, -1e9
    base = {m: run("spot", 0, 1.0, 60, data, f, f"spot_{m}") for m, f in tune.items()}
    for tau, sh in grid:
        val = np.mean([gain(base[m], run("decay_dir", tau, sh, 60, data, f, f"tune_{m}")) for m, f in tune.items()])
        if val > best_val:
            best, best_val = (tau, sh), val
    tau, sh = best
    # 2) frozen settings, all months, all models; October scored once with these settings
    out = {"frozen_settings": {"tau_h": tau, "band_shrink": sh, "avail_min": 60, "tuned_on": "August+September"}, "months": {}}
    ts_scores = json.loads(Path("research/results/tasehinta_scores.json").read_text(encoding="utf-8"))
    for m, f in FILES.items():
        res = {"tasehinta": {k: ts_scores[m][k] for k in ("mae", "pinball", "spike_brier", "direction_brier", "coverage_p10_p90")}}
        for model in ("spot", "persist", "decay", "decay_dir"):
            s = run(model, tau if model.startswith("decay") else 0, sh if model != "spot" else 1.0, 60, data, f, f"{model}_{m}")
            res[model] = {k: s[k] for k in ("mae", "pinball", "spike_brier", "direction_brier", "coverage_p10_p90", "daily_mae_ci95")}
        s30 = run("decay_dir", tau, sh, 30, data, f, f"decay_dir_avail30_{m}")
        res["decay_dir_avail30min"] = {k: s30[k] for k in ("mae", "pinball", "spike_brier", "direction_brier")}
        for k in ("persist", "decay", "decay_dir", "tasehinta"):
            res[k]["points_gain_vs_spot_pct"] = round(gain(res["spot"], res[k]), 1)
        out["months"][m] = res
    Path("research/results/imbalance_baselines.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
