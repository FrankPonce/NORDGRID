"""Movable loads, carbon objective, everyday mode and forecast-based plans (PR-05, PR-11)."""

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nordgrid.data.store import iso
from nordgrid.domain import flex
from nordgrid.domain.checker import check_schedule
from nordgrid.domain.models import Battery, FlexLoad, GridConnection, Tariff
from nordgrid.domain.policies import run_policy
from nordgrid.domain.problem import Problem
from nordgrid.services import everyday, home
from nordgrid.services.common import NordgridError

DAY = "2026-03-28"
CAR = {"id": "car", "label": "Car", "kind": "ev", "energy_kwh": 9, "power_kw": 3.7, "earliest_hour": 17, "latest_hour": 7}
WASH = {"id": "wash", "label": "Wash", "energy_kwh": 1, "duration_h": 2, "earliest_hour": 7, "latest_hour": 22, "usual_hour": 18}


def _problem(price, loads, battery=None):
    n = len(price)
    t0 = datetime(2026, 3, 9, 22, tzinfo=UTC)  # Helsinki midnight
    starts = [t0 + timedelta(hours=k) for k in range(n)]
    js = flex.jobs([FlexLoad.model_validate(x) for x in loads], starts, 1.0)
    return Problem(starts, 1.0, np.full(n, 0.4), np.zeros(n), np.array(price, float), battery, GridConnection(), Tariff(), flex=js)


@settings(max_examples=25, deadline=None)
@given(st.lists(st.floats(-50, 400), min_size=24, max_size=24), st.booleans())
def test_planned_loads_are_feasible_and_never_dearer_than_usual(price, with_battery):
    p = _problem(price, [CAR, WASH], Battery() if with_battery else None)
    usual, planned = run_policy(p, "no_battery"), run_policy(p, "shift_only")
    assert check_schedule(p, planned) == [] or p.has_battery
    q = Problem(p.starts_utc, 1.0, p.load_kw, p.pv_kw, p.spot_eur_mwh, None, p.grid, p.tariff, flex=p.flex)
    assert check_schedule(q, planned) == []
    assert np.sum(planned.import_kw * p.buy) <= np.sum(usual.import_kw * p.buy) + 1e-6


def test_optimiser_equals_enumeration_without_battery():
    price = [50 + 30 * np.sin(k) for k in range(24)]
    p = _problem(price, [CAR, WASH])
    s = run_policy(p, "shift_only")
    for j, kw in zip(p.flex, s.flex_kw, strict=True):
        best, _ = everyday._run_cost(j, p.buy, 1.0)
        assert np.sum(kw * p.buy) == pytest.approx(np.sum(best * p.buy), abs=1e-5)


def test_checker_catches_a_run_outside_its_window():
    p = _problem([50.0] * 24, [WASH])
    s = run_policy(p, "shift_only")
    s.flex_kw[0] = np.roll(s.flex_kw[0], 12 - int(np.argmax(s.flex_kw[0])) + 11)  # 23:00
    rules = {v.rule for v in check_schedule(p, s)}
    assert "flex_window_wash" in rules and "energy_balance" in rules


def test_impossible_window_is_a_typed_error(store):
    bad = {**CAR, "energy_kwh": 90}
    with pytest.raises(NordgridError) as e:
        home.optimise({"flexible_loads": [bad]}, DAY)
    assert e.value.code == "INVALID_INPUT" and "does not fit" in e.value.message


@pytest.mark.parametrize("day", ["2026-03-29", "2026-10-25"])  # 23 and 25 hours
def test_movable_loads_on_clock_change_days(store, day):
    r = home.optimise({"flexible_loads": [CAR, WASH]}, day)["payload"]
    assert all(p["feasible"] for p in r["policies"].values())
    assert {f["id"] for f in r["flexible_loads"]} == {"car", "wash"}
    iv = r["intervals"]
    dt = r["interval_minutes"] / 60
    served = sum(x["import_kw"] + x["pv_used_kw"] + x["discharge_kw"] - x["charge_kw"] - x["export_kw"] for x in iv) * dt
    assert served == pytest.approx(sum(x["load_kw"] for x in iv) * dt, abs=1e-2)
    assert r["policies"]["optimised"]["cost_eur"] <= r["policies"]["shift_only"]["cost_eur"] + 1e-6


def test_carbon_objective_and_frontier(store, seed_fi_day):
    with pytest.raises(NordgridError) as e:
        home.optimise({}, DAY, objective="min_carbon")
    assert e.value.code == "UNAVAILABLE"  # never invents an intensity
    seed_fi_day(date(2026, 4, 1))
    cheap = home.optimise({"flexible_loads": [CAR]}, DAY)["payload"]
    green = home.optimise({"flexible_loads": [CAR]}, DAY, objective="min_carbon")["payload"]
    assert green["co2"]["planned_kg"] <= cheap["co2"]["planned_kg"] + 1e-9
    assert green["cost_eur"] >= cheap["cost_eur"] - 1e-6
    pts = home.cost_carbon_frontier({"flexible_loads": [CAR]}, DAY)["payload"]["points"]
    costs, kg = [p["cost_eur"] for p in pts], [p["co2_kg"] for p in pts]
    assert all(b >= a - 1e-3 for a, b in zip(costs, costs[1:], strict=False))
    assert all(b <= a + 1e-3 for a, b in zip(kg, kg[1:], strict=False))


def test_forecast_plan_says_so_and_published_prices_win(store):
    from nordgrid.eval import engine

    with pytest.raises(NordgridError) as e:
        home.optimise({}, "2026-04-05", price_basis="forecast")
    assert e.value.code == "UNAVAILABLE"
    a, b = home._day_bounds(date(2026, 4, 5), 24)
    with store.connect() as c:
        t = a
        while t < b:
            row = (engine.B01, "prospective", "fundamental_v2", "1", iso(a - timedelta(hours=12)), iso(a), iso(a), iso(t),
                   iso(t + timedelta(minutes=15)), 12.0, 40.0 + t.hour, "EUR/MWh", "x", 0.0, None, iso(t))  # fmt: skip
            c.execute(
                "INSERT INTO predictions (benchmark, track, model, model_version, origin_utc, issued_at, deadline_utc, "
                "target_start_utc, target_end_utc, horizon_h, value, unit, input_hash, compute_ms, prev_hash, row_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                row,
            )
            t += timedelta(minutes=15)
    r = home.optimise({}, "2026-04-05", price_basis="forecast")
    assert r["payload"]["mode"] == "forecast" and r["payload"]["price_forecast"]["model"] == "fundamental_v2"
    assert r["data_status"].endswith("forecast_prices") and any("forecast prices" in w for w in r["warnings"])
    with pytest.raises(NordgridError):
        home.optimise({}, "2026-04-05")  # the default never uses a forecast silently


def test_everyday_plan_and_contracts(store):
    r = everyday.plan_day(DAY)["payload"]
    assert r["best_cost_eur"] <= r["usual_cost_eur"]
    for x in r["loads"]:
        assert x["best"]["cost_eur"] <= x["usual"]["cost_eur"] + 1e-9 <= x["worst"]["cost_eur"] + 2e-9
    c = everyday.compare_contracts(3000)
    be = c["payload"]["break_even_fixed_c_per_kwh"]
    same = everyday.compare_contracts(3000, fixed_c_per_kwh=be)["payload"]
    assert same["fixed_eur"] == pytest.approx(same["spot_eur"], abs=0.02)
    assert c["payload"]["spot_shifted_eur"] <= c["payload"]["spot_eur"]
    assert any("not a full year" in w for w in c["warnings"])
    with pytest.raises(NordgridError):
        everyday.compare_contracts(500, loads=[CAR])
