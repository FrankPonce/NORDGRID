"""T18: day-ahead forecasts of Finnish demand (D1) and small-scale solar surplus per site (S1).

Protocol (research spec §01/E2/E3):
* Origin 12:00 Helsinki on D-1; features from `nordgrid.forecast.features` (point-in-time; leakage test in
  tests/test_forecast.py). Weather = Open-Meteo previous_day2 vintages, never observations.
* Chronological split by delivery day: train 2024-03-01..2025-12-31 (all seasons), validation 2026-01-01..06-30,
  locked test 2026-07-01..end. Tuning sees validation only. The test stage refits on train+validation with the
  chosen configuration and is run once; its result file records the configuration hash chosen beforehand.
* Same rows for every model (target and every benchmark present). Solar primary metric: daylight hours
  (sun elevation > 0); night rows are trivially ~0 and are reported separately.
* LightGBM: point forecast with L1 objective (MAE-optimal), 10 %/90 % quantile models for an 80 % interval.
  Three seeds; the table reports the mean and the seed spread.

    uv run --extra forecast python research/t18_forecast.py --stage tune
    uv run --extra forecast python research/t18_forecast.py --stage test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import UTC, date, datetime, timedelta

import numpy as np

from nordgrid.data.store import ROOT, Store
from nordgrid.forecast import features as F
from nordgrid.forecast import models as M

OUT = ROOT / "research" / "results"
START = date(2024, 3, 1)
TRAIN_END = date(2025, 12, 31)
VAL_END = date(2026, 6, 30)
GRID = [{"num_leaves": nl, "min_child_samples": mc} for nl in (15, 31, 63) for mc in (20, 60)]
SEEDS = (0, 1, 2)
FEATS = {"demand": F.DEMAND_FEATURES, "solar": F.SOLAR_FEATURES}


def build(task: str, last: date) -> list[dict]:
    store = Store(ROOT / "data")
    s0 = datetime(2024, 2, 1, tzinfo=UTC)
    s1 = datetime.combine(last + timedelta(days=2), datetime.min.time(), UTC)
    s = F.load_series(store, s0, s1)
    rows, d = [], START
    while d <= last:
        rows += F.rows_for_day(s, d, task)
        d += timedelta(days=1)
    return rows


def usable(rows: list[dict], task: str) -> list[dict]:
    need = ["y", "lag_d7", "tso"] if task == "demand" else ["y", "clim14_20"]
    return [r for r in rows if all(r.get(k) is not None and not np.isnan(r[k]) for k in need)]


def split(rows):
    tr = [r for r in rows if r["day"] <= TRAIN_END.isoformat()]
    va = [r for r in rows if TRAIN_END.isoformat() < r["day"] <= VAL_END.isoformat()]
    te = [r for r in rows if r["day"] > VAL_END.isoformat()]
    return tr, va, te


def scope(rows, task):
    """Rows the primary metric is computed on."""
    return [r for r in rows if r["elev"] > 0] if task == "solar" else rows


def y_of(rows):
    return np.array([r["y"] for r in rows], dtype=float)


def daily_abs_err(rows, pred):
    by: dict[str, list[float]] = {}
    for r, p in zip(rows, pred, strict=True):
        by.setdefault(r["day"], []).append(abs(p - r["y"]))
    return {d: float(np.mean(v)) for d, v in by.items()}


def evaluate(rows, preds: dict[str, dict], task: str, ref: str) -> dict:
    sc = [i for i, r in enumerate(rows) if (r["elev"] > 0 if task == "solar" else True)]
    sub = [rows[i] for i in sc]
    y = y_of(sub)
    out = {}
    daily = {}
    for name, p in preds.items():
        pp = {k: v[sc] for k, v in p.items()}
        out[name] = M.metrics(y, pp["p50"], pp.get("q10"), pp.get("q90"))
        daily[name] = daily_abs_err(sub, pp["p50"])
    days = sorted(daily[ref])
    for name in preds:
        if name == ref:
            continue
        diff = np.array([daily[name][d] - daily[ref][d] for d in days])
        out[name][f"mae_minus_{ref}"] = float(diff.mean())
        out[name][f"ci95_vs_{ref}"] = M.block_ci(diff)
    if task == "solar":  # night rows, reported separately
        night = [i for i, r in enumerate(rows) if r["elev"] <= 0]
        yn = y_of([rows[i] for i in night])
        out["_night_mae"] = {n: float(np.nanmean(np.abs(p["p50"][night] - yn))) for n, p in preds.items()}
    return out


# LightGBM variants. The two residual variants (on Fingrid's forecast; on the last 24 h level) were added after the first validation look showed trees cannot
# extrapolate to the record Jan-Feb 2026 cold (demand above the training maximum); all variants are tuned on
# validation only and all are reported on the locked test. The deployed one is the best on validation.
VARIANTS = {
    "demand": {
        "lightgbm": {"extra": [], "params": {}, "base": None},
        "lightgbm+tso": {"extra": ["tso"], "params": {}, "base": None},
        "lightgbm_resid_tso": {"extra": ["tso"], "params": {}, "base": "tso"},
        "lightgbm_resid_level": {"extra": [], "params": {}, "base": "level24"},
    },
    "solar": {
        "lightgbm": {"extra": [], "params": {}, "base": None},
        "lightgbm+solar_da": {"extra": ["solar_da"], "params": {}, "base": None},
    },
}


def make(task, name, g, seed=0):
    v = VARIANTS[task][name]
    return M.GBM(FEATS[task] + v["extra"], {**v["params"], **g}, seed=seed, base=v["base"])


def tune(task: str, last: date) -> dict:
    rows = usable(build(task, last), task)
    tr, va, _ = split(rows)
    ytr, yva = y_of(tr), y_of(va)
    res = {"task": task, "n_train": len(tr), "n_val": len(va), "grid": []}
    sc = [i for i, r in enumerate(va) if (r["elev"] > 0 if task == "solar" else True)]
    res["chosen"] = {}
    for name in VARIANTS[task]:
        best = None
        for g in GRID:
            t0 = time.time()
            m = make(task, name, g).fit(tr, ytr, va, yva)
            mae = M.metrics(yva[sc], m.predict(va)["p50"][sc])["mae"]
            row = {
                "variant": name,
                **g,
                "val_mae": mae,
                "best_iter": m.best_iter,
                "fit_s": round(time.time() - t0, 1),
            }
            res["grid"].append(row)
            if best is None or mae < best["val_mae"]:
                best = row
        res["chosen"][name] = best
    res["deploy"] = min(res["chosen"], key=lambda k: res["chosen"][k]["val_mae"])
    if task == "demand":
        res["val_mae_fingrid_tso"] = M.metrics(yva, np.array([r["tso"] for r in va]))["mae"]
    res["val_mae_naive"] = M.metrics(yva[sc], M.naive(va, task)[sc])["mae"]
    # ridge alpha on validation
    alphas = [0.1, 1, 10, 100]
    sc = [i for i, r in enumerate(va) if (r["elev"] > 0 if task == "solar" else True)]
    rv = {a: M.metrics(yva[sc], M.Ridge(FEATS[task], a).fit(tr, ytr).predict(va)[sc])["mae"] for a in alphas}
    res["ridge_alpha"] = min(rv, key=rv.get)
    res["ridge_val_mae"] = rv
    res["config_sha256"] = hashlib.sha256(
        json.dumps({k: res[k] for k in ("chosen", "deploy", "ridge_alpha")}, sort_keys=True).encode()
    ).hexdigest()
    (OUT / f"t18_{task}_val.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def test(task: str, last: date, force: bool = False) -> dict:
    path = OUT / f"t18_{task}_test.json"
    if path.exists() and not force:
        raise SystemExit(
            f"{path.name} exists: the locked test was already scored once (use --force to overwrite)."
        )
    cfg = json.loads((OUT / f"t18_{task}_val.json").read_text(encoding="utf-8"))
    rows = usable(build(task, last), task)
    tr, va, te = split(rows)
    fit_rows = tr + va
    yfit = y_of(fit_rows)
    scale = len(fit_rows) / max(1, len(tr))
    preds: dict[str, dict] = {"naive": {"p50": M.naive(te, task)}}
    if task == "demand":
        preds["fingrid_tso"] = {"p50": np.array([r["tso"] for r in te])}
    preds["ridge"] = {"p50": M.Ridge(FEATS[task], cfg["ridge_alpha"]).fit(fit_rows, yfit).predict(te)}
    seeds = {}
    sc = [i for i, r in enumerate(te) if (r["elev"] > 0 if task == "solar" else True)]
    yte = y_of([te[i] for i in sc])
    for key, ch in cfg["chosen"].items():
        n_est = {k: max(50, int(v * scale)) for k, v in ch["best_iter"].items()}
        runs = []
        for sd in SEEDS:
            t0 = time.time()
            m = make(
                task, key, {"num_leaves": ch["num_leaves"], "min_child_samples": ch["min_child_samples"]}, sd
            )
            m.fit(fit_rows, yfit, n_estimators=n_est)
            runs.append((m.predict(te), time.time() - t0))
            if (
                sd == SEEDS[0] and key == cfg["deploy"]
            ):  # deployed: chosen on validation, trained to 2026-06-30
                m.save(ROOT / "data" / "models" / f"t18_{task}")
        preds[key] = {k: np.mean([r[0][k] for r in runs], axis=0) for k in ("p50", "q10", "q90")}
        seeds[key] = {
            "seed_mae": [M.metrics(yte, r[0]["p50"][sc])["mae"] for r in runs],
            "fit_seconds": [round(r[1], 1) for r in runs],
        }
    ref = "fingrid_tso" if task == "demand" else "naive"
    res = {
        "task": task,
        "config_sha256": cfg["config_sha256"],
        "deployed_variant": cfg["deploy"],
        "scored_at": datetime.now(UTC).isoformat(),
        "test_period": [te[0]["day"], te[-1]["day"]],
        "n_test_rows": len(te),
        "n_fit_rows": len(fit_rows),
        "primary_scope": "daylight hours (sun elevation > 0)" if task == "solar" else "all hours",
        "target": "FI consumption MW (Fingrid 124, hourly mean)"
        if task == "demand"
        else "small-scale solar surplus kWh per accounting point per hour (Fingrid 362, AV06)",
        "reference": ref,
        "metrics": evaluate(te, preds, task, ref),
        "naive_reference": evaluate(te, preds, task, "naive") if ref != "naive" else None,
        "seeds": seeds,
        "by_month_mae": {
            m_: {
                name: float(
                    np.mean(
                        [
                            abs(p["p50"][i] - te[i]["y"])
                            for i in range(len(te))
                            if te[i]["day"][:7] == m_ and (te[i]["elev"] > 0 if task == "solar" else True)
                        ]
                    )
                )
                for name, p in preds.items()
            }
            for m_ in sorted({r["day"][:7] for r in te})
        },
    }
    path.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("tune", "test"), required=True)
    ap.add_argument("--task", choices=("demand", "solar", "both"), default="both")
    ap.add_argument("--last", type=date.fromisoformat, default=date(2026, 12, 14))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    for t in ("demand", "solar") if a.task == "both" else (a.task,):
        r = tune(t, a.last) if a.stage == "tune" else test(t, a.last, a.force)
        print(json.dumps({k: v for k, v in r.items() if k not in ("grid", "by_month_mae")}, indent=1)[:3000])
