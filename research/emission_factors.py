"""Direct CO2 factors per Finnish generation type, recovered from Fingrid's own published estimates.

Fingrid publishes gCO2/kWh for production (dataset 266) and consumption (265) but not the factor per source.
Production emissions are a sum over sources, so non-negative least squares on hourly data recovers what Fingrid's
estimate implies. Fitted on 2025, checked on 2026. Imports: the same for the consumption figure.

    uv run --extra forecast python research/emission_factors.py
"""

import json
from datetime import UTC, datetime

import numpy as np
from scipy.optimize import nnls

from nordgrid.data.store import ROOT, Store
from nordgrid.domain.fi_market import hourly

GEN = ("chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw", "other_mw")
IMP = ("se1", "se3", "ee", "no")


def load(a: datetime, b: datetime) -> dict:
    st = Store(ROOT / "data")
    names = [
        "co2_produced_g_per_kwh",
        "co2_consumed_g_per_kwh",
        "production_mw",
        "nuclear_generation_mw",
        "hydro_generation_mw",
        "wind_generation_mw",
        *GEN[:3],
        *(f"flow_fi_{k}_mw" for k in IMP),
    ]
    d = {m: hourly(st, m, "FI", a, b, "fingrid") for m in names}
    known = sum(np.maximum(d[k], 0) for k in names[3:9])
    d["other_mw"] = np.maximum(d["production_mw"] - known, 0)
    ok = np.all([~np.isnan(v) for v in d.values()], axis=0)
    return {k: v[ok] for k, v in d.items()}


def prod_xy(d):
    x = np.column_stack([np.maximum(d[k], 0) for k in GEN])
    return x, d["co2_produced_g_per_kwh"] * d["production_mw"]


def cons_xy(d):
    imp = np.column_stack([np.maximum(-d[f"flow_fi_{k}_mw"], 0) for k in IMP])
    exp = sum(np.maximum(d[f"flow_fi_{k}_mw"], 0) for k in IMP)
    y = d["co2_consumed_g_per_kwh"] * (d["production_mw"] + imp.sum(1) - exp)
    return imp, y - d["co2_produced_g_per_kwh"] * (d["production_mw"] - exp)


def main():
    fit = load(datetime(2025, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC))
    chk = load(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 12, 20, tzinfo=UTC))
    out = {"fit": "2025", "check": "2026-01-01..2026-12-19", "n_fit": len(fit["production_mw"]), "n_check": len(chk["production_mw"])}
    for name, fn, cols in (("production", prod_xy, GEN), ("imports", cons_xy, IMP)):
        x, y = fn(fit)
        f, _ = nnls(x, y)
        x2, y2 = fn(chk)
        out[name] = {
            "factors_g_per_kwh": dict(zip(cols, np.round(f, 1).tolist(), strict=True)),
            "r2_check": round(float(1 - np.sum((y2 - x2 @ f) ** 2) / np.sum((y2 - y2.mean()) ** 2)), 3),
        }
        if name == "production":
            est = (x2 @ f) / chk["production_mw"]
            pub = chk["co2_produced_g_per_kwh"]
            out[name] |= {
                "published_mean_check": round(float(pub.mean()), 2),
                "estimate_mean_check": round(float(est.mean()), 2),
                "mae_g_per_kwh_check": round(float(np.abs(est - pub).mean()), 2),
            }
    (ROOT / "research/results/emission_factors.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
