"""The battery controller behind the payback figure must not see the future and must respect physical limits."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from nordgrid.domain import controller
from nordgrid.domain.checker import check_schedule
from nordgrid.domain.models import Battery, GridConnection, Tariff
from nordgrid.domain.optimiser import optimise
from nordgrid.domain.policies import simulate
from nordgrid.domain.problem import Problem

DAYS = 6


def make(price, load, pv, **bat):
    n = len(price)
    starts = [datetime(2026, 3, 1, tzinfo=UTC) + timedelta(hours=k) for k in range(n)]
    b = Battery(capacity_kwh=10, reserve_kwh=1, **bat)
    return Problem(starts, 1.0, load, pv, price, b, GridConnection(), Tariff())


@pytest.fixture
def world():
    rng = np.random.default_rng(3)
    h = np.arange(24 * DAYS)
    price = 60 + 50 * np.sin(h / 24 * 2 * np.pi) + rng.normal(0, 25, len(h))
    load = rng.uniform(0.2, 2.5, len(h))
    pv = np.maximum(0, 4 * np.sin((h % 24 - 6) / 12 * np.pi)) * rng.uniform(0.2, 1, len(h))
    return price, load, pv, h // 24, h % 24


def test_the_controller_never_uses_what_it_cannot_know(world):
    price, load, pv, day, hour = world
    seen, sun = np.full(len(load), 1.0), np.zeros(len(load))
    a = controller.replay(make(price, load, pv), day, hour, seen, sun)
    # everything unknown at day 3, 13:00 changes: prices from day 4 on, use and sun from 13:00 on
    k = 3 * 24 + 13
    p2, l2, v2 = price.copy(), load.copy(), pv.copy()
    p2[4 * 24 :] = p2[4 * 24 :][::-1] * 3
    l2[k:], v2[k:] = 2.0, 0.0
    b = controller.replay(make(p2, l2, v2), day, hour, seen, sun)
    np.testing.assert_allclose(a[:k], b[:k])
    assert not np.allclose(a[k:], b[k:])


@pytest.mark.parametrize("flags", [{}, {"allow_grid_charging": False}, {"allow_export_from_battery": True}])
def test_schedules_are_feasible_and_foresight_is_an_upper_bound(world, flags):
    price, load, pv, day, hour = world
    p = make(price, load, pv, **flags)
    cost = {}
    for name, sp in (
        ("plan", controller.replay(p, day, hour, np.full(p.n, 1.2), np.full(p.n, 0.5))),
        ("perfect", controller.replay_perfect(p)),
    ):
        s = simulate(p, sp, name, load_following_discharge=not flags.get("allow_export_from_battery"))
        assert not check_schedule(p, s)
        cost[name] = float((s.import_kw * p.buy - s.export_kw * p.sell + s.discharge_kw * 0.03).sum())
    assert cost["perfect"] <= cost["plan"] + 0.02


def test_perfect_foresight_agrees_with_the_solver(world):
    price, load, pv, *_ = world
    p = make(price, load, pv)
    s, m = simulate(p, controller.replay_perfect(p), "perfect"), optimise(p)

    def cost(x):
        return float((x.import_kw * p.buy - x.export_kw * p.sell + x.discharge_kw * 0.03).sum())

    nothing = float((np.maximum(load - pv, 0) * p.buy - np.maximum(pv - load, 0) * p.sell).sum())
    assert nothing - cost(s) == pytest.approx(nothing - cost(m), rel=0.03)


# ---------------------------------------------------------------- grid balancing (FCR-D)
def market(n, up, down):
    up, down = np.broadcast_to(up, n).astype(float), np.broadcast_to(down, n).astype(float)
    return controller.Balancing(up, down, up.copy(), down.copy())


@pytest.mark.parametrize("flags", [{}, {"allow_export_from_battery": True}])
def test_offers_keep_the_power_and_energy_the_grid_operator_requires(world, flags):
    price, load, pv, day, hour = world
    p = make(price, load, pv, **flags)
    m = market(p.n, 0.02 + 0.01 * np.sin(hour), 0.015)
    sp = controller.replay(p, day, hour, np.full(p.n, 1.2), np.full(p.n, 0.5), m)
    s = simulate(p, sp, "plan", load_following_discharge=not flags)
    assert not check_schedule(p, s)
    up, down = controller.offered(p, s, m)
    b, power, grid = p.battery, s.charge_kw - s.discharge_kw, s.import_kw - s.export_kw
    low, high = np.minimum(s.soc_kwh[1:], s.soc_kwh[:-1]), np.maximum(s.soc_kwh[1:], s.soc_kwh[:-1])
    e = 1e-6
    assert up.min() >= 0 and down.min() >= 0 and up.sum() > 0 and down.sum() > 0
    assert (up + 0.2 * down <= b.max_discharge_kw + power + e).all()  # Nordic FCR requirements, table 10
    assert (down + 0.2 * up <= b.max_charge_kw - power + e).all()
    assert (up / 3 <= (low - b.reserve_kwh) * b.eta_discharge + e).all()  # 20 minutes of energy
    assert (down / 3 <= (b.capacity_kwh - high) / b.eta_charge + e).all()
    assert (up <= p.grid.export_limit_kw + grid + e).all() and (down <= p.grid.import_limit_kw - grid + e).all()


def test_an_offer_is_one_amount_for_the_whole_hour():
    n = 96
    starts = [datetime(2026, 3, 1, tzinfo=UTC) + timedelta(minutes=15 * k) for k in range(n)]
    rng = np.random.default_rng(1)
    p = Problem(starts, 0.25, rng.uniform(0.2, 2, n), np.zeros(n), rng.uniform(0, 200, n), Battery(capacity_kwh=10), GridConnection(), Tariff())
    m = market(n, 0.02, 0.02)
    s = simulate(p, controller.replay_perfect(p, m), "perfect", load_following_discharge=True)
    for x in controller.offered(p, s, m):
        assert (np.ptp(x.reshape(-1, 4), axis=1) < 1e-9).all() and x.sum() > 0


def test_balancing_adds_value_and_nothing_when_it_pays_nothing(world):
    price, load, pv, day, hour = world
    p = make(price, load, pv)
    seen, sun = np.full(p.n, 1.2), np.full(p.n, 0.5)
    m = market(p.n, 0.02, 0.02)
    alone = controller.replay(p, day, hour, seen, sun)
    np.testing.assert_allclose(controller.replay(p, day, hour, seen, sun, market(p.n, 0, 0)), alone)

    def worth(sp):
        s = simulate(p, sp, "x", load_following_discharge=True)
        cost = (s.import_kw * p.buy - s.export_kw * p.sell + s.discharge_kw * 0.03).sum()
        return float(controller.balancing_income(p, s, m).sum() - cost)

    both = worth(controller.replay(p, day, hour, seen, sun, m))
    assert both >= worth(alone) - 0.01  # planning for both markets is at least as good as offering what is left over
    assert worth(controller.replay_perfect(p, m)) >= both - 0.05


def test_the_offer_does_not_know_the_price_it_will_get(world):
    price, load, pv, day, hour = world
    p = make(price, load, pv)
    m = market(p.n, 0.02, 0.02)
    a = controller.replay(p, day, hour, load, pv, m)
    m.up[:], m.down[:] = 9.0, 0.0  # what is paid, not what was expected
    np.testing.assert_allclose(controller.replay(p, day, hour, load, pv, m), a)
