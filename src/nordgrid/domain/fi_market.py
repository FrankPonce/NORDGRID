"""Finland + coupled neighbours: hourly fundamental RECONSTRUCTION model (T13, research spec E2 "diagnostic").

Inputs are the ACTUAL hourly values of each day (Fingrid demand, generation by type, official day-ahead transfer
capacities) and the neighbours' ACTUAL day-ahead prices from the same auction. It therefore explains prices after
the fact; it is not a forecast. The ex-ante version replaces every input with what was published before gate
closure.

Supply representation (assumptions, documented and reported with every result):
  * CHP (district heat + industrial), reserve/small-scale and residual "other" (incl. solar): must-run at actual output.
  * Wind: offered at 0 EUR/MWh up to actual output.   * Nuclear: offered at 8 EUR/MWh up to actual output.
  * Hydro: 0 EUR/MWh, daily energy budget = actual daily hydro energy, hourly band [0.6 x daily mean, 1.15 x daily max];
    the budget's dual is the implied water value.
  * Scarcity blocks: 700 MW condensing at 120, 500 MW peaking at 250, 600 MW demand response at 600 EUR/MWh.
  * SE1, SE3, EE: price-taking neighbours (unlimited offers and bids at their actual price) behind official day-ahead
    capacities where published, else a proxy from the previous 30 days of measured flows (see border_capacity);
    NO4 behind a fixed 70 MW link. Russia: no trade.
  * Surplus spills at 0 EUR/MWh (the model cannot produce FI-specific negative prices; neighbours' negative prices pass through).
Not modelled: bid curves, block orders, unit commitment, ramping, intraday, flow-based coupling.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ..data.store import Store, iso
from .market import EnergyBudget, FlexDemand, Line, Unit, solve_dispatch

HEL = ZoneInfo("Europe/Helsinki")
BIG = 1e5
ASSUMPTIONS = {
    "nuclear_mc": 8.0, "wind_mc": 0.0, "hydro_band": (0.6, 1.15),
    "scarcity_blocks": [("condensing", 700.0, 120.0), ("peaking", 500.0, 250.0), ("demand_response", 600.0, 600.0)],
    "no4_link_mw": 70.0, "spill_cost": 0.0,
    # v2 knobs (calibrated on 2025 only; defaults reproduce v1)
    "cap_quantile": 0.995,           # capacity proxy quantile of prior 30-day measured flows
    "neighbour_block_mw": None,      # None = infinitely deep neighbours at one price (v1); else MW per block
    "neighbour_offsets": (1.0, 3.0, 8.0, 20.0),   # EUR/MWh above (offers) / below (bids) the neighbour price
    "neighbour_tail_offset": 50.0,   # unlimited depth this far from the neighbour price
    "chp_flex_share": 0.0,           # share of CHP output that is flexible (offered at chp_flex_mc), rest must-run
    "chp_flex_mc": 60.0,
    "demand_flex_share": 0.0,        # share of load that bids (boilers, industry), split over demand_flex_bids
    "demand_flex_bids": (40.0, 90.0, 200.0),
}
# v2: calibrated on 2025 only (research/fi_calibrate.py); 2026 was locked and scored once.
CALIBRATED_V2 = {**ASSUMPTIONS, "nuclear_mc": 0.0, "cap_quantile": 0.95}

FI_SERIES = ("consumption_mw", "wind_generation_mw", "production_mw", "nuclear_generation_mw", "hydro_generation_mw",
             "chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw",
             "cap_fi_se1_mw", "cap_se1_fi_mw", "cap_fi_se3_mw", "cap_se3_fi_mw", "cap_fi_ee_mw", "cap_ee_fi_mw",
             "flow_fi_se1_mw", "flow_fi_se3_mw", "flow_fi_ee_mw", "flow_fi_no_mw")
NEIGHBOURS = ("SE1", "SE3", "EE", "NO4")


def hourly(store: Store, metric: str, zone: str, start: datetime, end: datetime, source: str | None = None) -> np.ndarray:
    """Hourly means on the UTC hour grid [start, end); NaN where any part of the hour is missing."""
    q = ("SELECT interval_start_utc, interval_end_utc, value FROM observations o WHERE metric=? AND zone=? "
         "AND interval_start_utc >= ? AND interval_start_utc < ? AND revision = (SELECT MAX(revision) FROM observations i "
         "WHERE i.metric=o.metric AND i.zone=o.zone AND i.source_id=o.source_id AND i.interval_start_utc=o.interval_start_utc)")
    params = [metric, zone, iso(start), iso(end)]
    if source:
        q += " AND source_id=?"
        params.append(source)
    n = int((end - start).total_seconds() // 3600)
    acc, cover = np.zeros(n), np.zeros(n)
    with store.connect() as c:
        for s, e, v in c.execute(q, params):
            ts = datetime.fromisoformat(s.replace("Z", "+00:00"))
            te = datetime.fromisoformat(e.replace("Z", "+00:00"))
            k = int((ts - start).total_seconds() // 3600)
            frac = min((te - ts).total_seconds(), 3600) / 3600
            if 0 <= k < n:
                if frac >= 1:  # hourly or longer: value applies to the hour
                    acc[k] += v
                    cover[k] += 1
                else:
                    acc[k] += v * frac
                    cover[k] += frac
    out = np.full(n, np.nan)
    ok = cover >= 0.999
    out[ok] = acc[ok] / np.where(cover[ok] > 1, cover[ok], 1)
    return out


@dataclass
class DayResult:
    day: date
    hours_utc: list[datetime]
    price_model: np.ndarray
    price_actual: np.ndarray
    neighbour_prices: dict[str, np.ndarray]
    net_import_model: np.ndarray
    net_import_measured: np.ndarray
    water_value: float | None
    unserved_mw: np.ndarray
    skipped_hours: int
    capacity_basis: dict


def load_day(store: Store, day: date) -> dict:
    start = datetime.combine(day, time(0), HEL).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), HEL).astimezone(UTC)
    d = {m: hourly(store, m, "FI", start, end, "fingrid") for m in FI_SERIES}
    d["price_FI"] = hourly(store, "da_price", "FI", start, end, "energy_charts")
    for z in NEIGHBOURS:
        d[f"price_{z}"] = hourly(store, "da_price", z, start, end, "energy_charts")
    d["hours"] = [start + timedelta(hours=k) for k in range(int((end - start).total_seconds() // 3600))]
    return d


REQUIRED = ("consumption_mw", "wind_generation_mw", "production_mw", "nuclear_generation_mw", "hydro_generation_mw",
            "chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw", "price_SE1", "price_SE3", "price_EE", "price_NO4")
BORDERS = {"se1": ("cap_fi_se1_mw", "cap_se1_fi_mw", "flow_fi_se1_mw"),
           "se3": ("cap_fi_se3_mw", "cap_se3_fi_mw", "flow_fi_se3_mw"),
           "ee": ("cap_fi_ee_mw", "cap_ee_fi_mw", "flow_fi_ee_mw")}


def border_capacity(store: Store, day: date, d: dict, border: str) -> tuple[np.ndarray, np.ndarray, str]:
    """Official day-ahead capacity where published (any non-NaN hour of the day); otherwise a proxy: the 99.5th
    percentile of measured flow in each direction over the previous 30 days (prior days only).

    Fingrid's NTC datasets for the Swedish borders stop being populated after Nordic flow-based market coupling,
    so the proxy is the normal case for SE1/SE3. Measured flow sign: + = from Finland.
    """
    out_k, in_k, flow_k = BORDERS[border]
    T = len(d["hours"])
    if not np.isnan(d[out_k]).all() and np.nanmax(d[out_k]) > 0:
        fill = lambda a: np.where(np.isnan(a), np.nanmax(a), a)  # noqa: E731
        return fill(d[out_k]), fill(d[in_k]), "official"
    start = d["hours"][0] - timedelta(days=30)
    f = hourly(store, flow_k, "FI", start, d["hours"][0], "fingrid")
    f = f[~np.isnan(f)]
    if len(f) < 24 * 7:
        return np.full(T, np.nan), np.full(T, np.nan), "missing"
    d[f"prior_flows_{border}"] = f
    return np.full(T, max(0.0, np.percentile(f, 99.5))), np.full(T, max(0.0, -np.percentile(f, 0.5))), "flow_proxy"


def reconstruct_day(store: Store, day: date, a: dict = ASSUMPTIONS) -> DayResult | None:
    return solve_prepared(prepare_day(store, day), a)


def prepare_day(store: Store, day: date) -> dict:
    """All database reads for one day (inputs + capacity history), so calibration can re-solve without I/O."""
    d = load_day(store, day)
    d["_caps"] = {b: border_capacity(store, day, d, b) for b in BORDERS}
    d["_day"] = day
    return d


def solve_prepared(d: dict, a: dict = ASSUMPTIONS) -> DayResult | None:
    day = d["_day"]
    caps = {}
    for b, (fwd, back, basis) in d["_caps"].items():
        q = a.get("cap_quantile", 0.995)
        if basis == "flow_proxy" and q != 0.995:
            f = d[f"prior_flows_{b}"]
            T0 = len(d["hours"])
            fwd, back = np.full(T0, max(0.0, np.percentile(f, 100 * q))), np.full(T0, max(0.0, -np.percentile(f, 100 * (1 - q))))
        caps[b] = (fwd, back, basis)
    for b, (fwd, back, _) in caps.items():
        d[f"capf_{b}"], d[f"capb_{b}"] = fwd, back
    ok = np.ones(len(d["hours"]), bool)
    for k in REQUIRED + tuple(f"cap{x}_{b}" for b in BORDERS for x in "fb"):
        ok &= ~np.isnan(d[k])
    if ok.sum() < 20:  # need most of the day for the hydro budget to mean anything
        return None
    sel = np.nonzero(ok)[0]
    T = len(sel)
    g = {k: np.asarray(d[k], float)[sel] for k in d if not k.startswith("_") and k != "hours" and not k.startswith("prior_")}
    for k in ("wind_generation_mw", "nuclear_generation_mw", "hydro_generation_mw", "chp_district_heat_mw",
              "chp_industry_mw", "reserve_small_mw", "production_mw"):
        g[k] = np.maximum(g[k], 0.0)  # measured series can read slightly negative when a plant is offline
    cap_basis = {b: caps[b][2] for b in BORDERS}
    must = g["chp_district_heat_mw"] + g["chp_industry_mw"] + g["reserve_small_mw"]
    other = np.maximum(g["production_mw"] - (g["nuclear_generation_mw"] + g["hydro_generation_mw"] + g["wind_generation_mw"] + must), 0)
    must_total = must + other
    hy = g["hydro_generation_mw"]
    lo_f, hi_f = a["hydro_band"]
    chp = g["chp_district_heat_mw"] + g["chp_industry_mw"]
    chp_flex = a.get("chp_flex_share", 0.0) * chp
    must_total = must_total - chp_flex
    units = [
        Unit("must_run", "FI", np.zeros(T), must_total, pmin=must_total, kind="must_run"),
        Unit("chp_flexible", "FI", np.full(T, a.get("chp_flex_mc", 60.0)), chp_flex, pmin=np.zeros(T), kind="chp"),
        Unit("wind", "FI", np.full(T, a["wind_mc"]), g["wind_generation_mw"], kind="wind"),
        Unit("nuclear", "FI", np.full(T, a["nuclear_mc"]), g["nuclear_generation_mw"], kind="nuclear"),
        Unit("hydro", "FI", np.zeros(T), np.full(T, hy.max() * hi_f), pmin=np.full(T, hy.mean() * lo_f), kind="hydro"),
    ]
    units += [Unit(n, "FI", np.full(T, mc), np.full(T, mw), kind="scarcity") for n, mw, mc in a["scarcity_blocks"]]
    flex = []
    block = a.get("neighbour_block_mw")
    for z in NEIGHBOURS:
        p = g[f"price_{z}"]
        if block is None:  # v1: infinitely deep at one price
            units.append(Unit(f"{z}_offers", z, p, np.full(T, BIG), kind="neighbour"))
            flex.append(FlexDemand(f"{z}_bids", z, p, np.full(T, BIG)))
            continue
        # v2: a stepped curve around the neighbour's price, so flows respond gradually instead of all-or-nothing
        for k, off in enumerate(a["neighbour_offsets"]):
            units.append(Unit(f"{z}_offer_{k}", z, p + off, np.full(T, block), kind="neighbour"))
            flex.append(FlexDemand(f"{z}_bid_{k}", z, p - off, np.full(T, block)))
        tail = a["neighbour_tail_offset"]
        units.append(Unit(f"{z}_offer_tail", z, p + tail, np.full(T, BIG), kind="neighbour"))
        flex.append(FlexDemand(f"{z}_bid_tail", z, p - tail, np.full(T, BIG)))
    # price-responsive Finnish demand (electric boilers, industry): served only below its bid
    share = a.get("demand_flex_share", 0.0)
    fi_load = g["consumption_mw"]
    if share > 0:
        bids = a["demand_flex_bids"]
        for k, bid in enumerate(bids):
            flex.append(FlexDemand(f"fi_flex_{k}", "FI", np.full(T, bid), fi_load * share / len(bids)))
        fi_load = fi_load * (1 - share)
    lines = [
        Line("FI-SE1", "FI", "SE1", caps["se1"][0][sel], caps["se1"][1][sel]),
        Line("FI-SE3", "FI", "SE3", caps["se3"][0][sel], caps["se3"][1][sel]),
        Line("FI-EE", "FI", "EE", caps["ee"][0][sel], caps["ee"][1][sel]),
        Line("FI-NO4", "FI", "NO4", np.full(T, a["no4_link_mw"]), np.full(T, a["no4_link_mw"])),
    ]
    zones = ["FI", *NEIGHBOURS]
    load = {"FI": fi_load, **{z: np.zeros(T) for z in NEIGHBOURS}}
    r = solve_dispatch(zones, load, units, lines, flex, spill_cost=a["spill_cost"],
                       budgets=[EnergyBudget("hydro", np.arange(T), float(hy.sum()))])
    net_imp_model = -sum(r.flows[ln.name] for ln in lines)
    meas = [g.get(f"flow_fi_{k}_mw") for k in ("se1", "se3", "ee", "no")]
    net_imp_meas = -np.nansum(np.vstack([m for m in meas if m is not None]), axis=0) if all(m is not None for m in meas) else np.full(T, np.nan)
    return DayResult(day, [d["hours"][k] for k in sel], r.prices["FI"], g["price_FI"],
                     {z: g[f"price_{z}"] for z in NEIGHBOURS}, net_imp_model, net_imp_meas,
                     abs(r.budget_values[0]) if r.budget_values else None, r.unserved["FI"], len(d["hours"]) - T,
                     cap_basis)
