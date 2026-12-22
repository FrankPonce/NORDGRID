"""Day-ahead forecasts of Finnish demand and small-scale solar surplus (T18) as a service: REST, MCP, worker.

Every forecast is computed from the data as it existed at the origin (12:00 Helsinki on D-1, or now if earlier),
using the model chosen on validation and scored once on the locked test (research/t18_forecast.py). The response
carries that test record so a caller can judge the forecast, plus Fingrid's own day-ahead forecast where one exists.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..data.store import ROOT, iso, utcnow
from ..forecast import features as F
from ..forecast import models as M
from .common import NordgridError, envelope, get_store, model_dir

TASKS = {
    "demand": {
        "model_dir": "t18_demand",
        "unit": "MW",
        "title": "Finnish electricity demand (hourly mean MW)",
    },
    "solar": {
        "model_dir": "t18_solar",
        "unit": "kWh per site per hour",
        "title": "Small-scale solar surplus per accounting point",
    },
}


def _model(task: str) -> tuple[M.GBM, str]:
    return _load_model(task, model_dir())


@lru_cache(maxsize=8)
def _load_model(task: str, base: Path) -> tuple[M.GBM, str]:
    d = TASKS[task]["model_dir"]  # written by research/t18_forecast.py --stage test (the deployed variant)
    if (base / d / "card.json").exists():
        g = M.GBM.load(base / d)
        return g, f"{d}:{'resid_' + g.base if g.base else 'direct'}"
    raise NordgridError(
        "UNAVAILABLE",
        f"No trained {task} model on this server",
        hint="Run: uv run --extra forecast python research/t18_forecast.py --stage test",
    )


def _widen(task: str, p: dict) -> dict:
    """Push the 10 % and 90 % edges outwards (conformal calibration on January-June 2026).

    Demand: by a fixed number of MW (research/t19_residual.py). Solar: in proportion to the model's own range, which is
    narrow at dawn and wide at noon (research/t20_solar_range.py).
    """
    c = _calibration(task)
    if not c:
        return p
    (lo, hi), s = c["offsets"], 1.0
    if c["scale"] == "own_range":
        s = np.maximum(p["q90"] - p["q10"], 1e-3)
    a, b = p["q10"] - lo * s, p["q90"] + hi * s
    return {**p, "q10": np.minimum(a, b), "q90": np.maximum(a, b)}


def _calibration(task: str) -> dict | None:
    p = ROOT / "research" / "results" / {"demand": "t19_demand.json", "solar": "t20_solar_range.json"}[task]
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    if task == "demand":
        c = d["calibration"]["lightgbm"]
        return {"scale": "constant", "offsets": c["offsets_mw"], "before": c["raw"]["coverage_80"], "after": c["validation"]["coverage_80"]}
    k = d["chosen_scale"]
    if k not in ("constant", "own_range"):
        raise ValueError(f"the service cannot apply the scale {k!r}")
    t = d["test"][k]
    return {"scale": k, "offsets": t["offsets"], "before": d["raw"]["coverage_80"], "after": t["coverage_80"]}


def _record(task: str) -> dict | None:
    p = ROOT / "research" / "results" / f"t18_{task}_test.json"
    if not p.exists():
        return None
    r = json.loads(p.read_text(encoding="utf-8"))
    cal, dep = _calibration(task), r.get("deployed_variant")
    coverage = {k: v.get("coverage_80") for k, v in r["metrics"].items() if "coverage_80" in v}
    if cal and dep:  # the ranges shown are the calibrated ones, so their record is the calibrated one too
        coverage[dep] = cal["after"]
    return {
        "range_calibration": cal
        and {
            "scale": cal["scale"],
            "offsets": cal["offsets"],
            **({"offsets_mw": cal["offsets"]} if task == "demand" else {}),
            "coverage_before": cal["before"],
        },
        "test_period": r["test_period"],
        "scope": r["primary_scope"],
        "reference": r["reference"],
        "deployed": r.get("deployed_variant"),
        "mae_vs_reference_ci95": r["metrics"]
        .get(r.get("deployed_variant") or "", {})
        .get(f"ci95_vs_{r['reference']}"),
        "mae": {k: round(v["mae"], 4) for k, v in r["metrics"].items() if not k.startswith("_")},
        "coverage_80": coverage,
    }


def _clean(x: float) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 3)


# known for any day without data: from the date and the sun alone
CALENDAR = {"hour", "dow", "holiday", "offday", "doy_sin", "doy_cos", "elev"}


def _missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def forecast_day(task: str, day: date, now: datetime | None = None) -> dict:
    """Compute (not store) the forecast for `day` with the data visible at min(origin, now)."""
    if task not in TASKS:
        raise NordgridError("INVALID_INPUT", f"task must be one of {sorted(TASKS)}")
    now = now or utcnow()
    origin = F.origin_of(day)
    as_of = min(origin, now)
    gbm, model_dir = _model(task)
    s = F.series_as_of(get_store(), day) if as_of == origin else _series_until(day, as_of)
    rows = F.rows_for_day(s, day, task)
    p = gbm.predict(rows)
    p = _widen(task, p)
    if task == "solar":  # surplus cannot be negative; quantile models can dip slightly below zero at night
        p = {k: v.clip(min=0) for k, v in p.items()}
    # trees answer even when every input is missing; with only the calendar to go on that is not a forecast, so none is given
    blind = np.array([all(_missing(r.get(k)) for k in gbm.cols if k not in CALENDAR) for r in rows])
    p = {k: np.where(blind, np.nan, v) for k, v in p.items()}
    bench = "tso" if task == "demand" else "solar_da"
    return {
        "task": task,
        "title": TASKS[task]["title"],
        "unit": TASKS[task]["unit"],
        "delivery_day": day.isoformat(),
        "origin_utc": iso(origin),
        "inputs_as_of_utc": iso(as_of),
        "early": as_of < origin,
        "model": model_dir,
        "hours_utc": [r["t_utc"] for r in rows],
        "hours_local": [
            datetime.fromisoformat(r["t_utc"].replace("Z", "+00:00")).astimezone(F.HEL).strftime("%H:%M")
            for r in rows
        ],
        "p50": [_clean(v) for v in p["p50"]],
        "p10": [_clean(v) for v in p["q10"]],
        "p90": [_clean(v) for v in p["q90"]],
        "naive": [_clean(v) for v in M.naive(rows, task)],
        # the weather forecasts the model used (Open-Meteo previous_day2, population-weighted): shown as drivers
        "drivers": {
            "temp_c": [_clean(r["temp"]) for r in rows],
            "ghi_wm2": [_clean(r["ghi"]) for r in rows],
            "cloud_pct": [_clean(r["cloud"]) for r in rows],
        },
        "fingrid_forecast": [_clean(r.get(bench)) for r in rows] if task == "demand" else None,
        "inputs_missing": sorted(
            {
                k
                for r in rows
                for k in gbm.cols
                if _missing(r.get(k))
            }
        ),
    }


def _series_until(day: date, as_of: datetime) -> F.Series:
    from datetime import time

    start = datetime.combine(day - timedelta(days=21), time(0), F.HEL).astimezone(F.UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), F.HEL).astimezone(F.UTC) + timedelta(hours=1)
    return F.load_series(get_store(), start, end, as_of=as_of)


def get_forecast(task: str = "demand", day: str | None = None) -> dict:
    try:
        d = date.fromisoformat(day) if day else (utcnow().astimezone(F.HEL).date() + timedelta(days=1))
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (Helsinki date)") from e
    out = forecast_day(task, d)
    warnings = []
    if out["early"]:
        warnings.append("Issued before the standard 12:00 origin: inputs are as of now, not as of noon.")
    if out["inputs_missing"]:
        warnings.append(f"Missing inputs (model falls back on the rest): {', '.join(out['inputs_missing'])}.")
    rec = _record(task)
    return envelope(
        {**out, "test_record": rec},
        as_of=out["inputs_as_of_utc"],
        units={"value": out["unit"]},
        assumptions=[
            "Weather inputs are Open-Meteo forecasts issued ~48 h before each hour (previous_day2), never observations.",
            "p10/p90 form an 80 % interval from LightGBM quantile models widened by conformal calibration; check test_record.coverage_80.",
            "Solar target counts only energy fed to the grid (surplus), not self-consumed production."
            if task == "solar"
            else "Fingrid's day-ahead forecast (dataset 165) is a model input and the benchmark.",
        ],
        warnings=warnings,
        data_status="forecast",
    )
