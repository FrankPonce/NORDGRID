"""Household services (PR-01/02/03/06/08): validate, optimise, backtest, invest, explain.

Every function returns the canonical envelope. Identical code paths serve REST,
MCP and the web UI, so their numbers are identical by construction (tested).
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from zoneinfo import ZoneInfo

import numpy as np
from pydantic import ValidationError

from ..data.store import iso, parse_iso, utcnow
from ..domain import flex
from ..domain.evaluate import PolicyResult, evaluate
from ..domain.models import Battery, HouseholdProfile
from ..domain.optimiser import InfeasibleError
from ..domain.policies import POLICIES, POLICY_LABELS, SHIFT_ONLY, run_policy
from ..domain.problem import Problem
from ..domain.synthetic import SYNTHETIC_CLEARNESS, load_profile_kw, solar_profile_kw
from . import scenario as scenario_link
from .common import NordgridError, can_see, envelope, get_store, new_id, owner, source_refs

HEL = ZoneInfo("Europe/Helsinki")
MAX_HORIZON_H = 48
MAX_BACKTEST_DAYS = 31
MAX_INVEST_OPTIONS = 4
UNITS = {
    "power": "kW (interval average, AC)",
    "energy": "kWh",
    "money": "EUR (incl. VAT where applicable)",
    "price_eur_mwh": "EUR/MWh (wholesale, excl. VAT)",
    "buy_sell": "EUR/kWh",
}
OBJECTIVES = ("min_cost", "min_carbon", "balanced")
FLEX_ASSUMPTIONS = [
    "Movable loads run once every day inside their window; a window that crosses midnight is split over one "
    "typical day. 'Usual' times are assumptions you can change.",
]
CO2_ASSUMPTIONS = [
    "Emissions = grid import x Fingrid's estimate of the average intensity of electricity consumed in Finland "
    "(direct combustion only). Average is not marginal: moving a load may displace a different plant.",
    "Exported solar earns no emission credit.",
]
BASE_ASSUMPTIONS = [
    "Household load and solar are SYNTHETIC unless a CSV series is supplied; results are simulations, not measured savings.",
    "Optimiser has perfect foresight of the synthetic load and published day-ahead prices within the horizon "
    "(upper bound for load uncertainty).",
    "Terminal rule for every policy: stored energy below the initial level is charged at the horizon mean buy price.",
    "Battery wear is charged per discharged kWh; replacement cost is not added again (no double counting).",
    "Default tariff components are illustrative, not a quote from any retailer or distribution company.",
    f"Synthetic solar uses clear-sky geometry x {SYNTHETIC_CLEARNESS} clearness factor; not a site yield estimate.",
]


# ---------------------------------------------------------------- validation
def _validate(profile: dict | HouseholdProfile) -> HouseholdProfile:
    if isinstance(profile, HouseholdProfile):
        return profile
    try:
        return HouseholdProfile.model_validate(profile or {})
    except ValidationError as e:
        raise NordgridError(
            "INVALID_INPUT",
            "Profile failed validation",
            {"errors": json.loads(e.json(include_url=False))},
            "Correct the listed fields; units are given in each field description.",
        ) from e


def validate_profile(profile: dict) -> dict:
    p = _validate(profile)
    warnings = []
    if p.synthetic:
        warnings.append("Profile uses synthetic defaults and is labelled synthetic on every surface.")
    if p.battery and p.battery.max_charge_kw > p.grid.import_limit_kw:
        warnings.append("Battery charge power exceeds the grid import limit; charging will be capped.")
    if p.battery and p.battery.round_trip_efficiency < 0.8:
        warnings.append("Round-trip efficiency below 80% makes arbitrage rarely profitable.")
    if p.consumption.source == "csv" and not p.consumption.csv_series_id:
        raise NordgridError(
            "INVALID_INPUT",
            "consumption.source='csv' requires csv_series_id",
            hint="Upload the CSV with home.import_consumption_csv first.",
        )
    return envelope(
        {"valid": True, "profile": p.model_dump()},
        units=UNITS,
        warnings=warnings,
        data_status="synthetic" if p.synthetic else "user_supplied",
    )


def import_consumption_csv(text: str) -> dict:
    """Parse 'timestamp,kwh' rows (ISO 8601 with offset; interval energy). Returns a series id."""
    if len(text) > 5_000_000:
        raise NordgridError("INVALID_INPUT", "CSV larger than 5 MB")
    rows = []
    reader = csv.reader(io.StringIO(text.strip()))
    for i, rec in enumerate(reader):
        if not rec or (i == 0 and not rec[0][:1].isdigit()):
            continue
        if len(rec) < 2:
            raise NordgridError("INVALID_INPUT", f"Row {i + 1}: expected 'timestamp,kwh'")
        try:
            ts = datetime.fromisoformat(rec[0].strip().replace("Z", "+00:00"))
            kwh = float(rec[1])
        except ValueError as e:
            raise NordgridError("INVALID_INPUT", f"Row {i + 1}: {e}") from e
        if ts.tzinfo is None:
            raise NordgridError(
                "INVALID_INPUT", f"Row {i + 1}: timestamp needs a UTC offset (DST is ambiguous)"
            )
        if kwh < 0 or kwh > 100:
            raise NordgridError("INVALID_INPUT", f"Row {i + 1}: kWh {kwh} outside [0, 100] per interval")
        rows.append((ts.astimezone(UTC), kwh))
    if len(rows) < 24:
        raise NordgridError("INVALID_INPUT", "Need at least 24 intervals")
    rows.sort()
    steps = {(b[0] - a[0]).total_seconds() for a, b in zip(rows, rows[1:], strict=False)}
    step = min(steps)
    if step not in (900.0, 3600.0):
        raise NordgridError("INVALID_INPUT", f"Interval must be 15 or 60 minutes, found {step / 60:.0f} min")
    if len({r[0] for r in rows}) != len(rows):
        raise NordgridError("INVALID_INPUT", "Duplicate timestamps")
    gaps = sum(1 for a, b in zip(rows, rows[1:], strict=False) if (b[0] - a[0]).total_seconds() > step)
    sid = new_id("csv")
    store = get_store()
    with store.connect() as c:
        c.execute(
            "INSERT INTO runs (run_id, scenario_id, scenario_revision, kind, request_json, result_json, created_at, owner)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                sid,
                None,
                None,
                "csv_series",
                "{}",
                json.dumps({"step_s": step, "rows": [[iso(t), v] for t, v in rows]}),
                iso(utcnow()),
                owner(),
            ),
        )
    return envelope(
        {
            "csv_series_id": sid,
            "intervals": len(rows),
            "step_minutes": step / 60,
            "gaps": gaps,
            "start_utc": iso(rows[0][0]),
            "end_utc": iso(rows[-1][0] + timedelta(seconds=step)),
            "total_kwh": round(sum(v for _, v in rows), 3),
        },
        units={"total_kwh": "kWh"},
        data_status="user_supplied",
        warnings=[f"{gaps} gaps found; days with gaps cannot be simulated."] if gaps else [],
    )


def _csv_load(series_id: str, starts: list[datetime], dt_h: float) -> np.ndarray:
    with get_store().connect() as c:
        r = c.execute(
            "SELECT result_json, owner FROM runs WHERE run_id=? AND kind='csv_series'", (series_id,)
        ).fetchone()
    if not r or not can_see(r["owner"]):
        raise NordgridError("NOT_FOUND", f"CSV series {series_id} not found")
    d = json.loads(r["result_json"])
    step_h = d["step_s"] / 3600
    lookup = {parse_iso(t): v for t, v in d["rows"]}
    out = np.empty(len(starts))
    for i, s in enumerate(starts):
        if step_h <= dt_h + 1e-9:  # aggregate finer CSV into the grid
            k = round(dt_h / step_h)
            vals = [lookup.get(s + timedelta(hours=step_h * j)) for j in range(k)]
            if any(v is None for v in vals):
                raise NordgridError("UNAVAILABLE", f"CSV has no data for {iso(s)}")
            out[i] = sum(vals) / dt_h
        else:  # split coarser CSV evenly (documented assumption)
            anchor = s - timedelta(seconds=(s.timestamp() % (step_h * 3600)))
            v = lookup.get(anchor)
            if v is None:
                raise NordgridError("UNAVAILABLE", f"CSV has no data for {iso(s)}")
            out[i] = v / step_h
    return out


# ---------------------------------------------------------------- problem build
def _day_bounds(day: date, hours: int) -> tuple[datetime, datetime]:
    start = datetime.combine(day, dtime(0), HEL).astimezone(UTC)
    if hours % 24 == 0:  # whole local days (23/25 h on DST changes)
        end = datetime.combine(day + timedelta(days=hours // 24), dtime(0), HEL).astimezone(UTC)
    else:
        end = start + timedelta(hours=hours)
    return start, end


def build_problem(
    p: HouseholdProfile,
    start: datetime,
    end: datetime,
    as_of: datetime | None = None,
    e0_kwh: float | None = None,
    extra_prices: list[dict] | None = None,
) -> tuple[Problem, list[str]]:
    """extra_prices: committed forecasts for intervals without a published price (Forecast mode only)."""
    store = get_store()
    rows = store.observations("da_price", "FI", start, end, as_of=as_of)
    if extra_prices:
        have = {r["interval_start_utc"] for r in rows}
        rows = sorted(
            [*rows, *(x for x in extra_prices if x["interval_start_utc"] not in have)],
            key=lambda r: r["interval_start_utc"],
        )
    if not rows:
        raise NordgridError(
            "UNAVAILABLE",
            f"No published FI day-ahead prices between {iso(start)} and {iso(end)}",
            {"coverage": store.coverage("da_price", "FI")},
            "Pick a date inside the archived coverage, or wait for the next auction publication "
            "(~13:00 CET).",
        )
    st = [parse_iso(r["interval_start_utc"]) for r in rows]
    en = [parse_iso(r["interval_end_utc"]) for r in rows]
    step = min(b - a for a, b in zip(st, en, strict=True))
    grid, t = [], start
    while t < end:
        grid.append(t)
        t += step
    price = np.full(len(grid), np.nan)
    j = 0
    for i, g in enumerate(grid):
        while j < len(st) and en[j] <= g:
            j += 1
        if j < len(st) and st[j] <= g < en[j]:
            price[i] = rows[j]["value"]
    if np.isnan(price).any():
        missing = [iso(grid[i]) for i in np.nonzero(np.isnan(price))[0][:8]]
        raise NordgridError(
            "STALE_DATA",
            "Published prices are missing for part of the horizon; nothing was imputed",
            {"missing_interval_starts": missing},
            "Shorten the horizon to the published period or choose another date.",
        )
    dt_h = step.total_seconds() / 3600
    if p.consumption.source == "csv":
        load = _csv_load(p.consumption.csv_series_id, grid, dt_h)
    else:
        load = load_profile_kw(grid, dt_h, p.consumption)
    pv = solar_profile_kw(grid, dt_h, p.solar, p.location)
    try:
        movable = flex.jobs(p.flexible_loads, grid, dt_h)
    except ValueError as e:
        raise NordgridError(
            "INVALID_INPUT", str(e), hint="Widen the window, or lower the energy or running time."
        ) from e
    prob = Problem(grid, dt_h, load, pv, price, p.battery, p.grid, p.tariff, e0_kwh=e0_kwh, flex=movable)
    return prob, sorted({r["source_id"] for r in rows})


def grid_co2(starts: list[datetime]) -> np.ndarray | None:
    """Fingrid's hourly gCO2/kWh of consumed electricity on this grid, or None if any hour is missing."""
    from ..domain.fi_market import hourly

    a = starts[0].replace(minute=0, second=0, microsecond=0)
    b = starts[-1].replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    v = hourly(get_store(), "co2_consumed_g_per_kwh", "FI", a, b, "fingrid")
    if np.isnan(v).any():
        return None
    return np.array([v[int((t - a).total_seconds() // 3600)] for t in starts])


def _policy_summary(r: PolicyResult) -> dict:
    return {
        "label": POLICY_LABELS[r.policy],
        "feasible": r.feasible,
        "cost_eur": round(r.ledger.total_eur, 4),
        "ledger": r.ledger.as_dict(),
        "kpis": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.kpis.items()},
        "violations": [v.as_dict() for v in r.violations],
        "solver_status": r.schedule.solver_status,
        "mip_gap": r.schedule.mip_gap,
        "solve_seconds": r.schedule.solve_seconds,
    }


def run_all_policies(prob: Problem, policies=POLICIES) -> dict[str, PolicyResult]:
    out = {}
    if prob.flex and "no_battery" in policies and "optimised" in policies:
        policies = (*policies, SHIFT_ONLY)
    for pol in policies:
        if pol not in ("no_battery", SHIFT_ONLY) and not prob.has_battery:
            continue
        try:
            sched = run_policy(prob, pol)
        except InfeasibleError as e:
            raise NordgridError(
                "INFEASIBLE",
                str(e),
                e.details,
                "Increase the grid connection limit or battery power, or reduce the load.",
            ) from e
        res = evaluate(prob, sched)
        if not res.feasible:  # never return an unsafe schedule
            raise NordgridError(
                "INFEASIBLE",
                f"Policy {pol} produced a schedule violating physical constraints",
                {"violations": [v.as_dict() for v in res.violations[:10]]},
            )
        out[pol] = res
    return out


def _save_run(kind: str, request: dict, result: dict, scenario: tuple[str, int] | None = None) -> str:
    rid = new_id("run")
    with get_store().connect() as c:
        c.execute(
            "INSERT INTO runs (run_id, scenario_id, scenario_revision, kind, request_json, result_json, created_at, owner)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                rid,
                scenario[0] if scenario else None,
                scenario[1] if scenario else None,
                kind,
                json.dumps(request, default=str),
                json.dumps(result, default=str),
                iso(utcnow()),
                owner(),
            ),
        )
    return rid


def get_run(run_id: str) -> dict:
    with get_store().connect() as c:
        r = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
    if not r or not can_see(r["owner"]):  # foreign runs are reported as missing
        raise NordgridError("NOT_FOUND", f"Run {run_id} not found")
    return json.loads(r["result_json"])


# ---------------------------------------------------------------- optimise
def optimise(
    profile: dict | HouseholdProfile,
    day: str,
    horizon_hours: int = 24,
    reserve_kwh: float | None = None,
    objective: str = "min_cost",
    dry_run: bool = True,
    scenario: tuple[str, int] | None = None,
    carbon_eur_per_kg: float = 0.1,
    price_basis: str = "published",
    market_scenario: dict | None = None,
) -> dict:
    if objective not in OBJECTIVES:
        raise NordgridError("INVALID_INPUT", f"objective must be one of {OBJECTIVES}", {"objective": objective})
    if not 0 <= carbon_eur_per_kg <= 10:
        raise NordgridError("INVALID_INPUT", "carbon_eur_per_kg must be within 0..10")
    if price_basis not in ("published", "forecast"):
        raise NordgridError("INVALID_INPUT", "price_basis must be 'published' or 'forecast'")
    if not 1 <= horizon_hours <= MAX_HORIZON_H:
        raise NordgridError("INVALID_INPUT", f"horizon_hours must be within 1..{MAX_HORIZON_H}")
    if market_scenario is not None:
        if price_basis != "published":
            raise NordgridError("INVALID_INPUT", "A market scenario needs a past day with published prices")
        if objective != "min_cost":
            raise NordgridError(
                "INVALID_INPUT",
                "Emissions cannot be planned under a market scenario: only the real day's carbon intensity is known",
                hint="Use objective 'min_cost'.",
            )
    p = _validate(profile)
    if reserve_kwh is not None:
        if p.battery is None:
            raise NordgridError("INVALID_INPUT", "reserve_kwh given but the profile has no battery")
        try:
            p = p.model_copy(
                update={
                    "battery": Battery.model_validate({**p.battery.model_dump(), "reserve_kwh": reserve_kwh})
                }
            )
        except ValidationError as e:
            raise NordgridError(
                "INVALID_INPUT", "reserve_kwh invalid", {"errors": json.loads(e.json(include_url=False))}
            ) from e
    try:
        d = date.fromisoformat(day)
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (local Europe/Helsinki date)") from e
    start, end = _day_bounds(d, horizon_hours)
    issued = None
    if price_basis == "forecast":
        extra, issued = _forecast_prices(start, end)
        prob, src_ids = build_problem(p, start, end, extra_prices=extra)
        issued = issued if "forecast" in src_ids else None  # everything was published after all
    else:
        prob, src_ids = build_problem(p, start, end)
    m = prob0 = None
    if market_scenario is not None:
        m = scenario_link.price_change(d, market_scenario)
        prob0, prob = prob, scenario_link.apply(prob, m["change"])
    else:
        prob.co2_g_per_kwh = grid_co2(prob.starts_utc)
    if objective != "min_cost":
        if prob.co2_g_per_kwh is None:
            raise NordgridError(
                "UNAVAILABLE",
                "No measured carbon intensity for part of this day, so emissions cannot be minimised",
                hint="Use objective 'min_cost' or pick an earlier day.",
            )
        prob.objective, prob.carbon_eur_per_kg = objective, carbon_eur_per_kg
    results = run_all_policies(prob)
    opt = results.get("optimised") or results.get(SHIFT_ONLY)
    base = results["no_battery"]
    best = opt or base
    s = best.schedule
    buy, sell = prob.buy, prob.sell
    moved = s.flex_kw or [np.zeros(prob.n) for _ in prob.flex]
    total_load = prob.load_kw + sum(moved, np.zeros(prob.n))
    intervals = []
    for i, t in enumerate(prob.starts_utc):
        intervals.append(
            {
                "index": i,
                "start_utc": iso(t),
                "end_utc": iso(t + timedelta(hours=prob.dt_h)),
                "price_eur_mwh": round(float(prob.spot_eur_mwh[i]), 4),
                "buy_eur_kwh": round(float(buy[i]), 6),
                "sell_eur_kwh": round(float(sell[i]), 6),
                "load_kw": round(float(total_load[i]), 5),
                "pv_available_kw": round(float(prob.pv_kw[i]), 5),
                "pv_used_kw": round(float(s.pv_used_kw[i]), 5),
                "import_kw": round(float(s.import_kw[i]), 5),
                "export_kw": round(float(s.export_kw[i]), 5),
                "charge_kw": round(float(s.charge_kw[i]), 5),
                "discharge_kw": round(float(s.discharge_kw[i]), 5),
                "soc_start_kwh": round(float(s.soc_kwh[i]), 5),
                "soc_end_kwh": round(float(s.soc_kwh[i + 1]), 5),
                "cost_eur": round(float(prob.dt_h * (buy[i] * s.import_kw[i] - sell[i] * s.export_kw[i])), 6),
            }
        )
    series = {
        pol: {
            k: [round(float(x), 5) for x in getattr(r.schedule, k)]
            for k in ("import_kw", "export_kw", "charge_kw", "discharge_kw", "soc_kwh")
        }
        for pol, r in results.items()
    }
    savings = base.ledger.total_eur - best.ledger.total_eur
    payload = {
        "feasible": True,
        "mode": "forecast" if issued else "simulate",
        **scenario_link.simulation_id(
            "household", [p.model_dump(exclude={"label", "profile_id"}), objective, carbon_eur_per_kg, horizon_hours],
            [prob], m and m["scenario_id"],
        ),
        "market_scenario": m and scenario_link.describe(m, _baseline(prob0)),
        "price_basis": price_basis,
        "price_forecast": issued,
        "objective": objective,
        "flexible_loads": _flex_plan(p, prob, s.flex_kw),
        "co2": _co2_summary(prob, base, best),
        "day_local": d.isoformat(),
        "horizon_hours": horizon_hours,
        "interval_minutes": round(prob.dt_h * 60),
        "schedule_policy": best.policy,
        "cost_eur": round(best.ledger.total_eur, 4),
        "baseline_policy": "no_battery",
        "baseline_cost_eur": round(base.ledger.total_eur, 4),
        "savings_eur": round(savings, 4),
        "savings_are": "simulated",
        "policies": {pol: _policy_summary(r) for pol, r in results.items()},
        "intervals": intervals,
        "series": series,
        "binding_constraints": s.binding,
        "profile": p.model_dump(),
        "dry_run": dry_run,
        "price_source_ids": sorted(set(src_ids) - {"forecast"}),  # licence check for anything that republishes these prices
    }
    if savings < 0:
        payload["note"] = "The battery does not save money in this horizon after losses and wear."
    payload["run_id"] = _save_run(
        "optimise",
        {"day": day, "horizon_hours": horizon_hours, "profile": p.model_dump(), "market_scenario": market_scenario},
        payload,
        scenario,
    )
    store = get_store()
    from .market import price_freshness

    return envelope(
        payload,
        as_of=iso(utcnow()),
        units=UNITS,
        sources=source_refs(store, src_ids + ["synthetic"] + (["fingrid"] if payload["co2"] else [])),
        assumptions=BASE_ASSUMPTIONS
        + (FLEX_ASSUMPTIONS if p.flexible_loads else [])
        + (CO2_ASSUMPTIONS if payload["co2"] else [])
        + (
            [f"Prices from {issued['first_hour_utc']} are FORECASTS by {issued['model']}, not published prices."]
            if issued
            else []
        )
        + (scenario_link.ASSUMPTIONS if m else []),
        freshness=price_freshness(),
        data_status="synthetic_load+scenario_prices"
        if m
        else "synthetic_load+forecast_prices"
        if issued
        else "synthetic_load+published_prices",
        warnings=(["Synthetic household profile."] if p.synthetic else [])
        + (["This plan uses forecast prices; the bill will differ."] if issued else []),
    )


def _baseline(prob: Problem) -> dict:
    """The same home on the same day with nothing changed in the market: what a scenario result is compared with."""
    r = run_all_policies(prob)
    base = r["no_battery"]
    best = r.get("optimised") or r.get(SHIFT_ONLY) or base
    s = best.schedule
    return {
        "cost_eur": round(best.ledger.total_eur, 4),
        "baseline_cost_eur": round(base.ledger.total_eur, 4),
        "savings_eur": round(base.ledger.total_eur - best.ledger.total_eur, 4),
        "price_eur_mwh": [round(float(x), 4) for x in prob.spot_eur_mwh],
        "charge_kw": [round(float(x), 5) for x in s.charge_kw],
        "discharge_kw": [round(float(x), 5) for x in s.discharge_kw],
    }


def _flex_plan(p: HouseholdProfile, prob: Problem, planned: list[np.ndarray]) -> list[dict]:
    """When each movable load runs with and without planning, and what each choice costs at grid prices."""
    labels = {f.id: f.label for f in p.flexible_loads}
    out = []
    for j, kw in zip(prob.flex, planned, strict=False):

        def run(a: np.ndarray) -> dict:
            on = np.nonzero(a > 1e-6)[0]
            return {
                "start_utc": iso(prob.starts_utc[on[0]]),
                "end_utc": iso(prob.starts_utc[on[-1]] + timedelta(hours=prob.dt_h)),
                "grid_cost_eur": round(float(np.sum(a * prob.buy) * prob.dt_h), 4),
            }

        out.append(
            {
                "id": j.load_id,
                "label": labels[j.load_id],
                "energy_kwh": j.energy_kwh,
                "usual": run(j.default_kw),
                "planned": run(kw),
                "planned_kw": [round(float(x), 4) for x in kw],
            }
        )
    return out


def _co2_summary(prob: Problem, base: PolicyResult, best: PolicyResult) -> dict | None:
    if prob.co2_g_per_kwh is None:
        return None
    a, b = base.kpis["co2_kg"], best.kpis["co2_kg"]
    return {
        "baseline_kg": round(a, 4),
        "planned_kg": round(b, 4),
        "change_kg": round(b - a, 4),
        "mean_intensity_g_per_kwh": round(float(np.mean(prob.co2_g_per_kwh)), 2),
        "basis": "average intensity of Finnish consumption (Fingrid 265); not marginal emissions",
    }


def _forecast_prices(start: datetime, end: datetime) -> tuple[list[dict], dict]:
    """Committed day-ahead forecasts for this window. Prefers the model with the best live record, else the
    fundamental model, which had the lowest error on its locked test year."""
    from ..eval import engine

    with get_store().connect() as c:
        rows = c.execute(
            "SELECT model, origin_utc, target_start_utc, target_end_utc, value FROM predictions WHERE benchmark=? "
            "AND track='prospective' AND target_start_utc>=? AND target_start_utc<? ORDER BY target_start_utc",
            (engine.B01, iso(start), iso(end)),
        ).fetchall()
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["model"], []).append(r)
    if not by:
        raise NordgridError(
            "UNAVAILABLE",
            "No price forecast has been stored for this day",
            hint="Forecasts are stored on the morning before delivery; published prices arrive about 14:00 Helsinki.",
        )
    pick = next((m for m in ("fundamental_v2", "mean_7d", "naive_1d") if m in by), sorted(by)[0])
    sel = by[pick]
    return (
        [
            {
                "interval_start_utc": r["target_start_utc"],
                "interval_end_utc": r["target_end_utc"],
                "value": r["value"],
                "source_id": "forecast",
            }
            for r in sel
        ],
        {"model": pick, "origin_utc": sel[0]["origin_utc"], "first_hour_utc": sel[0]["target_start_utc"]},
    )


PARETO_WEIGHTS = (0.0, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0)


def cost_carbon_frontier(profile: dict | HouseholdProfile, day: str) -> dict:
    """What each kilogram of avoided CO2 costs this household on one day (research E4)."""
    p = _validate(profile)
    try:
        d = date.fromisoformat(day)
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (local Europe/Helsinki date)") from e
    prob, src_ids = build_problem(p, *_day_bounds(d, 24))
    prob.co2_g_per_kwh = grid_co2(prob.starts_utc)
    if prob.co2_g_per_kwh is None:
        raise NordgridError("UNAVAILABLE", "No measured carbon intensity for part of this day")
    if not prob.has_battery and not prob.flex:
        raise NordgridError("INVALID_INPUT", "The home has nothing to schedule: add a battery or a movable load")
    pol = "optimised" if prob.has_battery else SHIFT_ONLY
    base = run_all_policies(prob, ("no_battery",))["no_battery"]
    points = []
    for w in (*PARETO_WEIGHTS, None):
        q = replace(
            prob,
            objective="min_carbon" if w is None else "balanced" if w else "min_cost",
            carbon_eur_per_kg=w or 0.0,
        )
        r = run_all_policies(q, (pol,))[pol]
        points.append(
            {
                "carbon_weight_eur_per_kg": w,
                "label": "Lowest emissions" if w is None else "Lowest cost" if not w else f"{w:g} EUR/kg",
                "cost_eur": round(r.ledger.total_eur, 4),
                "co2_kg": round(r.kpis["co2_kg"], 4),
                "battery_losses_kwh": round(r.kpis["battery_losses_kwh"], 4),
            }
        )
    return envelope(
        {
            "day": d.isoformat(),
            "unplanned": {"cost_eur": round(base.ledger.total_eur, 4), "co2_kg": round(base.kpis["co2_kg"], 4)},
            "points": points,
            "mean_intensity_g_per_kwh": round(float(np.mean(prob.co2_g_per_kwh)), 2),
            "costs_are": "simulated",
        },
        units={"cost": "EUR/day", "co2": "kg/day", "weight": "EUR per kg CO2"},
        sources=source_refs(get_store(), sorted({*src_ids, "fingrid", "synthetic"})),
        assumptions=BASE_ASSUMPTIONS + CO2_ASSUMPTIONS,
        data_status="synthetic_load+published_prices",
    )


# ---------------------------------------------------------------- backtest
class JobCancelled(Exception):
    pass


def _rolling(
    p: HouseholdProfile,
    days: list[date],
    policies=POLICIES,
    carry_soc: bool = True,
    tick: Callable[[], None] | None = None,
) -> dict:
    totals: dict[str, dict] = {}
    per_day = []
    soc = {pol: None for pol in policies}
    src_ids: set[str] = set()
    for d in days:
        if tick:
            tick()  # progress + cancellation checkpoint (raises JobCancelled)
        start, end = _day_bounds(d, 24)
        prob0, sids = build_problem(p, start, end)
        src_ids |= set(sids)
        row = {"day": d.isoformat()}
        for pol in policies:
            if pol != "no_battery" and not prob0.has_battery:
                continue
            prob = replace(prob0, e0_kwh=soc[pol] if carry_soc else None)
            r = run_all_policies(prob, (pol,))[pol]
            if carry_soc and prob.has_battery:
                soc[pol] = float(r.schedule.soc_kwh[-1])
            t = totals.setdefault(
                pol,
                {
                    "cost_eur": 0.0,
                    "discharged_kwh": 0.0,
                    "battery_losses_kwh": 0.0,
                    "import_kwh": 0.0,
                    "export_kwh": 0.0,
                    "violations": 0,
                    "days": 0,
                    "peak_import_kw": 0.0,
                },
            )
            t["cost_eur"] += r.ledger.total_eur
            for k in ("discharged_kwh", "battery_losses_kwh", "import_kwh", "export_kwh"):
                t[k] += r.kpis[k]
            t["peak_import_kw"] = max(t["peak_import_kw"], r.kpis["peak_import_kw"])
            t["violations"] += len(r.violations)
            t["days"] += 1
            row[pol] = round(r.ledger.total_eur, 4)
        per_day.append(row)
    return {"totals": totals, "per_day": per_day, "source_ids": sorted(src_ids)}


def backtest(profile: dict | HouseholdProfile, start_day: str, end_day: str) -> dict:
    p = _validate(profile)
    try:
        a, b = date.fromisoformat(start_day), date.fromisoformat(end_day)
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "Dates must be YYYY-MM-DD") from e
    n = (b - a).days + 1
    if n < 1 or n > MAX_BACKTEST_DAYS:
        raise NordgridError(
            "INVALID_INPUT", f"Backtest window must be 1..{MAX_BACKTEST_DAYS} days (synchronous limit)"
        )
    days = [a + timedelta(days=i) for i in range(n)]
    roll = _rolling(p, days)
    base = roll["totals"]["no_battery"]["cost_eur"]
    for t in roll["totals"].values():
        t["savings_vs_no_battery_eur"] = base - t["cost_eur"]
        for k, v in list(t.items()):
            if isinstance(v, float):
                t[k] = round(v, 4)
    payload = {
        "start_day": start_day,
        "end_day": end_day,
        "days": n,
        "policies": roll["totals"],
        "labels": POLICY_LABELS,
        "per_day": roll["per_day"],
        "savings_are": "simulated",
        "state_of_charge": "carried across days per policy",
    }
    payload["run_id"] = _save_run(
        "backtest", {"start": start_day, "end": end_day, "profile": p.model_dump()}, payload
    )
    return envelope(
        payload,
        units=UNITS,
        sources=source_refs(get_store(), roll["source_ids"] + ["synthetic"]),
        assumptions=BASE_ASSUMPTIONS,
        data_status="synthetic_load+published_prices",
    )


# ---------------------------------------------------------------- investment
def _sample_days(n_months: int = 12, per_month: tuple[int, ...] = (5, 15, 25)) -> list[tuple[date, int]]:
    """Sample days from the last n complete months with archived prices. Returns (day, days_in_month)."""
    cov = get_store().coverage("da_price", "FI")
    if not cov["last_interval_end_utc"]:
        raise NordgridError("UNAVAILABLE", "No archived prices")
    last = parse_iso(cov["last_interval_end_utc"]).astimezone(HEL).date()
    first = parse_iso(cov["first_interval_start_utc"]).astimezone(HEL).date()
    m_end = last.replace(day=1)  # first day of the current (incomplete) month
    _load_prices(m_end - timedelta(days=31 * n_months), m_end)
    out = []
    for k in range(1, n_months + 1):
        y, m = m_end.year, m_end.month - k
        while m <= 0:
            m += 12
            y -= 1
        ms = date(y, m, 1)
        nxt = date(y + (m // 12), m % 12 + 1, 1)
        if ms < first:
            break
        dim = (nxt - ms).days
        out += [(date(y, m, d), dim) for d in per_month]
    return sorted(out)


def _full_year_days() -> list[tuple[date, int]]:
    """The last 365 complete local days with archived prices (weight 1 each)."""
    cov = get_store().coverage("da_price", "FI")
    if not cov["last_interval_end_utc"]:
        raise NordgridError("UNAVAILABLE", "No archived prices")
    last_full = (parse_iso(cov["last_interval_end_utc"]) - timedelta(minutes=1)).astimezone(
        HEL
    ).date() - timedelta(days=1)
    _load_prices(last_full - timedelta(days=364), last_full)
    return [(last_full - timedelta(days=k), 1) for k in range(364, -1, -1)]


def _load_prices(first: date, last: date) -> None:
    """Ask for a long period at once: a live store would otherwise fetch it day by day."""
    get_store().ensure("da_price", "FI", _day_bounds(first, 24)[0], _day_bounds(last, 24)[1])


INVEST_METHODS = ("sampled_days_v1", "full_year_v1")


def compare_investments(
    profile: dict | HouseholdProfile,
    options: list[dict],
    lifetime_years: int = 12,
    discount_rate: float = 0.04,
    annual_savings_degradation: float = 0.02,
    price_escalation: float = 0.0,
    method: str = "sampled_days_v1",
    progress: Callable[[float], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    if method not in INVEST_METHODS:
        raise NordgridError("INVALID_INPUT", f"method must be one of {INVEST_METHODS}")
    full = method == "full_year_v1"
    p = _validate(profile)
    if not 1 <= len(options) <= MAX_INVEST_OPTIONS:
        raise NordgridError("INVALID_INPUT", f"Provide 1..{MAX_INVEST_OPTIONS} options")
    if not (1 <= lifetime_years <= 30 and -0.05 <= discount_rate <= 0.3):
        raise NordgridError("INVALID_INPUT", "lifetime_years 1..30, discount_rate -0.05..0.30")
    sample_all = _full_year_days() if full else _sample_days()
    sample, skipped = [], []
    n_pass = 2 + len(options or [])  # availability check + reference + one per option
    for k, (d, dim) in enumerate(
        sample_all
    ):  # days without complete published prices are skipped, never imputed
        if cancelled and cancelled():
            raise JobCancelled()
        if progress and k % 10 == 0:
            progress(k / (len(sample_all) * n_pass))
        try:
            build_problem(p, *_day_bounds(d, 24))
            sample.append((d, dim))
        except NordgridError:
            skipped.append(d.isoformat())
    if len(sample) < 3:
        raise NordgridError("UNAVAILABLE", "Not enough archived price history for an investment estimate")
    months = sorted({(d.year, d.month) for d, _ in sample})
    n_opts = sum(1 for o in options if isinstance(o, dict))
    total = len(sample) * (2 + n_opts)
    done = [len(sample)]  # the availability pass is already complete

    def tick() -> None:
        if cancelled and cancelled():
            raise JobCancelled()
        done[0] += 1
        if progress:
            progress(min(0.99, done[0] / max(1, total)))

    reference = p.model_copy(update={"battery": None})
    ref = _rolling(reference, [d for d, _ in sample], ("no_battery",), carry_soc=False, tick=tick)
    ref_day = {r["day"]: r["no_battery"] for r in ref["per_day"]}
    results = []
    for opt in options:
        label = str(opt.get("label") or "option")[:60]
        try:
            capex = float(opt["capex_eur"])
            bat = Battery.model_validate(opt["battery"]) if opt.get("battery") else None
            add_pv = float(opt.get("solar_kwp_added", 0.0))
        except (KeyError, ValueError, ValidationError) as e:
            raise NordgridError(
                "INVALID_INPUT", f"Option '{label}': needs capex_eur and battery/solar_kwp_added ({e})"
            ) from e
        if capex < 0 or add_pv < 0:
            raise NordgridError("INVALID_INPUT", f"Option '{label}': negative capex or solar")
        cand = p.model_copy(
            update={
                "battery": bat,
                "solar": p.solar.model_copy(update={"capacity_kwp": p.solar.capacity_kwp + add_pv}),
            }
        )
        pols = ("optimised", "self_consumption") if bat else ("no_battery",)
        roll = _rolling(cand, [d for d, _ in sample], pols, carry_soc=full, tick=tick)
        by_policy = {}
        for pol in pols:
            annual = 0.0
            monthly = {}
            for y, m in months:
                rows = [
                    (r, dim)
                    for (d, dim), r in zip(sample, roll["per_day"], strict=True)
                    if (d.year, d.month) == (y, m)
                ]
                if full:  # every day simulated: sum, no scaling
                    month_sum = float(sum(ref_day[r["day"]] - r[pol] for r, _ in rows))
                else:  # sampled: monthly mean daily saving x days in month
                    month_sum = float(np.mean([ref_day[r["day"]] - r[pol] for r, _ in rows])) * rows[0][1]
                monthly[f"{y}-{m:02d}"] = round(month_sum, 3)
                annual += month_sum
            if not full:
                annual *= 12 / len(months)
            by_policy[pol] = {
                "label": POLICY_LABELS[pol],
                "annual_savings_eur": round(annual, 2),
                "monthly_savings_eur": monthly,
                **_finance(
                    capex, annual, lifetime_years, discount_rate, annual_savings_degradation, price_escalation
                ),
            }
        results.append(
            {
                "label": label,
                "capex_eur": capex,
                "battery": bat.model_dump() if bat else None,
                "solar_kwp_added": add_pv,
                "by_policy": by_policy,
            }
        )
    payload = {
        "options": results,
        "method": {
            "id": method,
            "description": (
                f"All {len(sample)} complete days of the last 365 with archived FI day-ahead prices, solved day by day "
                "with battery charge carried overnight; daily savings summed (no scaling)."
                if full
                else f"{len(sample)} sampled days ({', '.join(str(d) for d in (5, 15, 25))} of each month) over "
                f"{len(months)} month(s) of archived FI day-ahead prices; each day solved independently "
                "starting at reserve SOC; monthly mean daily savings x days in month, scaled to 12 months."
            ),
            "sample_period": [sample[0][0].isoformat(), sample[-1][0].isoformat()],
            "reference": "same household without battery (existing solar kept)",
        },
        "finance": {
            "lifetime_years": lifetime_years,
            "discount_rate": discount_rate,
            "annual_savings_degradation": annual_savings_degradation,
            "price_escalation": price_escalation,
        },
        "savings_are": "simulated",
        "disclaimer": "Historical simulation with synthetic household load. Not a promise of future savings.",
    }
    payload["method"]["skipped_days_missing_prices"] = (
        skipped  # stored with the run, not only in this response
    )
    payload["run_id"] = _save_run("investment", {"options": options, "profile": p.model_dump()}, payload)
    warnings = []
    if skipped:
        warnings.append(f"{len(skipped)} sampled day(s) skipped because published prices were incomplete.")
    if not full and len(months) < 12:
        warnings.append(
            f"Only {len(months)} month(s) of price history available; annual figure is extrapolated."
        )
    if full and skipped:
        warnings.append("Annual figure covers fewer than 365 days because some days lack complete prices.")
    return envelope(
        payload,
        units={**UNITS, "npv": "EUR", "payback": "years"},
        sources=source_refs(get_store(), ref["source_ids"] + ["synthetic"]),
        assumptions=BASE_ASSUMPTIONS
        + [
            "Fixed charges identical across alternatives are excluded.",
            "Savings decline by annual_savings_degradation per year (capacity fade); wear cost already "
            "included in dispatch, so no separate replacement cost is added.",
        ],
        warnings=warnings,
        data_status="synthetic_load+published_prices",
    )


def _finance(capex: float, annual: float, life: int, r: float, deg: float, esc: float) -> dict:
    cfs = [annual * (1 - deg) ** (y - 1) * (1 + esc) ** (y - 1) for y in range(1, life + 1)]
    pv = sum(cf / (1 + r) ** y for y, cf in enumerate(cfs, start=1))
    cum, payback = 0.0, None
    for y, cf in enumerate(cfs, start=1):
        if cf > 0 and cum + cf >= capex:
            payback = round(y - 1 + (capex - cum) / cf, 2)
            break
        cum += cf
    sens = {}
    for cs in (0.8, 1.0, 1.2):
        for ss in (0.8, 1.0, 1.2):
            sens[f"capex_x{cs}_savings_x{ss}"] = round(pv * ss - capex * cs, 2)
    for rr in (0.02, 0.06):
        sens[f"discount_{rr}"] = round(
            sum(cf / (1 + rr) ** y for y, cf in enumerate(cfs, start=1)) - capex, 2
        )
    return {
        "npv_eur": round(pv - capex, 2),
        "simple_payback_years": payback,
        "pays_back_within_lifetime": payback is not None,
        "break_even_capex_eur": round(pv, 2),
        "lifetime_savings_undiscounted_eur": round(sum(cfs), 2),
        "sensitivity_npv_eur": sens,
    }


# ---------------------------------------------------------------- explain
def explain_schedule(run_id: str, interval_index: int | None = None) -> dict:
    run = get_run(run_id)
    if "intervals" not in run:
        raise NordgridError("INVALID_INPUT", "Run has no interval schedule (use an optimise run)")
    iv = run["intervals"]
    buys = np.array([x["buy_eur_kwh"] for x in iv])
    prof = run["profile"]
    b = prof.get("battery")
    idxs = range(len(iv)) if interval_index is None else [interval_index]
    if interval_index is not None and not 0 <= interval_index < len(iv):
        raise NordgridError("INVALID_INPUT", f"interval_index must be within 0..{len(iv) - 1}")
    binding_by_t: dict[int, list[str]] = {}
    for bc in run.get("binding_constraints", []):
        for t in bc["intervals"]:
            binding_by_t.setdefault(t, []).append(bc["constraint"])
    out = []
    for i in idxs:
        x = iv[i]
        pct = float(np.mean(buys <= x["buy_eur_kwh"]) * 100)
        if x["charge_kw"] > 1e-4:
            action = "charge"
            later = buys[i + 1 :].max(initial=0.0)
            why = (
                f"Charging {x['charge_kw']:.2f} kW: buy price {x['buy_eur_kwh'] * 100:.2f} c/kWh is at the "
                f"{pct:.0f}th percentile of this horizon. The stored energy displaces later imports costing up to "
                f"{later * 100:.2f} c/kWh"
            )
            if b:
                why += (
                    f", which beats {b['eta_charge'] * b['eta_discharge'] * 100:.0f}% round-trip losses and "
                    f"{b['wear_eur_per_kwh'] * 100:.1f} c/kWh wear."
                )
            if x["pv_used_kw"] > 1e-4 and x["import_kw"] < 1e-4:
                why = (
                    f"Charging {x['charge_kw']:.2f} kW from solar surplus that would otherwise be exported at "
                    f"{x['sell_eur_kwh'] * 100:.2f} c/kWh."
                )
        elif x["discharge_kw"] > 1e-4:
            action = "discharge"
            why = (
                f"Discharging {x['discharge_kw']:.2f} kW: buy price {x['buy_eur_kwh'] * 100:.2f} c/kWh is at the "
                f"{pct:.0f}th percentile of this horizon, so covering load from storage avoids expensive imports."
            )
        else:
            action = "idle"
            why = "Holding: the price spread to other intervals does not cover losses and wear, or the battery is at a limit."
        out.append(
            {
                "index": i,
                "start_utc": x["start_utc"],
                "action": action,
                "reason": why,
                "price_percentile": round(pct, 1),
                "binding_constraints": binding_by_t.get(i, []),
                "values": {
                    k: x[k]
                    for k in (
                        "buy_eur_kwh",
                        "charge_kw",
                        "discharge_kw",
                        "soc_end_kwh",
                        "import_kw",
                        "export_kw",
                    )
                },
            }
        )
    return envelope(
        {
            "run_id": run_id,
            "explanations": out,
            "summary": {
                "cost_eur": run["cost_eur"],
                "baseline_cost_eur": run["baseline_cost_eur"],
                "savings_eur": run["savings_eur"],
                "savings_are": "simulated",
            },
        },
        units=UNITS,
        assumptions=[
            "Explanations are generated deterministically from solver results; no language model is involved."
        ],
    )
