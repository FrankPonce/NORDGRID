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

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ..data.store import Store, iso
from .market import EnergyBudget, FlexDemand, Line, Unit, solve_dispatch

HEL = ZoneInfo("Europe/Helsinki")
BIG = 1e5
ASSUMPTIONS = {
    "nuclear_mc": 8.0,
    "wind_mc": 0.0,
    "hydro_band": (0.6, 1.15),
    "scarcity_blocks": [
        ("condensing", 700.0, 120.0),
        ("peaking", 500.0, 250.0),
        ("demand_response", 600.0, 600.0),
    ],
    "no4_link_mw": 70.0,
    "spill_cost": 0.0,
    # v2 knobs (calibrated on 2025 only; defaults reproduce v1)
    "cap_quantile": 0.995,  # capacity proxy quantile of prior 30-day measured flows
    "neighbour_block_mw": None,  # None = infinitely deep neighbours at one price (v1); else MW per block
    "neighbour_offsets": (1.0, 3.0, 8.0, 20.0),  # EUR/MWh above (offers) / below (bids) the neighbour price
    "neighbour_tail_offset": 50.0,  # unlimited depth this far from the neighbour price
    "chp_flex_share": 0.0,  # share of CHP output that is flexible (offered at chp_flex_mc), rest must-run
    "chp_flex_mc": 60.0,
    "demand_flex_share": 0.0,  # share of load that bids (boilers, industry), split over demand_flex_bids
    "demand_flex_bids": (40.0, 90.0, 200.0),
}
# v2: calibrated on 2025 only (research/fi_calibrate.py); 2026 was locked and scored once.
CALIBRATED_V2 = {**ASSUMPTIONS, "nuclear_mc": 0.0, "cap_quantile": 0.95}

# ex-ante treatment chosen on 2025 only (research/fi_exante_calibrate.py): CHP split into must-run + flexible at
# 40 EUR/MWh, hydro budget from the 7-day mean. 2026 locked and scored once.
CALIBRATED_EXANTE_V2 = {**CALIBRATED_V2, "exante_chp": "split", "chp_flex_mc": 40.0, "exante_hydro": "mean7"}

FI_SERIES = (
    "consumption_mw",
    "wind_generation_mw",
    "production_mw",
    "nuclear_generation_mw",
    "hydro_generation_mw",
    "chp_district_heat_mw",
    "chp_industry_mw",
    "reserve_small_mw",
    "cap_fi_se1_mw",
    "cap_se1_fi_mw",
    "cap_fi_se3_mw",
    "cap_se3_fi_mw",
    "cap_fi_ee_mw",
    "cap_ee_fi_mw",
    "flow_fi_se1_mw",
    "flow_fi_se3_mw",
    "flow_fi_ee_mw",
    "flow_fi_no_mw",
)
NEIGHBOURS = ("SE1", "SE3", "EE", "NO4")


def hourly(
    store: Store,
    metric: str,
    zone: str,
    start: datetime,
    end: datetime,
    source: str | None = None,
    as_of: datetime | None = None,
) -> np.ndarray:
    """Hourly means on the UTC hour grid [start, end); NaN where any part of the hour is missing.

    With as_of, only values published at or before that instant are visible (point-in-time).
    """
    n = int((end - start).total_seconds() // 3600)
    acc, cover = np.zeros(n), np.zeros(n)
    store.ensure(metric, zone, start, end)
    q = (
        "SELECT interval_start_utc, interval_end_utc, value FROM observations o WHERE metric=? AND zone=? "
        "AND interval_start_utc >= ? AND interval_start_utc < ? AND revision = (SELECT MAX(revision) FROM observations i "
        "WHERE i.metric=o.metric AND i.zone=o.zone AND i.source_id=o.source_id AND i.interval_start_utc=o.interval_start_utc)"
    )
    params = [metric, zone, iso(start), iso(end)]
    if source:
        q += " AND source_id=?"
        params.append(source)
    if as_of is not None:
        q += " AND published_at <= ?"
        params.append(iso(as_of))
    with store.connect() as c:
        rows = c.execute(q, params).fetchall() if source else [  # several sources can hold the same hour: take one
            (r["interval_start_utc"], r["interval_end_utc"], r["value"]) for r in store.observations(metric, zone, start, end, as_of)
        ]
        for s, e, v in rows:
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
    generation_mw: dict[str, np.ndarray] = field(default_factory=dict)  # modelled FI output by source
    imports_mw: dict[str, np.ndarray] = field(default_factory=dict)  # modelled net import per border, + = into FI


def load_day(store: Store, day: date) -> dict:
    start = datetime.combine(day, time(0), HEL).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), HEL).astimezone(UTC)
    store.prefetch_day(start, end)
    d = {m: hourly(store, m, "FI", start, end, "fingrid") for m in FI_SERIES}
    d["price_FI"] = hourly(store, "da_price", "FI", start, end)
    for z in NEIGHBOURS:
        d[f"price_{z}"] = hourly(store, "da_price", z, start, end)
    d["hours"] = [start + timedelta(hours=k) for k in range(int((end - start).total_seconds() // 3600))]
    return d


REQUIRED = (
    "consumption_mw",
    "wind_generation_mw",
    "production_mw",
    "nuclear_generation_mw",
    "hydro_generation_mw",
    "chp_district_heat_mw",
    "chp_industry_mw",
    "reserve_small_mw",
    "price_SE1",
    "price_SE3",
    "price_EE",
    "price_NO4",
)
BORDERS = {
    "se1": ("cap_fi_se1_mw", "cap_se1_fi_mw", "flow_fi_se1_mw"),
    "se3": ("cap_fi_se3_mw", "cap_se3_fi_mw", "flow_fi_se3_mw"),
    "ee": ("cap_fi_ee_mw", "cap_ee_fi_mw", "flow_fi_ee_mw"),
}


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
    return (
        np.full(T, max(0.0, np.percentile(f, 99.5))),
        np.full(T, max(0.0, -np.percentile(f, 0.5))),
        "flow_proxy",
    )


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
            fwd, back = (
                np.full(T0, max(0.0, np.percentile(f, 100 * q))),
                np.full(T0, max(0.0, -np.percentile(f, 100 * (1 - q)))),
            )
        scale = d.get("_cap_scale", {}).get(b, 1.0)  # scenario multiplier, applied after calibration
        caps[b] = (fwd * scale, back * scale, basis)
    for b, (fwd, back, _) in caps.items():
        d[f"capf_{b}"], d[f"capb_{b}"] = fwd, back
    ok = np.ones(len(d["hours"]), bool)
    for k in REQUIRED + tuple(f"cap{x}_{b}" for b in BORDERS for x in "fb"):
        ok &= ~np.isnan(d[k])
    if ok.sum() < 20:  # need most of the day for the hydro budget to mean anything
        return None
    sel = np.nonzero(ok)[0]
    T = len(sel)
    g = {
        k: np.asarray(d[k], float)[sel]
        for k in d
        if not k.startswith("_") and k != "hours" and not k.startswith("prior_")
    }
    for k in (
        "wind_generation_mw",
        "nuclear_generation_mw",
        "hydro_generation_mw",
        "chp_district_heat_mw",
        "chp_industry_mw",
        "reserve_small_mw",
        "production_mw",
    ):
        g[k] = np.maximum(g[k], 0.0)  # measured series can read slightly negative when a plant is offline
    cap_basis = {b: caps[b][2] for b in BORDERS}
    must = g["chp_district_heat_mw"] + g["chp_industry_mw"] + g["reserve_small_mw"]
    other = np.maximum(
        g["production_mw"]
        - (g["nuclear_generation_mw"] + g["hydro_generation_mw"] + g["wind_generation_mw"] + must),
        0,
    )
    must_total = must + other
    hy = g["hydro_generation_mw"]
    lo_f, hi_f = a["hydro_band"]
    chp = g["chp_district_heat_mw"] + g["chp_industry_mw"]
    chp_flex = g["chp_flex_mw"] if "chp_flex_mw" in g else a.get("chp_flex_share", 0.0) * chp
    if "chp_flex_mw" not in g:  # share-based: the flexible part comes out of the measured CHP output
        must_total = must_total - chp_flex
    units = [
        Unit("must_run", "FI", np.zeros(T), must_total, pmin=must_total, kind="must_run"),
        Unit(
            "chp_flexible",
            "FI",
            np.full(T, a.get("chp_flex_mc", 60.0)),
            chp_flex,
            pmin=np.zeros(T),
            kind="chp",
        ),
        Unit("wind", "FI", np.full(T, a["wind_mc"]), g["wind_generation_mw"], kind="wind"),
        Unit("nuclear", "FI", np.full(T, a["nuclear_mc"]), g["nuclear_generation_mw"], kind="nuclear"),
        Unit(
            "hydro",
            "FI",
            np.zeros(T),
            np.full(T, max(hy.max() * hi_f, d.get("_hydro_max", 0.0) or 0.0)),
            pmin=np.full(T, hy.mean() * lo_f),
            kind="hydro",
        ),
    ]
    units += [
        Unit(n, "FI", np.full(T, mc), np.full(T, mw), kind="scarcity") for n, mw, mc in a["scarcity_blocks"]
    ]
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
    r = solve_dispatch(
        zones,
        load,
        units,
        lines,
        flex,
        spill_cost=a["spill_cost"],
        budgets=[EnergyBudget("hydro", np.arange(T), float(hy.sum()))],
    )
    net_imp_model = -sum(r.flows[ln.name] for ln in lines)
    meas = [g.get(f"flow_fi_{k}_mw") for k in ("se1", "se3", "ee", "no")]
    net_imp_meas = (
        -np.nansum(np.vstack([m for m in meas if m is not None]), axis=0)
        if all(m is not None for m in meas)
        else np.full(T, np.nan)
    )
    return DayResult(
        day,
        [d["hours"][k] for k in sel],
        r.prices["FI"],
        g["price_FI"],
        {z: g[f"price_{z}"] for z in NEIGHBOURS},
        net_imp_model,
        net_imp_meas,
        abs(r.budget_values[0]) if r.budget_values else None,
        r.unserved["FI"],
        len(d["hours"]) - T,
        cap_basis,
        {
            "nuclear": r.dispatch["nuclear"],
            "hydro": r.dispatch["hydro"],
            "wind": r.dispatch["wind"],
            # CHP, reserve and other output is must-run in this model; a flexible CHP share is split pro rata
            "chp_district_heat": g["chp_district_heat_mw"] - chp_flex_part(g, chp_flex, r.dispatch["chp_flexible"]),
            "chp_industry": g["chp_industry_mw"],
            "reserve_small": g["reserve_small_mw"],
            "other": other,
            **{n: r.dispatch[n] for n, _, _ in a["scarcity_blocks"]},
        },
        {ln.to: -r.flows[ln.name] for ln in lines},
    )


def chp_flex_part(g: dict, flex: np.ndarray, used: np.ndarray) -> np.ndarray:
    """How far modelled flexible CHP stays below (+) its available output; zero when CHP is fully must-run."""
    if "chp_flex_mw" in g:  # ex ante: must-run and flexible parts are separate inputs
        return -used
    return flex - used


# ------------------------------------------------------------------ ex-ante (forecast) stage
BRU = ZoneInfo("Europe/Brussels")
EXANTE_ORIGIN_CET = time(
    11, 15
)  # after Fingrid's 12:00 EET day-ahead forecasts, before 12:00 CET gate closure


def prepare_exante(store: Store, delivery_day: date, origin: datetime) -> dict:
    """Inputs for a CET delivery day using ONLY information published at or before `origin`.

    demand / wind / solar: Fingrid once-a-day day-ahead forecasts (published 12:00 EET on D-1)
    nuclear:              last complete measured hour before origin, held flat
    CHP + reserve/small:  same hours of the last complete Helsinki day before origin
    hydro budget/band:    that same previous day's hydro energy and range
    neighbour prices:     each neighbour's price at the same CET clock time on the day of the origin (persistence;
                          tomorrow's neighbour prices come from the same auction and are unknown)
    capacities:           proxy from the 30 days of measured flows before origin
    """
    start = datetime.combine(delivery_day, time(0), BRU).astimezone(UTC)
    end = datetime.combine(delivery_day + timedelta(days=1), time(0), BRU).astimezone(UTC)
    hours = [start + timedelta(hours=k) for k in range(int((end - start).total_seconds() // 3600))]
    T = len(hours)
    d: dict = {"hours": hours, "_day": delivery_day, "_origin": origin}
    d["consumption_mw"] = hourly(store, "consumption_forecast_da_mw", "FI", start, end, "fingrid", origin)
    d["wind_generation_mw"] = hourly(store, "wind_forecast_da_mw", "FI", start, end, "fingrid", origin)
    solar = hourly(store, "solar_forecast_da_mw", "FI", start, end, "fingrid", origin)
    # Fingrid's day-ahead forecasts cover the Helsinki day, which starts one hour before the CET delivery day: the CET
    # day's last hour (00-01 Helsinki on D+2) is not yet published at origin. Hold the nearest published hour.
    for key in ("consumption_mw", "wind_generation_mw"):
        d[key] = _hold_nearest(d[key])
    solar = _hold_nearest(solar)
    # nuclear: last complete measured hour visible at origin
    nuc = hourly(
        store, "nuclear_generation_mw", "FI", origin - timedelta(hours=12), origin, "fingrid", origin
    )
    nuc = nuc[~np.isnan(nuc)]
    d["nuclear_generation_mw"] = np.full(T, nuc[-1] if len(nuc) else np.nan)
    # previous complete Helsinki day before the origin
    o_local = origin.astimezone(HEL)
    prev = o_local.date() - timedelta(days=1)
    p0 = datetime.combine(prev, time(0), HEL).astimezone(UTC)
    p1 = datetime.combine(prev + timedelta(days=1), time(0), HEL).astimezone(UTC)

    def same_hours(metric: str) -> np.ndarray:
        """Map each target hour to the same Helsinki clock hour of the previous day."""
        src = hourly(store, metric, "FI", p0, p1, "fingrid", origin)
        out = np.full(T, np.nan)
        for k, h in enumerate(hours):
            idx = h.astimezone(HEL).hour
            if 0 <= idx < len(src):
                out[k] = src[min(idx, len(src) - 1)]
        return out

    d["reserve_small_mw"] = same_hours("reserve_small_mw") + np.nan_to_num(
        solar
    )  # solar forecast joins the must-run block
    # Alternative input treatments are all prepared here; materialise() picks one per the assumptions (calibrated on 2025).
    # (a) persistence: CHP and hydro as on the previous Helsinki day
    d["_chp_dh_prev"], d["_chp_ind_prev"] = same_hours("chp_district_heat_mw"), same_hours("chp_industry_mw")
    hy_prev = hourly(store, "hydro_generation_mw", "FI", p0, p1, "fingrid", origin)
    hy_prev = hy_prev[~np.isnan(hy_prev)]
    d["_hydro_prev"] = (
        np.full(T, np.nan)
        if len(hy_prev) < 20
        else np.interp(np.arange(T), np.linspace(0, T - 1, len(hy_prev)), hy_prev)
    )
    # (b) CHP is price-responsive (district heat switches to heat pumps / e-boilers when power is cheap): must-run = 10th
    #     percentile of the same Helsinki hour over the previous 14 days, flexible up to the 90th (offered at chp_flex_mc)
    h0 = datetime.combine(prev - timedelta(days=13), time(0), HEL).astimezone(UTC)
    chp14 = hourly(store, "chp_district_heat_mw", "FI", h0, p1, "fingrid", origin) + hourly(
        store, "chp_industry_mw", "FI", h0, p1, "fingrid", origin
    )
    local_hours = np.array([(h0 + timedelta(hours=k)).astimezone(HEL).hour for k in range(len(chp14))])
    for qname, q in (("lo", 10), ("hi", 90)):
        prof = np.full(24, np.nan)
        for hh in range(24):
            v = chp14[local_hours == hh]
            v = v[~np.isnan(v)]
            if len(v) >= 7:
                prof[hh] = np.percentile(v, q)
        d[f"_chp_{qname}"] = np.array([prof[h.astimezone(HEL).hour] for h in hours])
    #     hydro budget from the previous 7 days
    hy7 = hourly(store, "hydro_generation_mw", "FI", p1 - timedelta(days=7), p1, "fingrid", origin)
    hy7 = hy7[~np.isnan(hy7)]
    d["_hydro_mean7"] = np.full(T, np.nan) if len(hy7) < 24 * 5 else np.full(T, float(np.mean(hy7)))
    d["_hydro_p95"] = float(np.percentile(hy7, 95)) if len(hy7) else np.nan
    # neighbour prices: same CET clock time on the origin's delivery day (published 13:00 CET the day before)
    today = origin.astimezone(BRU).date()
    t0 = datetime.combine(today, time(0), BRU).astimezone(UTC)
    t1 = datetime.combine(today + timedelta(days=1), time(0), BRU).astimezone(UTC)
    for z in NEIGHBOURS:
        src = hourly(store, "da_price", z, t0, t1, None, origin)
        out = np.full(T, np.nan)
        for k, h in enumerate(hours):
            hh = h.astimezone(BRU).hour
            out[k] = src[min(hh, len(src) - 1)] if len(src) else np.nan
        d[f"price_{z}"] = out
    d["price_FI"] = np.full(T, np.nan)  # unknown at origin; scored later by the evaluation engine
    caps = {}
    for b, (_, _, flow_k) in BORDERS.items():
        f = hourly(store, flow_k, "FI", origin - timedelta(days=30), origin, "fingrid", origin)
        f = f[~np.isnan(f)]
        d[f"prior_flows_{b}"] = f
        caps[b] = (
            (
                np.full(T, max(0.0, np.percentile(f, 99.5))),
                np.full(T, max(0.0, -np.percentile(f, 0.5))),
                "flow_proxy",
            )
            if len(f) >= 24 * 7
            else (np.full(T, np.nan), np.full(T, np.nan), "missing")
        )
    d["_caps"] = caps
    return d


def materialise(d: dict, a: dict) -> dict:
    """Pick the ex-ante input treatment named in the assumptions (exante_chp: persist|split, exante_hydro: prev|mean7)."""
    d = dict(d)
    if a.get("exante_chp", "persist") == "split":
        d["chp_district_heat_mw"], d["chp_industry_mw"] = d["_chp_lo"], np.zeros(len(d["hours"]))
        d["chp_flex_mw"] = np.maximum(d["_chp_hi"] - d["_chp_lo"], 0)
    else:
        d["chp_district_heat_mw"], d["chp_industry_mw"] = d["_chp_dh_prev"], d["_chp_ind_prev"]
        d.pop("chp_flex_mw", None)
    if a.get("exante_hydro", "prev") == "mean7":
        d["hydro_generation_mw"], d["_hydro_max"] = d["_hydro_mean7"], d["_hydro_p95"]
    else:
        d["hydro_generation_mw"] = d["_hydro_prev"]
        d.pop("_hydro_max", None)
    # production = sum of the parts (no residual "other" ex ante)
    d["production_mw"] = (
        d["nuclear_generation_mw"]
        + d["hydro_generation_mw"]
        + d["wind_generation_mw"]
        + d["chp_district_heat_mw"]
        + d["chp_industry_mw"]
        + d["reserve_small_mw"]
    )
    return d


def _hold_nearest(a: np.ndarray, max_gap: int = 2) -> np.ndarray:
    """Fill at most `max_gap` missing hours at the edges with the nearest published value (never interior gaps)."""
    a = a.copy()
    ok = np.nonzero(~np.isnan(a))[0]
    if len(ok) == 0:
        return a
    first, last = ok[0], ok[-1]
    if first <= max_gap:
        a[:first] = a[first]
    if len(a) - 1 - last <= max_gap:
        a[last + 1 :] = a[last]
    return a


def forecast_day(
    store: Store, delivery_day: date, origin: datetime, a: dict | None = None
) -> tuple[list[datetime], np.ndarray] | None:
    """Ex-ante FI hourly price forecast for a CET delivery day. Returns (hour starts, EUR/MWh) or None if inputs missing."""
    a = a or CALIBRATED_V2
    d = materialise(prepare_exante(store, delivery_day, origin), a)
    r = solve_prepared(d, a)
    if r is None or r.skipped_hours:
        return None
    return r.hours_utc, r.price_model
