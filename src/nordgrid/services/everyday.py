"""Everyday mode (PR-11, T17): advice for a home without solar or a battery. Two questions:

* `plan_day`: when should I run the washing machine, the dishwasher, the sauna or charge the car on this day?
* `compare_contracts`: spot or fixed price? Replays the last 12 months for this home, with and without moving loads.

Both use the same tariff ledger and the same price archive as the battery optimiser.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np

from ..data.store import iso, parse_iso
from ..domain import flex
from ..domain.models import FlexLoad, HouseholdProfile
from ..domain.synthetic import load_profile_kw
from ..domain.tariff import buy_price_eur_per_kwh
from . import home, scenario
from .common import NordgridError, envelope, get_store, source_refs

# Typical values to start from; every field can be changed by the user. Assumptions, not measurements.
PRESETS = [
    dict(id="washing", label="Washing machine", energy_kwh=0.9, duration_h=2, earliest_hour=7, latest_hour=22, usual_hour=18),
    dict(id="dishwasher", label="Dishwasher", energy_kwh=1.0, duration_h=2.5, earliest_hour=18, latest_hour=7, usual_hour=19),
    dict(id="dryer", label="Tumble dryer", energy_kwh=2.0, duration_h=1.5, earliest_hour=7, latest_hour=22, usual_hour=20),
    dict(id="sauna", label="Electric sauna", energy_kwh=8.0, duration_h=1.5, earliest_hour=15, latest_hour=22, usual_hour=19),
    dict(id="car", label="Electric car", kind="ev", energy_kwh=9.0, power_kw=3.7, earliest_hour=17, latest_hour=7),
]  # fmt: skip


def presets() -> dict:
    return envelope(
        {"flexible_loads": [FlexLoad.model_validate(x).model_dump() for x in PRESETS]},
        units={"energy": "kWh per run", "power": "kW"},
        assumptions=["Typical appliance values chosen for this project. Replace them with your own."],
        data_status="synthetic",
    )


def _home(annual_kwh: float, heating: str, loads: list[dict], tariff: dict | None) -> HouseholdProfile:
    return home._validate(
        {
            "label": "Home without solar or battery",
            "consumption": {"annual_kwh": annual_kwh, "heating": heating},
            "solar": {"capacity_kwp": 0},
            "battery": None,
            "tariff": tariff or {},
            "flexible_loads": loads,
        }
    )


def _run_cost(j: flex.Job, buy: np.ndarray, dt: float) -> tuple[np.ndarray, np.ndarray]:
    """Cheapest and dearest schedules of one job. Exact: jobs do not interact without a battery or solar."""
    if j.run_steps:
        cost = np.array([np.sum(buy[s : s + j.run_steps]) for s in j.starts])
        lo, hi = np.zeros(len(buy)), np.zeros(len(buy))
        s0, s1 = j.starts[int(np.argmin(cost))], j.starts[int(np.argmax(cost))]
        lo[s0 : s0 + j.run_steps] = j.power_kw
        hi[s1 : s1 + j.run_steps] = j.power_kw
        return lo, hi
    out = []
    ids = np.nonzero(j.allowed)[0]
    for order in (ids[np.argsort(buy[ids], kind="stable")], ids[np.argsort(-buy[ids], kind="stable")]):
        kw, left = np.zeros(len(buy)), j.energy_kwh
        for t in order:
            kw[t] = min(j.power_kw, left / dt)
            left -= kw[t] * dt
            if left <= 1e-9:
                break
        out.append(kw)
    return out[0], out[1]


def _windows(kw: np.ndarray, starts: list[datetime], dt: float) -> list[dict]:
    on = kw > 1e-6
    out, t = [], 0
    while t < len(kw):
        if on[t]:
            u = t
            while u + 1 < len(kw) and on[u + 1]:
                u += 1
            out.append({"start_utc": iso(starts[t]), "end_utc": iso(starts[u] + timedelta(hours=dt))})
            t = u
        t += 1
    return out


def plan_day(
    day: str, loads: list[dict] | None = None, tariff: dict | None = None, market_scenario: dict | None = None
) -> dict:
    p = _home(2000, "none", PRESETS if loads is None else loads, tariff)
    if not p.flexible_loads:
        raise NordgridError("INVALID_INPUT", "Give at least one appliance or car")
    try:
        d = date.fromisoformat(day)
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (local Europe/Helsinki date)") from e
    prob, src = home.build_problem(p, *home._day_bounds(d, 24))
    real, m = prob, None
    if market_scenario is not None:
        m = scenario.price_change(d, market_scenario)
        prob = scenario.apply(prob, m["change"])
    buy, dt = prob.buy, prob.dt_h
    labels = {f.id: f.label for f in p.flexible_loads}
    rows, usual_total, best_total = [], 0.0, 0.0
    for j in prob.flex:
        lo, hi = _run_cost(j, buy, dt)

        def eur(kw: np.ndarray) -> float:
            return float(np.sum(kw * buy) * dt)

        usual_total += eur(j.default_kw)
        best_total += eur(lo)
        rows.append(
            {
                "id": j.load_id,
                "label": labels[j.load_id],
                "energy_kwh": j.energy_kwh,
                "best": {"windows": _windows(lo, prob.starts_utc, dt), "cost_eur": round(eur(lo), 4)},
                "usual": {"windows": _windows(j.default_kw, prob.starts_utc, dt), "cost_eur": round(eur(j.default_kw), 4)},
                "worst": {"windows": _windows(hi, prob.starts_utc, dt), "cost_eur": round(eur(hi), 4)},
                "saving_eur": round(eur(j.default_kw) - eur(lo), 4),
            }
        )
    before = None
    if m:
        lows = [_run_cost(j, real.buy, dt)[0] for j in real.flex]
        usual, best = (float(sum(np.sum(a * real.buy) for a in xs) * dt) for xs in ([j.default_kw for j in real.flex], lows))
        before = {
            "usual_cost_eur": round(usual, 4),
            "best_cost_eur": round(best, 4),
            "saving_eur": round(usual - best, 4),
            "best_windows": {j.load_id: _windows(a, real.starts_utc, dt) for j, a in zip(real.flex, lows, strict=True)},
            "price_c_per_kwh": [round(float(b) * 100, 3) for b in real.buy],
        }
    return envelope(
        {
            "day": d.isoformat(),
            **scenario.simulation_id("appliances", p.model_dump(exclude={"label", "profile_id"}), [prob], m and m["scenario_id"]),
            "market_scenario": m and scenario.describe(m, before),
            "intervals": [
                {"start_utc": iso(t), "price_c_per_kwh": round(float(b) * 100, 3)}
                for t, b in zip(prob.starts_utc, buy, strict=True)
            ],
            "interval_minutes": round(dt * 60),
            "loads": rows,
            "usual_cost_eur": round(usual_total, 4),
            "best_cost_eur": round(best_total, 4),
            "saving_eur": round(usual_total - best_total, 4),
            "savings_are": "simulated",
        },
        units={"price": "c/kWh, everything included (energy, margin, transfer, tax, VAT)", "cost": "EUR"},
        sources=source_refs(get_store(), src),
        assumptions=[
            home.FLEX_ASSUMPTIONS[0],
            "Transfer, margin and tax are illustrative defaults unless you give your own tariff.",
            "'Usual' is the time you say it runs without planning; the saving is the difference to it.",
            *(scenario.ASSUMPTIONS if m else []),
        ],
        data_status="scenario_prices" if m else "published",
    )


def compare_contracts(
    annual_kwh: float = 2000,
    heating: str = "none",
    loads: list[dict] | None = None,
    fixed_c_per_kwh: float | None = None,
    tariff: dict | None = None,
) -> dict:
    """Spot against a fixed price over the last 12 months of archived days.

    fixed_c_per_kwh is the energy price of an offer including VAT, as Finnish offers quote it. Without one, the
    answer is the break-even: the fixed price at which both contracts would have cost the same.
    """
    p = _home(annual_kwh, heating, PRESETS[:3] if loads is None else loads, tariff)
    if fixed_c_per_kwh is not None and not 0 < fixed_c_per_kwh < 100:
        raise NordgridError("INVALID_INPUT", "fixed_c_per_kwh must be within 0..100 (c/kWh incl. VAT)")
    store = get_store()
    days = [d for d, _ in home._full_year_days()]
    a, _ = home._day_bounds(days[0], 24)
    _, b = home._day_bounds(days[-1], 24)
    by_day: dict[date, list] = {}
    src = set()
    for r in store.observations("da_price", "FI", a, b):
        t0, t1 = parse_iso(r["interval_start_utc"]), parse_iso(r["interval_end_utc"])
        by_day.setdefault(t0.astimezone(home.HEL).date(), []).append((t0, t1, r["value"]))
        src.add(r["source_id"])
    vat = 1 + p.tariff.vat_rate
    daily = sum(f.energy_kwh for f in p.flexible_loads)
    if daily * 365 > annual_kwh:
        raise NordgridError(
            "INVALID_INPUT",
            f"The movable loads alone use {daily * 365:.0f} kWh a year, more than the {annual_kwh:.0f} kWh given",
            hint="Enter the yearly use including these loads, or remove some of them.",
        )
    month: dict[str, dict] = {}
    used = 0
    for d in days:
        rows = sorted(by_day.get(d, []))
        s, e = home._day_bounds(d, 24)
        if not rows or abs(sum((y - x).total_seconds() for x, y, _ in rows) - (e - s).total_seconds()) > 1:
            continue  # incomplete day: skipped and counted, never imputed
        dt = min((y - x).total_seconds() for x, y, _ in rows) / 3600
        starts, spot = [], []
        for x, y, v in rows:
            for k in range(round((y - x).total_seconds() / 3600 / dt)):
                starts.append(x + timedelta(hours=dt * k))
                spot.append(v)
        spot = np.array(spot)
        buy = buy_price_eur_per_kwh(p.tariff, spot)
        load = load_profile_kw(starts, dt, p.consumption)
        js = flex.jobs(p.flexible_loads, starts, dt)
        # the movable loads are part of the yearly figure, so their energy comes out of the base load
        moved_kwh = sum(j.energy_kwh for j in js)
        base = load * max(0.0, 1 - moved_kwh / max(1e-9, float(np.sum(load) * dt)))
        usual = base + flex.default_kw(js, len(starts))
        best = base + sum((_run_cost(j, buy, dt)[0] for j in js), np.zeros(len(starts)))
        energy_only = (spot / 1000 + p.tariff.retail_margin_c_per_kwh / 100) * vat
        m = month.setdefault(d.strftime("%Y-%m"), {"kwh": 0.0, "spot": 0.0, "shifted": 0.0, "days": 0})
        m["kwh"] += float(np.sum(usual) * dt)
        m["spot"] += float(np.sum(usual * energy_only) * dt)
        m["shifted"] += float(np.sum(best * energy_only) * dt)
        m["days"] += 1
        used += 1
    if used < 14:
        raise NordgridError("UNAVAILABLE", "Fewer than 14 complete days of prices in the last year")
    tot = {k: sum(m[k] for m in month.values()) for k in ("kwh", "spot", "shifted")}
    out = {
        "period": [days[0].isoformat(), days[-1].isoformat()],
        "days_used": used,
        "days_skipped": len(days) - used,
        "kwh": round(tot["kwh"], 1),
        "spot_eur": round(tot["spot"], 2),
        "spot_shifted_eur": round(tot["shifted"], 2),
        "shifting_saves_eur": round(tot["spot"] - tot["shifted"], 2),
        "break_even_fixed_c_per_kwh": round(100 * tot["spot"] / tot["kwh"], 2),
        "break_even_fixed_shifted_c_per_kwh": round(100 * tot["shifted"] / tot["kwh"], 2),
        "fixed_c_per_kwh": fixed_c_per_kwh,
        "fixed_eur": None if fixed_c_per_kwh is None else round(tot["kwh"] * fixed_c_per_kwh / 100, 2),
        "months": [
            {
                "month": k,
                "days": m["days"],
                "kwh": round(m["kwh"], 1),
                "spot_eur": round(m["spot"], 2),
                "spot_shifted_eur": round(m["shifted"], 2),
                "fixed_eur": None if fixed_c_per_kwh is None else round(m["kwh"] * fixed_c_per_kwh / 100, 2),
                "spot_c_per_kwh": round(100 * m["spot"] / m["kwh"], 2),
            }
            for k, m in sorted(month.items())
        ],
        "costs_are": "simulated",
    }
    warnings = []
    if used < 350:
        warnings.append(f"Only {used} complete days of prices are archived, so this is not a full year.")
    return envelope(
        out,
        units={"eur": "energy and margin incl. VAT; transfer and tax are the same in both and left out"},
        sources=source_refs(store, sorted(src)),
        assumptions=[
            "Replay of past prices for a synthetic consumption profile. Next year's prices will differ.",
            "Fixed charges per month are not compared: add the difference between your two offers yourself.",
            home.FLEX_ASSUMPTIONS[0],
        ],
        warnings=warnings,
        data_status="synthetic_load+published_prices",
    )
