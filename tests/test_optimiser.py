"""Solver correctness: constraints, negative prices, terminal rule, optimality vs baselines (research E1 fixtures)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nordgrid.domain.checker import check_schedule
from nordgrid.domain.evaluate import evaluate
from nordgrid.domain.models import Battery, GridConnection, Tariff
from nordgrid.domain.optimiser import InfeasibleError, optimise
from nordgrid.domain.policies import POLICIES, run_policy
from nordgrid.domain.problem import Problem

FLAT = Tariff(
    retail_margin_c_per_kwh=0,
    distribution_c_per_kwh=0,
    electricity_tax_c_per_kwh=0,
    vat_rate=0,
    export_margin_c_per_kwh=0,
)


def mk(prices, load=None, pv=None, battery=None, dt=1.0, tariff=FLAT, grid=None, e0=None):
    n = len(prices)
    starts = [datetime(2026, 3, 10, tzinfo=UTC) + timedelta(hours=dt * i) for i in range(n)]
    return Problem(
        starts,
        dt,
        np.array(load if load is not None else [1.0] * n, float),
        np.array(pv if pv is not None else [0.0] * n, float),
        np.array(prices, float),
        battery,
        grid or GridConnection(),
        tariff,
        e0_kwh=e0,
    )


def test_hand_computed_arbitrage():
    # 1 kWh usable, lossless, no wear: buy at 0.02 EUR/kWh, avoid 0.20 EUR/kWh -> exact cost known.
    b = Battery(
        capacity_kwh=1,
        max_charge_kw=1,
        max_discharge_kw=1,
        eta_charge=1,
        eta_discharge=1,
        reserve_kwh=0,
        wear_eur_per_kwh=0,
    )
    p = mk([20, 200], load=[1, 1], battery=b)
    s = optimise(p)
    assert not check_schedule(p, s)
    assert s.charge_kw[0] == pytest.approx(1, abs=1e-6)
    assert s.discharge_kw[1] == pytest.approx(1, abs=1e-6)
    r = evaluate(p, s)
    # imports: 2 kWh at t0 (0.02) + 0 at t1; terminal SOC = 0 = initial
    assert r.ledger.total_eur == pytest.approx(0.04, abs=1e-4)
    assert evaluate(p, run_policy(p, "no_battery")).ledger.total_eur == pytest.approx(0.22, abs=1e-9)


def test_wear_blocks_unprofitable_cycling():
    b = Battery(
        capacity_kwh=5,
        max_charge_kw=5,
        max_discharge_kw=5,
        eta_charge=0.95,
        eta_discharge=0.95,
        reserve_kwh=0,
        wear_eur_per_kwh=0.10,
    )
    p = mk([50, 80], load=[1, 1], battery=b)  # spread 0.03 EUR/kWh < wear
    s = optimise(p)
    assert s.discharge_kw.sum() == pytest.approx(0, abs=1e-6)


def test_negative_prices_no_simultaneous_flows():
    b = Battery(
        capacity_kwh=10,
        max_charge_kw=5,
        max_discharge_kw=5,
        eta_charge=0.9,
        eta_discharge=0.9,
        reserve_kwh=1,
        wear_eur_per_kwh=0,
    )
    p = mk(
        [-200, -200, -150, 100, 300, 300],
        load=[0.5] * 6,
        pv=[4, 4, 4, 0, 0, 0],
        battery=b,
        grid=GridConnection(import_limit_kw=10, export_limit_kw=10),
    )
    s = optimise(p)
    v = check_schedule(p, s)
    assert not v, [x.as_dict() for x in v]
    assert np.all((s.charge_kw < 1e-6) | (s.discharge_kw < 1e-6))
    assert np.all((s.import_kw < 1e-6) | (s.export_kw < 1e-6))
    # with negative sell prices the optimiser should not export solar
    assert s.export_kw[:3].sum() == pytest.approx(0, abs=1e-6)


def test_reserve_and_terminal_rule():
    b = Battery(
        capacity_kwh=10,
        max_charge_kw=3,
        max_discharge_kw=3,
        reserve_kwh=2,
        initial_soc_kwh=6,
        wear_eur_per_kwh=0,
    )
    p = mk([300, 300, 300, 300], battery=b)
    s = optimise(p)
    assert s.soc_kwh.min() >= 2 - 1e-6
    # discharging below the initial level is valued at the mean buy price, so no gain from emptying
    assert evaluate(p, s).ledger.total_eur <= evaluate(p, run_policy(p, "no_battery")).ledger.total_eur + 1e-6


def test_infeasible_load_raises_typed_error():
    p = mk([50, 50], load=[30, 1], battery=None, grid=GridConnection(import_limit_kw=10))
    with pytest.raises(InfeasibleError):
        optimise(p)


def test_no_grid_charging_flag():
    b = Battery(capacity_kwh=5, allow_grid_charging=False, reserve_kwh=0, wear_eur_per_kwh=0)
    p = mk([10, 10, 400, 400], load=[1] * 4, battery=b)
    s = optimise(p)
    assert s.charge_kw.sum() == pytest.approx(0, abs=1e-6)
    assert not check_schedule(p, s)


@settings(max_examples=25, deadline=None)
@given(
    prices=st.lists(st.floats(-100, 400), min_size=8, max_size=24),
    cap=st.floats(0.5, 15),
    eta=st.floats(0.8, 1.0),
    wear=st.floats(0, 0.08),
    pvk=st.floats(0, 6),
)
def test_property_feasible_and_optimal_vs_baselines(prices, cap, eta, wear, pvk):
    n = len(prices)
    load = 0.6 + 0.4 * np.sin(np.arange(n))
    pv = np.clip(pvk * np.sin(np.linspace(0, np.pi, n)), 0, None)
    b = Battery(
        capacity_kwh=cap,
        max_charge_kw=3,
        max_discharge_kw=3,
        eta_charge=eta,
        eta_discharge=eta,
        reserve_kwh=min(0.5, cap),
        wear_eur_per_kwh=wear,
    )
    p = mk(prices, load=load, pv=pv, battery=b, dt=0.25, tariff=Tariff())
    costs = {}
    for pol in POLICIES:
        r = evaluate(p, run_policy(p, pol))
        assert r.feasible, (pol, [v.as_dict() for v in r.violations])
        costs[pol] = r.ledger.total_eur
    for pol in POLICIES:
        assert costs["optimised"] <= costs[pol] + 1e-3, (pol, costs)


def test_day_with_negative_mean_price_is_bounded():
    """Ending short may never earn money, or the solver has no finite optimum."""
    from datetime import UTC, datetime, timedelta

    import numpy as np

    from nordgrid.domain.checker import check_schedule
    from nordgrid.domain.models import Battery, GridConnection, Tariff
    from nordgrid.domain.optimiser import optimise
    from nordgrid.domain.problem import Problem

    t0 = datetime(2026, 5, 1, 21, tzinfo=UTC)
    p = Problem([t0 + timedelta(hours=k) for k in range(24)], 1.0, np.full(24, 0.5), np.zeros(24), np.full(24, -300.0),
                Battery(initial_soc_kwh=6), GridConnection(), Tariff())  # fmt: skip
    s = optimise(p)
    assert check_schedule(p, s) == [] and p.terminal_value_eur_per_kwh == 0
