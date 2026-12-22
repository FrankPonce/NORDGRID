"""Market scene (PR-09, roadmap T14) and bounded what-if scenarios (spec tool `market.simulate`).

`get_scene(day)` returns, per hour of a Helsinki day, the published prices of FI and its neighbours, measured
interconnector flows, Finland's generation mix and demand, and the fundamental model's reconstruction.

`simulate(day, ...)` re-runs the Finland dispatch model (CALIBRATED_V2) with modified inputs and returns base vs
scenario. Neighbour prices are held fixed (they are price-taking zones in this model), so results show Finland's
response only; this limitation is reported with every result.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np

from ..data.store import iso
from ..domain.fi_market import BORDERS, CALIBRATED_V2, NEIGHBOURS, prepare_day, solve_prepared
from .common import NordgridError, envelope, get_store, source_refs

HEL = ZoneInfo("Europe/Helsinki")
LIMITS = {
    "wind_scale": (0.0, 2.0),
    "demand_scale": (0.8, 1.2),
    "nuclear_outage_mw": (0.0, 4500.0),
    "capacity_scale": (0.0, 1.5),
}
MIX = (
    "nuclear_generation_mw",
    "hydro_generation_mw",
    "wind_generation_mw",
    "chp_district_heat_mw",
    "chp_industry_mw",
    "reserve_small_mw",
)
FLOWS = {"SE1": "flow_fi_se1_mw", "SE3": "flow_fi_se3_mw", "EE": "flow_fi_ee_mw", "NO4": "flow_fi_no_mw"}
LIMITATIONS = [
    "Neighbour prices are held at their published values (price-taking zones): scenarios show Finland's response only.",
    "Simplified marginal-cost model: no bid curves, unit commitment or flow-based coupling; not an equivalent of PLEXOS.",
    "Map: terrain and coastlines from NOAA ETOPO 2022; land borders between zones are simplified.",
]


def _day(day: str | None) -> date:
    try:
        return date.fromisoformat(day) if day else (datetime.now(HEL).date() - timedelta(days=1))
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (Helsinki date)") from e


@lru_cache(maxsize=64)
def _prepared(day: date, store_id: int) -> dict:
    return prepare_day(get_store(), day)


def _round(a, digits=1):
    return [
        None if (v is None or not np.isfinite(v)) else round(float(v), digits) for v in np.asarray(a, float)
    ]


def get_scene(day: str | None = None) -> dict:
    d = _day(day)
    p = _prepared(d, id(get_store()))
    hours = p["hours"]
    if np.isnan(p["price_FI"]).all():
        raise NordgridError(
            "UNAVAILABLE", f"No published prices for {d.isoformat()}", hint="Pick an earlier day."
        )
    r = solve_prepared(p, CALIBRATED_V2)
    model_price = np.full(len(hours), np.nan)
    if r is not None:
        idx = {h: k for k, h in enumerate(hours)}
        for h, v in zip(r.hours_utc, r.price_model, strict=True):
            model_price[idx[h]] = v
    payload = {
        "day": d.isoformat(),
        "hours_utc": [iso(h) for h in hours],
        "hours_local": [h.astimezone(HEL).strftime("%H:%M") for h in hours],
        "zones": {
            "FI": {
                "price": _round(p["price_FI"], 2),
                "model_price": _round(model_price, 2),
                "demand_mw": _round(p["consumption_mw"], 0),
                "mix_mw": {k.replace("_generation_mw", "").replace("_mw", ""): _round(p[k], 0) for k in MIX},
            },
            **{z: {"price": _round(p[f"price_{z}"], 2)} for z in NEIGHBOURS},
        },
        "flows_mw": {z: _round(-p[k], 0) for z, k in FLOWS.items()},  # + = into Finland (import)
        "flow_sign": "positive = import into Finland",
        "capacity_basis": {b: p["_caps"][b][2] for b in BORDERS},
        "model": "fundamental reconstruction CALIBRATED_V2 (ADR-0007)",
    }
    store = get_store()
    return envelope(
        payload,
        units={"price": "EUR/MWh", "flows": "MW", "mix": "MW"},
        sources=source_refs(store, ["energy_charts", "fingrid"]),
        assumptions=LIMITATIONS,
        data_status="published",
    )


def simulate(
    day: str | None = None,
    wind_scale: float = 1.0,
    demand_scale: float = 1.0,
    nuclear_outage_mw: float = 0.0,
    capacity_scale: dict | None = None,
) -> dict:
    d = _day(day)
    caps = {b: 1.0 for b in BORDERS} | {k.lower(): v for k, v in (capacity_scale or {}).items()}
    checks = {
        "wind_scale": wind_scale,
        "demand_scale": demand_scale,
        "nuclear_outage_mw": nuclear_outage_mw,
        **{f"capacity_scale.{b}": v for b, v in caps.items()},
    }
    for name, v in checks.items():
        lo, hi = LIMITS[name.split(".")[0]]
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise NordgridError("INVALID_INPUT", f"{name} must be within [{lo}, {hi}]", {"value": v})
    unknown = set(caps) - set(BORDERS)
    if unknown:
        raise NordgridError(
            "INVALID_INPUT", f"unknown borders {sorted(unknown)}", {"borders": sorted(BORDERS)}
        )
    base_in = _prepared(d, id(get_store()))
    if np.isnan(base_in["price_FI"]).all():
        raise NordgridError("UNAVAILABLE", f"No published prices for {d.isoformat()}")
    scen = dict(base_in)
    scen["wind_generation_mw"] = base_in["wind_generation_mw"] * wind_scale
    scen["consumption_mw"] = base_in["consumption_mw"] * demand_scale
    nuc = base_in["nuclear_generation_mw"]
    scen["nuclear_generation_mw"] = np.maximum(nuc - nuclear_outage_mw, 0)
    # keep 'other' (production residual) unchanged when generation inputs move
    scen["production_mw"] = (
        base_in["production_mw"]
        + (scen["wind_generation_mw"] - base_in["wind_generation_mw"])
        + (scen["nuclear_generation_mw"] - nuc)
    )
    scen["_cap_scale"] = caps
    base, alt = solve_prepared(base_in, CALIBRATED_V2), solve_prepared(scen, CALIBRATED_V2)
    if base is None or alt is None:
        raise NordgridError("UNAVAILABLE", "Inputs incomplete for this day", hint="Pick another day.")

    def imp(r):
        return r.net_import_model

    payload = {
        "day": d.isoformat(),
        "scenario": {
            "wind_scale": wind_scale,
            "demand_scale": demand_scale,
            "nuclear_outage_mw": nuclear_outage_mw,
            "capacity_scale": caps,
        },
        "hours_utc": [iso(h) for h in base.hours_utc],
        "base": {
            "fi_price": _round(base.price_model, 2),
            "net_import_mw": _round(imp(base), 0),
            "unserved_mw": _round(base.unserved_mw, 0),
        },
        "scenario_result": {
            "fi_price": _round(alt.price_model, 2),
            "net_import_mw": _round(imp(alt), 0),
            "unserved_mw": _round(alt.unserved_mw, 0),
        },
        "summary": {
            "mean_price_base": round(float(np.mean(base.price_model)), 2),
            "mean_price_scenario": round(float(np.mean(alt.price_model)), 2),
            "mean_price_change": round(float(np.mean(alt.price_model - base.price_model)), 2),
            "max_price_scenario": round(float(np.max(alt.price_model)), 2),
            "hours_decoupled_from_SE1_base": int(
                np.sum(np.abs(base.price_model - base.neighbour_prices["SE1"]) > 1)
            ),
            "hours_decoupled_from_SE1_scenario": int(
                np.sum(np.abs(alt.price_model - alt.neighbour_prices["SE1"]) > 1)
            ),
            "unserved_mwh_scenario": round(float(np.sum(alt.unserved_mw)), 1),
            "mean_net_import_change_mw": round(float(np.mean(imp(alt) - imp(base))), 0),
        },
    }
    warnings = []
    if payload["summary"]["unserved_mwh_scenario"] > 0:
        warnings.append(
            "The model runs out of supply in this scenario (unserved energy, prices at the 4,000 EUR/MWh "
            "ceiling). Strategic reserves, extra emergency imports and further demand response are not modelled, "
            "so read this as 'Finland would be very tight', not as a price forecast."
        )
    return envelope(
        payload,
        units={"price": "EUR/MWh", "power": "MW", "energy": "MWh"},
        sources=source_refs(get_store(), ["energy_charts", "fingrid"]),
        assumptions=LIMITATIONS,
        warnings=warnings,
        data_status="simulated",
    )


def household_impact(profile: dict, day: str | None = None, **scenario) -> dict:
    """What a market scenario does to one household's cost for that day.

    The model's hourly price change (scenario minus model base) is added to the published prices, so the model's own
    level error does not leak into the household's bill. The battery is re-optimised against the changed prices.
    """
    from . import home

    sim = simulate(day, **scenario)
    s = sim["payload"]
    d = date.fromisoformat(s["day"])
    p = home._validate(profile)
    prob, src_ids = home.build_problem(p, *home._day_bounds(d, 24))
    delta = {
        h: b - a
        for h, a, b in zip(
            s["hours_utc"], s["base"]["fi_price"], s["scenario_result"]["fi_price"], strict=True
        )
    }
    hours = [iso(t.replace(minute=0, second=0, microsecond=0)) for t in prob.starts_utc]
    missing = sorted({h for h in hours if h not in delta})
    if missing:
        raise NordgridError(
            "UNAVAILABLE", "The market model does not cover this whole day", {"missing": missing}
        )
    changed = replace(prob, spot_eur_mwh=prob.spot_eur_mwh + np.array([delta[h] for h in hours]))

    def costs(q) -> dict:
        r = home.run_all_policies(q, ("no_battery", "optimised"))
        return {k: round(v.ledger.total_eur, 4) for k, v in r.items()}

    base, alt = costs(prob), costs(changed)
    return envelope(
        {
            "day": s["day"],
            "scenario": s["scenario"],
            "summary": s["summary"],
            "household": {
                "base_cost_eur": base,
                "scenario_cost_eur": alt,
                "change_eur": {k: round(alt[k] - base[k], 4) for k in base},
            },
            "costs_are": "simulated",
        },
        units={"cost": "EUR/day", "price": "EUR/MWh"},
        sources=source_refs(get_store(), sorted({*src_ids, "energy_charts", "fingrid"})),
        assumptions=[
            *LIMITATIONS,
            "Scenario household prices = published prices plus the model's hourly price change.",
            "The household's consumption does not react to the price change; only its battery schedule does.",
        ],
        warnings=sim["warnings"],
        data_status="simulated",
    )
