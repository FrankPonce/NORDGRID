"""Market scene (PR-09, roadmap T14) and bounded what-if scenarios (spec tool `market.simulate`).

`get_scene(day)` returns, per hour of a Helsinki day, the published prices of FI and its neighbours, measured
interconnector flows, Finland's generation mix and demand, and the fundamental model's reconstruction.

`simulate(day, ...)` re-runs the Finland dispatch model (CALIBRATED_V2) with modified inputs and returns base vs
scenario. Neighbour prices are held fixed (they are price-taking zones in this model), so results show Finland's
response only; this limitation is reported with every result.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np

from ..data.store import iso
from ..domain.emissions import FACTORS, METHOD, day_emissions
from ..domain.fi_market import (
    BORDERS,
    CALIBRATED_V2,
    NEIGHBOURS,
    DayResult,
    prepare_day,
    solve_prepared,
)
from . import scenario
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
def _prepared(day: date, store_id: int, stamp: int) -> dict:
    return prepare_day(get_store(), day)


def _inputs(day: date) -> dict:
    s = get_store()
    return _prepared(day, id(s), s.stamp(day))


def _round(a, digits=1):
    return [
        None if (v is None or not np.isfinite(v)) else round(float(v), digits) + 0.0 for v in np.asarray(a, float)
    ]


def get_scene(day: str | None = None) -> dict:
    d = _day(day)
    p = _inputs(d)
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
    withheld = get_store().withheld_prices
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
            **{
                z: {"price": [None] * len(hours) if z in withheld else _round(p[f"price_{z}"], 2)}
                for z in NEIGHBOURS
            },
        },
        "withheld_prices": withheld,
        "flows_mw": {z: _round(-p[k], 0) for z, k in FLOWS.items()},  # + = into Finland (import)
        "flow_sign": "positive = import into Finland",
        "capacity_basis": {b: p["_caps"][b][2] for b in BORDERS},
        "model": "fundamental reconstruction CALIBRATED_V2 (ADR-0007)",
    }
    store = get_store()
    return envelope(
        payload,
        units={"price": "EUR/MWh", "flows": "MW", "mix": "MW"},
        sources=source_refs(store, [*store.price_sources, "fingrid"]),
        assumptions=LIMITATIONS,
        data_status="published",
    )


def _solve_scenario(
    d: date,
    wind_scale: float = 1.0,
    demand_scale: float = 1.0,
    nuclear_outage_mw: float = 0.0,
    capacity_scale: dict | None = None,
) -> tuple[DayResult, DayResult, dict]:
    """Validate the bounds, then solve the measured day and the same day with changed inputs."""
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
    base_in = _inputs(d)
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
    return base, alt, caps


def identify(d: date, params: dict, caps: dict) -> dict:
    """Reproducible id of a scenario (see services/scenario.py): day, inputs, data, model settings and solver."""
    return scenario.market_identity(d, _inputs(d), params, caps)


def simulate(
    day: str | None = None,
    wind_scale: float = 1.0,
    demand_scale: float = 1.0,
    nuclear_outage_mw: float = 0.0,
    capacity_scale: dict | None = None,
) -> dict:
    d = _day(day)
    base, alt, caps = _solve_scenario(d, wind_scale, demand_scale, nuclear_outage_mw, capacity_scale)

    def imp(r):
        return r.net_import_model

    params = {"wind_scale": wind_scale, "demand_scale": demand_scale, "nuclear_outage_mw": nuclear_outage_mw}
    ident = identify(d, params, caps)
    payload = {
        "day": d.isoformat(),
        "scenario_id": ident["scenario_id"],
        "baseline_id": identify(d, {}, {b: 1.0 for b in BORDERS})["scenario_id"],
        "scenario_basis": ident["basis"],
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
        sources=source_refs(get_store(), [*get_store().price_sources, "fingrid"]),
        assumptions=LIMITATIONS,
        warnings=warnings,
        data_status="simulated",
    )


def _household(profile: dict, d: date, hours_utc: list[str], base_price, alt_price) -> tuple[dict, dict, list]:
    """One household's cost on the published prices, and on those prices plus the model's hourly change."""
    from . import home

    p = home._validate(profile)
    prob, src_ids = home.build_problem(p, *home._day_bounds(d, 24))
    changed = scenario.apply(prob, {h: b - a for h, a, b in zip(hours_utc, base_price, alt_price, strict=True)})

    def costs(q) -> dict:
        r = home.run_all_policies(q, ("no_battery", "optimised"))
        return {k: round(v.ledger.total_eur, 4) for k, v in r.items()}

    return costs(prob), costs(changed), src_ids


def household_impact(profile: dict, day: str | None = None, **inputs) -> dict:
    """What a market scenario does to one household's cost for that day.

    The model's hourly price change (scenario minus model base) is added to the published prices, so the model's own
    level error does not leak into the household's bill. The battery is re-optimised against the changed prices.
    """
    sim = simulate(day, **inputs)
    s = sim["payload"]
    h = _household(
        profile, date.fromisoformat(s["day"]), s["hours_utc"], s["base"]["fi_price"], s["scenario_result"]["fi_price"]
    )
    base, alt, src_ids = h
    return envelope(
        {
            "day": s["day"],
            "scenario_id": s["scenario_id"],
            "baseline_id": s["baseline_id"],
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
        sources=source_refs(get_store(), sorted({*src_ids, *get_store().price_sources, "fingrid"})),
        assumptions=[
            *LIMITATIONS,
            "Scenario household prices = published prices plus the model's hourly price change.",
            *scenario.ASSUMPTIONS,
        ],
        warnings=sim["warnings"],
        data_status="simulated",
    )


MAX_COMPARE = 4
HOUSEHOLD_NOTE = [
    "Household prices = published prices plus the model's hourly price change; consumption does not react.",
    "Household costs are simulated for the given (default synthetic) home.",
]


def compare(day: str | None, scenarios: list[dict], profile: dict | None = None) -> dict:
    """Up to four scenarios next to the measured day: price, generation, trade, CO2 and one household's cost."""
    d = _day(day)
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= MAX_COMPARE:
        raise NordgridError("INVALID_INPUT", f"Give 1..{MAX_COMPARE} scenarios")
    allowed = {"label", "wind_scale", "demand_scale", "nuclear_outage_mw", "capacity_scale"}
    cols, src_ids, warnings, base = [], set(), [], None
    for k, sc in enumerate(scenarios):
        if not isinstance(sc, dict) or set(sc) - allowed:
            raise NordgridError("INVALID_INPUT", f"Scenario {k + 1}: allowed fields are {sorted(allowed)}")
        label = str(sc.get("label") or f"Scenario {k + 1}")[:60]
        params = {x: sc[x] for x in allowed - {"label"} if sc.get(x) is not None}
        base, alt, caps = _solve_scenario(d, **params)
        hours = [iso(h) for h in base.hours_utc]
        bp, ap = _round(base.price_model, 2), _round(alt.price_model, 2)
        cb, ca, ids = _household(profile or {}, d, hours, bp, ap)
        src_ids |= set(ids)
        if not cols:
            cols.append({"label": "The day as it was (model)", "scenario": None, "scenario_id": identify(d, {}, {b: 1.0 for b in BORDERS})["scenario_id"], **_column(base, cb, cb)})
        col = {"label": label, "scenario_id": identify(d, params, caps)["scenario_id"], "scenario": {**params, "capacity_scale": caps}, **_column(alt, cb, ca)}
        if col["unserved_mwh"] > 0:
            col["short_of_power"] = True
            warnings.append(
                f"{label}: the model runs out of supply, so its price is the 4,000 EUR/MWh ceiling and neither the "
                "price nor the household cost is a forecast."
            )
        cols.append(col)
    measured = _measured_intensity(d)
    for c in cols:
        for k in ("co2_t", "co2_g_per_kwh"):
            c[f"{k}_change"] = round(c[k] - cols[0][k], 1)
        # the model's level is biased (see emissions.METHOD): anchor to the measured day, as with household prices
        c["co2_g_per_kwh_anchored"] = (
            None if measured is None else round(max(0.0, measured + c["co2_g_per_kwh_change"]), 1)
        )
    return envelope(
        {
            "day": d.isoformat(),
            "hours_utc": [iso(h) for h in base.hours_utc],
            "hours_local": [h.astimezone(HEL).strftime("%H:%M") for h in base.hours_utc],
            "columns": cols,
            "measured_co2_g_per_kwh": measured,
            "emission_factors_g_per_kwh": FACTORS,
            "costs_are": "simulated",
        },
        units={
            "price": "EUR/MWh",
            "generation": "GWh/day",
            "imports": "GWh/day, + = into Finland",
            "co2": "t/day and gCO2/kWh of Finnish consumption (direct emissions)",
            "household": "EUR/day",
        },
        sources=source_refs(get_store(), sorted({*src_ids, *get_store().price_sources, "fingrid"})),
        assumptions=[*LIMITATIONS, *METHOD, *HOUSEHOLD_NOTE],
        warnings=warnings,
        data_status="simulated",
    )


def _column(r: DayResult, base_cost: dict, cost: dict) -> dict:
    e = day_emissions(r)
    return {
        "price_mean": round(float(np.mean(r.price_model)), 2) + 0.0,
        "price_max": round(float(np.max(r.price_model)), 2) + 0.0,
        "price": _round(r.price_model, 2),
        "generation_gwh": {k: round(float(np.sum(v)) / 1000, 2) for k, v in r.generation_mw.items()},
        "imports_gwh": {k: round(float(np.sum(v)) / 1000, 2) for k, v in r.imports_mw.items()},
        "net_import_gwh": round(float(np.sum(r.net_import_model)) / 1000, 2),
        "unserved_mwh": round(float(np.sum(r.unserved_mw)), 1),
        **e,
        "household_cost_eur": cost,
        "household_change_eur": {k: round(cost[k] - base_cost[k], 4) for k in cost},
    }


def _measured_intensity(d: date) -> float | None:
    """Fingrid's own estimate for the same day (consumption basis), as a check on the model's figure."""
    from ..domain.fi_market import hourly
    from .home import _day_bounds

    a, b = _day_bounds(d, 24)
    v = hourly(get_store(), "co2_consumed_g_per_kwh", "FI", a, b, "fingrid")
    return None if np.isnan(v).mean() > 0.2 else round(float(np.nanmean(v)), 1)


DRIVERS = {
    "wind": ("wind_generation_mw",),
    "demand": ("consumption_mw",),
    "nuclear": ("nuclear_generation_mw",),
    "hydro": ("hydro_generation_mw",),
    "chp_and_other": ("chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw"),
    "neighbour_prices": tuple(f"price_{z}" for z in NEIGHBOURS),
}


def get_drivers(day: str | None = None, reference_day: str | None = None) -> dict:
    """What moved the modelled price against a reference day (default: a week earlier).

    One input at a time is set back to the reference day and the model re-solved; the price difference is that
    input's effect. Effects are model results, overlap (hence `interaction`), and are not proof of cause.
    """
    d = _day(day)
    ref = _day(reference_day) if reference_day else d - timedelta(days=7)
    if ref == d:
        raise NordgridError("INVALID_INPUT", "reference_day must differ from day")
    now, old = _inputs(d), _inputs(ref)
    if len(now["hours"]) != len(old["hours"]):
        raise NordgridError(
            "UNAVAILABLE", "The two days have different lengths (clock change)", hint="Pick another reference day."
        )
    r_now, r_old = solve_prepared(now, CALIBRATED_V2), solve_prepared(old, CALIBRATED_V2)
    if r_now is None or r_old is None:
        raise NordgridError("UNAVAILABLE", "Inputs incomplete for one of the days", hint="Pick another day.")
    gen = tuple(k for ks in DRIVERS.values() for k in ks if k.endswith("_mw") and k != "consumption_mw")
    rows = []
    for name, keys in DRIVERS.items():
        x = dict(now)
        for k in keys:
            x[k] = old[k]
            if k in gen:  # keep the residual "other" output unchanged
                x["production_mw"] = x["production_mw"] + old[k] - now[k]
        r = solve_prepared(x, CALIBRATED_V2)
        if r is None:
            continue
        unit = "EUR/MWh" if name == "neighbour_prices" else "MW"
        agg = np.mean if name == "neighbour_prices" else np.sum
        rows.append(
            {
                "driver": name,
                "effect_eur_mwh": round(float(np.mean(r_now.price_model) - np.mean(r.price_model)), 2),
                "day_mean": round(float(np.nanmean(agg([now[k] for k in keys], axis=0))), 1),
                "reference_mean": round(float(np.nanmean(agg([old[k] for k in keys], axis=0))), 1),
                "unit": unit,
            }
        )
    rows.sort(key=lambda x: -abs(x["effect_eur_mwh"]))
    change = float(np.mean(r_now.price_model) - np.mean(r_old.price_model))
    actual = float(np.nanmean(now["price_FI"]) - np.nanmean(old["price_FI"]))
    return envelope(
        {
            "day": d.isoformat(),
            "reference_day": ref.isoformat(),
            "published_change_eur_mwh": round(actual, 2),
            "model_change_eur_mwh": round(change, 2),
            "drivers": rows,
            "interaction_eur_mwh": round(change - sum(r["effect_eur_mwh"] for r in rows), 2),
        },
        units={"effect": "EUR/MWh, daily mean"},
        sources=source_refs(get_store(), [*get_store().price_sources, "fingrid"]),
        assumptions=[
            *LIMITATIONS,
            "Each effect changes one input back to the reference day and re-solves the model; effects overlap, and "
            "'interaction' is what the single changes do not add up to. Model attribution, not proof of cause.",
        ],
        data_status="simulated",
    )
