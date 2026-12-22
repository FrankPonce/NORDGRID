"""The research lab as one document: models, experiments, results, failures and limits (research spec §09).

Every number is read from the result files the experiments wrote (research/results/*.json), and every verdict is
derived from those numbers here, so the page cannot say something the files do not.
"""

from __future__ import annotations

import json
from functools import lru_cache

from ..data.store import ROOT
from .common import envelope

RESULTS = ROOT / "research" / "results"


@lru_cache(maxsize=32)
def _read(name: str, _mtime: float) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def _load(name: str) -> dict | None:
    p = RESULTS / name
    return _read(name, p.stat().st_mtime) if p.exists() else None


def _versus(ci: list[float] | None) -> str:
    """'better' / 'worse' only when the whole 95 % interval is on one side of zero (lower error is better)."""
    if not ci or ci[0] is None or ci[0] != ci[0]:
        return "unknown"
    return "better" if ci[1] < 0 else "worse" if ci[0] > 0 else "undecided"


MODELS = [
    {
        "id": "naive",
        "name": "Repeat the past",
        "task": "Price and demand",
        "role": "baseline",
        "structure": "Yesterday's or last week's value at the same hour. No parameters.",
        "inputs": "Published history only",
    },
    {
        "id": "fundamental_v2",
        "name": "Market model",
        "task": "Day-ahead price",
        "role": "in use",
        "structure": "Linear programme that covers Finnish demand at least cost from wind, nuclear, hydro with a daily water "
        "budget, CHP and trade over four borders. The price is what one more MWh would cost.",
        "inputs": "Fingrid's day-ahead demand, wind and solar forecasts; the last week of hydro and CHP; neighbours' last prices",
    },
    {
        "id": "lightgbm",
        "name": "Boosted trees",
        "task": "Demand and small-scale solar",
        "role": "in use",
        "structure": "LightGBM. For demand it learns the error of Fingrid's own forecast; three models give the middle and the "
        "80 % range.",
        "inputs": "Weather forecasts issued 48 h ahead, calendar, lagged demand, Fingrid's forecast",
    },
    {
        "id": "gru",
        "name": "GRU network",
        "task": "Demand",
        "role": "tested",
        "structure": "Recurrent network that reads the 24 hours of the day in order. Same inputs and target as the trees.",
        "inputs": "As boosted trees",
    },
    {
        "id": "cfc",
        "name": "Liquid network (CfC)",
        "task": "Demand",
        "role": "tested",
        "structure": "Closed-form continuous-time network (Hasani et al. 2022): its memory gate depends explicitly on elapsed "
        "time. Same size as the GRU within 5 %.",
        "inputs": "As boosted trees",
    },
    {
        "id": "optimiser",
        "name": "Battery optimiser",
        "task": "Household schedule",
        "role": "in use",
        "structure": "Mixed-integer programme solved with HiGHS. An independent checker re-derives every physical limit.",
        "inputs": "Prices, home profile, tariff",
    },
]


def _price() -> dict | None:
    b, x = _load("b01_compare.json"), _load("fi_exante_calibration.json")
    if not b:
        return None
    p = b["periods"]["2026 (out-of-sample)"]
    ci = p["fundamental_v2_minus"]["naive_1d"]["ci95"]
    return {
        "id": "price",
        "question": "Can a model of the market predict tomorrow's price better than repeating yesterday's?",
        "verdict": _versus(ci),
        "metric": "Mean absolute error, EUR/MWh",
        "rows": [
            {"model": k, "value": v, "rmse": p["rmse"][k]} for k, v in sorted(p["day_weighted_mae"].items(), key=lambda t: t[1])
        ],
        "difference": {"against": "naive_1d", "mean": p["fundamental_v2_minus"]["naive_1d"]["mae_diff"], "ci95": ci},
        "days": p["days"],
        "period": "2026, not used for calibration",
        "protocol": "Forecasts use only what was published by 11:15 CET the day before. Settings chosen on 2025, scored once on 2026.",
        "caveats": [
            f"On the dearest tenth of quarter-hours the error is {p['mae_top10pct_price_intervals']['fundamental_v2']:.0f} "
            "EUR/MWh: price spikes are mostly missed.",
            f"The model gave no forecast on {x['test_2026']['winner']['abstained_days']} days with missing inputs." if x else "",
        ],
        "file": "research/results/b01_compare.json",
        "command": "uv run python research/b01_compare.py",
    }


def _demand() -> dict | None:
    t, n = _load("t18_demand_test.json"), _load("t19_demand.json")
    if not t:
        return None
    dep, m = t["deployed_variant"], t["metrics"]
    return {
        "id": "demand",
        "question": "Can we forecast Finnish demand better than the grid operator does?",
        "verdict": _versus(m[dep]["ci95_vs_fingrid_tso"]),
        "metric": "Mean absolute error, MW",
        "rows": [
            {"model": k, "value": round(v["mae"], 1), "rmse": round(v["rmse"], 1)}
            for k, v in sorted(m.items(), key=lambda q: q[1].get("mae", 1e9) if isinstance(q[1], dict) else 1e9)
            if not k.startswith("_")
        ],
        "deployed": dep,
        "difference": {
            "against": "fingrid_tso",
            "mean": round(m[dep]["mae_minus_fingrid_tso"], 1),
            "ci95": [round(v, 1) for v in m[dep]["ci95_vs_fingrid_tso"]],
        },
        "by_month": {k: {a: round(v[a], 1) for a in (dep, "fingrid_tso", "naive")} for k, v in t["by_month_mae"].items()},
        "period": " to ".join(t["test_period"]),
        "protocol": "Trained to June 2026, settings chosen on January-June 2026, scored once on the period after.",
        "caveats": ["The test period has no January-March, the hardest season for demand."],
        "file": "research/results/t18_demand_test.json",
        "command": "uv run --extra forecast python research/t18_forecast.py --stage test",
        "neural": n is not None,
    }


def _solar() -> dict | None:
    t = _load("t18_solar_test.json")
    if not t:
        return None
    dep, m = t["deployed_variant"], t["metrics"]
    return {
        "id": "solar",
        "question": "How well can we forecast what rooftop solar sends to the grid?",
        "verdict": _versus(m[dep]["ci95_vs_naive"]),
        "metric": "Mean absolute error, kWh per site and daylight hour",
        "rows": [
            {"model": k, "value": round(v["mae"], 3), "rmse": round(v["rmse"], 3)}
            for k, v in sorted(((a, b) for a, b in m.items() if not a.startswith("_")), key=lambda q: q[1]["mae"])
        ],
        "deployed": dep,
        "difference": {
            "against": "naive",
            "mean": round(m[dep]["mae_minus_naive"], 3),
            "ci95": [round(v, 3) for v in m[dep]["ci95_vs_naive"]],
        },
        "period": " to ".join(t["test_period"]),
        "protocol": "Same split as demand. Weather inputs are forecasts issued 48 hours ahead, never observations.",
        "caveats": ["Counts only energy fed to the grid, not what homes use themselves."],
        "file": "research/results/t18_solar_test.json",
        "command": "uv run --extra forecast python research/t18_forecast.py --stage test",
    }


def _neural() -> dict | None:
    n = _load("t19_demand.json")
    if not n:
        return None
    t = n["test"]
    names = ("lightgbm", "gru", "cfc", "gru+cfc+lightgbm", "fingrid_tso")
    best = min(("gru", "cfc"), key=lambda k: t[k]["mae"])
    return {
        "id": "neural",
        "question": "Do recurrent or liquid neural networks beat boosted trees on demand?",
        "verdict": _versus(t[best]["ci95_vs_lightgbm"]),
        "metric": "Mean absolute error, MW",
        "rows": [
            {
                "model": k,
                "value": round(t[k]["mae"], 1),
                "rmse": round(t[k]["rmse"], 1),
                "ci95": [round(v, 1) for v in t[k]["ci95_vs_lightgbm"]] if k != "lightgbm" else None,
                "seeds": n["seed_mae"].get(k),
                "parameters": n["models"].get(k, {}).get("parameters"),
                "fit_seconds": n["models"].get(k, {}).get("fit_seconds_per_seed"),
            }
            for k in sorted(names, key=lambda k: t[k]["mae"])
        ],
        "difference": {
            "against": "lightgbm",
            "model": best,
            "mean": round(t[best]["mae_minus_lightgbm"], 1),
            "ci95": [round(v, 1) for v in t[best]["ci95_vs_lightgbm"]],
        },
        "promoted": n["promoted"],
        "period": " to ".join(n["test_period"]),
        "protocol": "Same inputs, target and split; sizes matched within 5 %; four settings tried each; three seeds. A network "
        "replaces the trees only if the whole 95 % interval of the difference is below zero.",
        "caveats": ["The test period had been read once before, for the boosted trees."],
        "file": "research/results/t19_demand.json",
        "command": "uv run --extra forecast --with torch python research/t19_residual.py",
    }


def _ranges() -> dict | None:
    n = _load("t19_demand.json")
    if not n:
        return None
    return {
        "id": "ranges",
        "question": "When we say 80 %, is it 80 %?",
        "metric": "Share of hours inside the 80 % range (target 0.80)",
        "target": 0.8,
        "rows": [
            {
                "model": k,
                "raw": v["raw"]["coverage_80"],
                "validation": v["validation"]["coverage_80"],
                "rolling": v["rolling_56d"]["coverage_80"],
                "width_raw": round(v["raw"]["mean_width_80"]),
                "width_validation": round(v["validation"]["mean_width_80"]),
                "width_rolling": round(v["rolling_56d"]["mean_width_80"]),
            }
            for k, v in n["calibration"].items()
        ],
        "period": " to ".join(n["test_period"]),
        "protocol": "Conformal calibration: each edge of the range is moved by how far it was off on earlier data, either the "
        "fixed January-June period or the latest 56 days whose outcome was known.",
        "caveats": ["Coverage is an average over the period. Single cold spells can still fall outside."],
        "file": "research/results/t19_demand.json",
        "command": "uv run --extra forecast --with torch python research/t19_residual.py",
    }


def _battery() -> dict | None:
    e = _load("e1_battery_value.json")
    if not e:
        return None
    return {
        "id": "battery",
        "question": "How much of a battery's possible value survives when nothing is known in advance?",
        "metric": "Saving over the period, EUR",
        "period": " to ".join(e["period"]),
        "days": e["days"],
        "homes": e["homes"],
        "sensitivity": e["sensitivity_daily_plan_solar_house"],
        "protocol": "Real prices; synthetic homes with seeded disturbances in use and sunshine. Policies see forecasts, costs are "
        "counted on what happened. The upper bound knows everything in advance.",
        "caveats": [
            "Homes and disturbances are synthetic: the ranking of policies is the result, not the euros.",
            "The battery's price is not in these numbers. See Investment for payback.",
        ],
        "file": "research/results/e1_battery_value.json",
        "command": "uv run python research/e1_battery_value.py",
    }


def _market() -> dict | None:
    c = _load("fi_calibration.json")
    if not c:
        return None
    v2, base = c["test"]["v2"], c["test"]["baselines_mae"]
    ci = c["test"]["v2_minus_FI=SE1_daily_mae_ci95"]
    return {
        "id": "market",
        "question": "Does the market model behind the scenarios behave like the real market?",
        "verdict": _versus(ci),
        "metric": "Mean absolute error, EUR/MWh",
        "rows": [
            {"model": "market model", "value": v2["mae"], "rmse": v2["rmse"]},
            {"model": "price of northern Sweden (SE1)", "value": base["FI=SE1"], "rmse": None},
            {"model": "price of Estonia", "value": base["FI=EE"], "rmse": None},
        ],
        "difference": {"against": "FI=SE1", "mean": round(v2["mae"] - base["FI=SE1"], 2), "ci95": ci},
        "period": " to ".join(c["protocol"]["test_locked"]),
        "protocol": "Rebuilds past days from measured demand, generation and neighbours' prices. Calibrated on 2025, scored on 2026.",
        "caveats": [
            f"When Finland's price separates from Sweden's the error is {v2['mae_when_decoupled']} EUR/MWh, against "
            f"{v2['mae_when_coupled']} when they move together.",
            "It sees the neighbours' prices from the same auction, so this is an explanation, not a forecast.",
            "It imports more Estonian power than Finland did, so its CO2 level runs high; scenarios use its changes only.",
        ],
        "file": "research/results/fi_calibration.json",
        "command": "uv run python research/fi_calibrate.py",
    }


def _emissions() -> dict | None:
    e = _load("emission_factors.json")
    if not e:
        return None
    p = e["production"]
    return {
        "id": "emissions",
        "question": "Where do the CO2 numbers come from?",
        "metric": "Recovered factor, gCO2/kWh",
        "rows": [
            {"model": k, "value": v}
            for k, v in {**p["factors_g_per_kwh"], **{f"import {a.upper()}": b for a, b in e["imports"]["factors_g_per_kwh"].items()}}.items()
        ],
        "check": {k: p[k] for k in ("r2_check", "published_mean_check", "estimate_mean_check", "mae_g_per_kwh_check")},
        "period": f"fitted on {e['fit']}, checked on 2026",
        "protocol": "Fingrid publishes the total, not the factor per source. Non-negative least squares on hourly data recovers "
        "what its estimate implies.",
        "caveats": ["Direct combustion only, averages not marginal. Biomass counts as Fingrid counts it."],
        "file": "research/results/emission_factors.json",
        "command": "uv run python research/emission_factors.py",
    }


SHAPE_NAMES = {
    "ramp": "the change slides from hour to hour",
    "stretch": "differences inside the hour grow with the price",
    "front": "three quarters of it in the first half-hour",
    "back": "three quarters of it in the second half-hour",
}


def _coupling() -> dict | None:
    c = _load("coupling_sensitivity.json")
    if not c:
        return None
    return {
        "id": "coupling",
        "question": "Does it matter that an hourly price change is spread evenly over the quarter-hours?",
        "metric": "Error in the home's daily bill in 19 of 20 cases, EUR",
        "rows": [{"model": SHAPE_NAMES[k], "value": round(v["bill"]["p95"], 3)} for k, v in c["by_shape"].items()],
        "check": {
            "effect_median_eur": c["all"]["effect_bill"]["median"],
            "effect_p95_eur": c["all"]["effect_bill"]["p95"],
            "gentle_p95_eur": max(c["by_shape"][k]["bill"]["p95"] for k in ("ramp", "stretch")),
            "harsh_p95_eur": max(c["by_shape"][k]["bill"]["p95"] for k in ("front", "back")),
            "gentle_sharing_p95_eur": max(c["by_shape"][k]["sharing"]["p95"] for k in ("ramp", "stretch")),
            "harsh_sharing_p95_eur": max(c["by_shape"][k]["sharing"]["p95"] for k in ("front", "back")),
            "gentle_appliance_p95_eur": max(c["by_shape"][k]["appliance_regret"]["p95"] for k in ("ramp", "stretch")),
        },
        "days": c["days_used"],
        "period": " to ".join(c["period"]),
        "protocol": f"{c['days_used']} days, four scenarios, one house with solar and a battery, four homes that share, five appliances. "
        "The even split is replaced by four others with the same hourly average, and everything is planned again.",
        "caveats": [
            "This is an approximation, not coupled market clearing: nobody has cleared the changed day quarter by quarter.",
            "It tests the split inside the hour only. Errors of the market model itself come on top and are not measured here.",
        ],
        "file": "research/results/coupling_sensitivity.json",
        "command": "uv run python research/coupling_sensitivity.py --days 120",
    }


# What is connected to what. Shown in Research and read by agents; the tests in test_scenario_link.py hold it to the code.
COUPLING = [
    {"from": "Market", "to": "Household", "status": "connected", "how": "Published price plus the model's hourly change. The battery is planned again."},
    {"from": "Market", "to": "Community", "status": "connected", "how": "The same price change for every home. All batteries and cars are planned again."},
    {"from": "Market", "to": "Appliances", "status": "connected", "how": "The same price change. The cheapest times are found again."},
    {"from": "Household", "to": "Community", "status": "connected", "how": "Your house can join as one of the homes, with the same tariff as the rest."},
    {"from": "Market", "to": "Investment", "status": "not connected", "how": "One changed day cannot stand for a year of prices."},
    {"from": "Market", "to": "Spot or fixed contract", "status": "not connected", "how": "It replays twelve months of past prices."},
    {"from": "Market", "to": "Forecasts", "status": "not connected", "how": "A scenario needs a past day with measured demand and generation."},
    {"from": "Homes and communities", "to": "Market", "status": "not modelled", "how": "A few homes are too small to move the price. There is no feedback."},
    {"from": "Finland", "to": "Neighbouring countries", "status": "not modelled", "how": "Their prices stay as published, whatever changes in Finland."},
]  # fmt: skip

LIMITS = [
    "Homes are synthetic unless you upload a meter file. Every saving is simulated.",
    "Published prices come from Energy-Charts for private use. A public site may only show made-up data until a licence exists.",
    "Scenarios keep neighbours' prices fixed, so they show Finland's response only.",
    "The scales are linked one way, from market to homes, and by an approximation. They are not one coupled system.",
    "Weather forecasts are stamped with a rule for their issue time, not with the true issue time.",
    "No interviews or usability tests with people have been done yet.",
]


def overview() -> dict:
    ex = [f() for f in (_price, _demand, _neural, _ranges, _battery, _market, _coupling, _solar, _emissions)]
    ex = [{**e, "caveats": [c for c in e["caveats"] if c]} for e in ex if e]
    return envelope(
        {
            "models": MODELS,
            "experiments": ex,
            "coupling": COUPLING,
            "limits": LIMITS,
            "rules": [
                "Split by time, never at random. Nothing published after the forecast moment is used.",
                "Settings are chosen on earlier data; the test period is scored once.",
                "A model is called better only when the whole 95 % interval of the difference says so.",
                "Failed and undecided experiments stay on this page.",
            ],
        },
        assumptions=["Numbers are read from research/results in the repository."],
        data_status="published",
    )
