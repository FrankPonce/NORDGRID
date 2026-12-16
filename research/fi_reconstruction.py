"""T16: validate the Finland fundamental RECONSTRUCTION model against actual day-ahead prices (diagnostic).

Each day 2025-01-01 .. yesterday is rebuilt from actual hourly inputs (see domain/fi_market.py). Scored hourly
against the actual FI day-ahead price (hourly mean of 15-minute prices after 1 Oct 2025) and against naive
"FI = neighbour" baselines. Uncertainty: paired daily-block bootstrap (7-day blocks) of MAE differences.

This uses same-auction neighbour prices and measured output, so it explains rather than forecasts; it measures how
much of Finland's price formation a simple merit order + transfer limits + daily hydro budget captures.

    uv run python research/fi_reconstruction.py [--start 2025-01-01] [--end 2026-12-15]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from nordgrid.data.store import Store
from nordgrid.domain.fi_market import ASSUMPTIONS, reconstruct_day


def block_ci(diff_daily: np.ndarray, block: int = 7, n: int = 4000) -> list[float]:
    nb = len(diff_daily) // block
    b = diff_daily[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(11)
    s = [b[rng.integers(0, nb, nb)].mean() for _ in range(n)]
    return [round(float(x), 2) for x in np.percentile(s, [2.5, 97.5])]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
    ap.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 15))
    a = ap.parse_args()
    store = Store()
    H = defaultdict(list)  # hourly columns
    daily = defaultdict(list)
    skipped_days, water = [], []
    d = a.start
    while d <= a.end:
        try:
            r = reconstruct_day(store, d)
        except Exception as e:  # noqa: BLE001 - record and continue; failures are reported, not hidden
            skipped_days.append(f"{d.isoformat()} ({type(e).__name__}: {e})")
            d += timedelta(days=1)
            continue
        if r is None or np.isnan(r.price_actual).any():
            skipped_days.append(d.isoformat())
            d += timedelta(days=1)
            continue
        cols = {"model": r.price_model, "actual": r.price_actual, **{f"eq_{z}": p for z, p in r.neighbour_prices.items()},
                "imp_model": r.net_import_model, "imp_meas": r.net_import_measured, "unserved": r.unserved_mw}
        cols["eq_mean3"] = (r.neighbour_prices["SE1"] + r.neighbour_prices["SE3"] + r.neighbour_prices["EE"]) / 3
        for k, v in cols.items():
            H[k].append(v)
        H["month"].append(np.full(len(r.price_model), d.month))
        for k in ("model", "eq_SE1", "eq_SE3", "eq_EE", "eq_mean3"):
            daily[k].append(float(np.mean(np.abs(cols[k] - r.price_actual))))
        if r.water_value is not None:
            water.append(r.water_value)
        d += timedelta(days=1)
    X = {k: np.concatenate(v) for k, v in H.items()}
    y = X["actual"]

    def stats(pred: np.ndarray) -> dict:
        e = pred - y
        return {"mae": round(float(np.mean(np.abs(e))), 2), "rmse": round(float(np.sqrt(np.mean(e * e))), 2),
                "bias": round(float(np.mean(e)), 2), "corr": round(float(np.corrcoef(pred, y)[0, 1]), 3)}

    res = {k: stats(X[k]) for k in ("model", "eq_SE1", "eq_SE3", "eq_EE", "eq_mean3")}
    dm = {k: np.array(v) for k, v in daily.items()}
    for k in ("eq_SE1", "eq_SE3", "eq_mean3"):
        res["model"][f"mae_minus_{k}_ci95"] = block_ci(dm["model"] - dm[k])
    # decoupling from SE1 (|FI - SE1| > 1 EUR/MWh) and the direction FI above SE1
    act_dec = np.abs(y - X["eq_SE1"]) > 1
    mod_dec = np.abs(X["model"] - X["eq_SE1"]) > 1
    tp = int(np.sum(act_dec & mod_dec))
    res["decoupling_vs_SE1"] = {
        "actual_share": round(float(act_dec.mean()), 3), "model_share": round(float(mod_dec.mean()), 3),
        "precision": round(tp / max(1, int(mod_dec.sum())), 3), "recall": round(tp / max(1, int(act_dec.sum())), 3),
        "mae_model_when_actually_decoupled": round(float(np.mean(np.abs(X["model"] - y)[act_dec])), 2),
        "mae_eqSE1_when_actually_decoupled": round(float(np.mean(np.abs(X["eq_SE1"] - y)[act_dec])), 2),
    }
    ok = ~np.isnan(X["imp_meas"])
    res["net_import_check"] = {
        "corr_model_vs_measured": round(float(np.corrcoef(X["imp_model"][ok], X["imp_meas"][ok])[0, 1]), 3),
        "mean_model_mw": round(float(X["imp_model"][ok].mean()), 1), "mean_measured_mw": round(float(X["imp_meas"][ok].mean()), 1),
        "sign_agreement": round(float(np.mean(np.sign(X["imp_model"][ok]) == np.sign(X["imp_meas"][ok]))), 3),
    }
    res["by_season_mae"] = {
        s: {"model": round(float(np.mean(np.abs(X["model"] - y)[np.isin(X["month"], m)])), 2),
            "eq_SE1": round(float(np.mean(np.abs(X["eq_SE1"] - y)[np.isin(X["month"], m)])), 2)}
        for s, m in {"winter (DJF)": [12, 1, 2], "spring (MAM)": [3, 4, 5], "summer (JJA)": [6, 7, 8], "autumn (SON)": [9, 10, 11]}.items()}
    res["scarcity_hours_unserved"] = int(np.sum(X["unserved"] > 1e-6))
    res["water_value_eur_mwh"] = {"median": round(float(np.median(water)), 2), "p10": round(float(np.percentile(water, 10)), 2),
                                  "p90": round(float(np.percentile(water, 90)), 2)}
    out = {"period": [a.start.isoformat(), a.end.isoformat()], "days_scored": len(dm["model"]), "hours_scored": int(len(y)),
           "days_skipped_missing_inputs": len(skipped_days), "skipped_sample": skipped_days[:10],
           "assumptions": ASSUMPTIONS, "kind": "historical reconstruction (diagnostic; uses same-auction neighbour prices)",
           "results": res}
    Path("research/results").mkdir(parents=True, exist_ok=True)
    Path("research/results/fi_reconstruction.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
