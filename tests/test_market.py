"""Two-zone fixtures with hand-computed answers: dual prices, flow signs, congestion, VOLL, spill (TDD §04, T13)."""

from __future__ import annotations

import numpy as np
import pytest

from nordgrid.domain.market import VOLL_EUR_MWH, EnergyBudget, FlexDemand, Line, Unit, solve_dispatch

one = lambda v: np.array([float(v)])  # noqa: E731


def two_zone(cap: float, load_a: float = 0.0, load_b: float = 80.0):
    units = [Unit("cheap_A", "A", one(10), one(200)), Unit("dear_B", "B", one(50), one(200))]
    lines = [Line("A-B", "A", "B", one(cap), one(cap))]
    return solve_dispatch(["A", "B"], {"A": one(load_a), "B": one(load_b)}, units, lines)


def test_uncongested_single_price_and_flow_sign():
    r = two_zone(cap=100)
    assert r.prices["A"][0] == pytest.approx(10)
    assert r.prices["B"][0] == pytest.approx(10)
    assert r.flows["A-B"][0] == pytest.approx(80)  # positive = from A to B
    assert r.congested["A-B"][0] == 0


def test_congestion_splits_prices():
    r = two_zone(cap=50)
    assert r.prices["A"][0] == pytest.approx(10)
    assert r.prices["B"][0] == pytest.approx(50)
    assert r.flows["A-B"][0] == pytest.approx(50)
    assert r.congested["A-B"][0] == 1
    assert r.dispatch["dear_B"][0] == pytest.approx(30)


def test_reverse_flow_is_negative():
    r = solve_dispatch(["A", "B"], {"A": one(80), "B": one(0)},
                       [Unit("dear_A", "A", one(50), one(200)), Unit("cheap_B", "B", one(10), one(200))],
                       [Line("A-B", "A", "B", one(30), one(30))])
    assert r.flows["A-B"][0] == pytest.approx(-30)
    assert r.congested["A-B"][0] == -1
    assert r.prices["A"][0] == pytest.approx(50) and r.prices["B"][0] == pytest.approx(10)


def test_price_taking_neighbour_sets_price_when_uncongested():
    # FI has 50 MW at 30 EUR; neighbour SE offers and bids unlimited energy at 40 EUR
    big = one(1e5)
    units = [Unit("fi_gen", "FI", one(30), one(50)), Unit("se_supply", "SE", one(40), big)]
    flex = [FlexDemand("se_demand", "SE", one(40), big)]
    lines = [Line("FI-SE", "FI", "SE", one(100), one(100))]
    r = solve_dispatch(["FI", "SE"], {"FI": one(100), "SE": one(0)}, units, lines, flex)
    assert r.prices["FI"][0] == pytest.approx(40)
    assert r.flows["FI-SE"][0] == pytest.approx(-50)  # importing 50 MW


def test_scarcity_hits_voll_and_surplus_hits_spill_floor():
    r = solve_dispatch(["A"], {"A": one(120)}, [Unit("g", "A", one(20), one(100))], [])
    assert r.unserved["A"][0] == pytest.approx(20)
    assert r.prices["A"][0] == pytest.approx(VOLL_EUR_MWH)
    r = solve_dispatch(["A"], {"A": one(10)}, [Unit("must_run", "A", one(5), one(100), pmin=one(60))], [], spill_cost=0.0)
    assert r.spilled["A"][0] == pytest.approx(50)
    assert r.prices["A"][0] == pytest.approx(0.0, abs=1e-9)


def test_many_steps_are_independent():
    load_b = np.array([20.0, 80.0, 150.0])
    units = [Unit("cheap_A", "A", np.full(3, 10.0), np.full(3, 200.0)), Unit("dear_B", "B", np.full(3, 50.0), np.full(3, 200.0))]
    r = solve_dispatch(["A", "B"], {"A": np.zeros(3), "B": load_b}, units, [Line("A-B", "A", "B", np.full(3, 50.0), np.full(3, 50.0))])
    np.testing.assert_allclose(r.prices["B"], [10, 50, 50])
    np.testing.assert_allclose(r.flows["A-B"], [20, 50, 50])


def test_hydro_budget_moves_water_to_the_dear_hour_and_prices_it():
    # 2 hours; thermal 20 EUR in hour 0, 80 EUR in hour 1; hydro can do 100 MW but only has 100 MWh in total
    T = 2
    units = [Unit("thermal", "A", np.array([20.0, 80.0]), np.full(T, 500.0)), Unit("hydro", "A", np.zeros(T), np.full(T, 100.0))]
    r = solve_dispatch(["A"], {"A": np.array([150.0, 150.0])}, units, [], budgets=[EnergyBudget("hydro", np.arange(T), 100.0)])
    np.testing.assert_allclose(r.dispatch["hydro"], [0, 100], atol=1e-6)  # water saved for the expensive hour
    np.testing.assert_allclose(r.prices["A"], [20, 80])
    # hydro is already at its 100 MW limit in the dear hour, so one more MWh of water can only displace the 20 EUR
    # thermal in hour 0: the water value is 20, not 80
    assert abs(r.budget_values[0]) == pytest.approx(20)


def test_fi_reconstruction_runs_on_synthetic_inputs(store):
    """End-to-end smoke test of the Finland model on a synthetic day (no real data in tests)."""
    from datetime import UTC, date, datetime, time, timedelta
    from zoneinfo import ZoneInfo

    from nordgrid.data.store import iso
    from nordgrid.domain.fi_market import FI_SERIES, NEIGHBOURS, reconstruct_day

    day = date(2026, 3, 10)
    start = datetime.combine(day - timedelta(days=31), time(0), ZoneInfo("Europe/Helsinki")).astimezone(UTC)
    hours = [start + timedelta(hours=k) for k in range(32 * 24)]
    base = {"consumption_mw": 9000, "wind_generation_mw": 2000, "nuclear_generation_mw": 4000, "hydro_generation_mw": 1500,
            "chp_district_heat_mw": 800, "chp_industry_mw": 600, "reserve_small_mw": 100, "flow_fi_se1_mw": -800,
            "flow_fi_se3_mw": 200, "flow_fi_ee_mw": 300, "flow_fi_no_mw": 0}
    base["production_mw"] = sum(base[k] for k in ("wind_generation_mw", "nuclear_generation_mw", "hydro_generation_mw",
                                                   "chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw"))
    rows = []
    for m in FI_SERIES:
        if m not in base:
            continue
        for k, h in enumerate(hours):
            wobble = 400 * np.sin(k / 24 * 2 * np.pi) if m in ("consumption_mw", "flow_fi_se1_mw") else 0.0
            rows.append({"source_id": "fingrid", "metric": m, "zone": "FI", "interval_start_utc": iso(h),
                         "interval_end_utc": iso(h + timedelta(hours=1)), "value": base[m] + wobble, "unit": "MW",
                         "published_at": iso(h), "published_at_basis": "test", "ingested_at": iso(h)})
    store.upsert_observations(rows)
    with store.connect() as c:  # neighbour prices: copy the synthetic FI fixture with offsets, as energy_charts
        c.execute("UPDATE observations SET source_id='energy_charts' WHERE metric='da_price'")
        for z, off in zip(NEIGHBOURS, (-10, 0, 15, -20), strict=True):
            c.execute("INSERT INTO observations SELECT 'energy_charts', metric, ?, interval_start_utc, interval_end_utc, "
                      "value + ?, unit, published_at, published_at_basis, ingested_at, revision, payload_sha256 "
                      "FROM observations WHERE metric='da_price' AND zone='FI'", (z, off))
    r = reconstruct_day(store, day)
    assert r is not None and r.skipped_hours == 0
    assert np.all(np.isfinite(r.price_model))
    assert set(r.capacity_basis.values()) == {"flow_proxy"}
    assert r.water_value is not None and r.water_value >= 0
