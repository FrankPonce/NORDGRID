"""Shared connection: conservation, fair-split identities and agreement with the single-home solver (PR-12)."""

from datetime import date

import numpy as np
import pytest

from nordgrid.domain import community as C
from nordgrid.domain.models import Battery
from nordgrid.domain.optimiser import optimise
from nordgrid.services import community, home
from nordgrid.services.common import NordgridError

DAY = "2026-03-28"
SHARED = {"capacity_kwh": 20, "max_charge_kw": 10, "max_discharge_kw": 10, "reserve_kwh": 1}
MEMBERS = [{"preset": k} for k in ("flat", "student", "battery", "car")]


def _p(profile):
    return home.build_problem(home._validate(profile), *home._day_bounds(date.fromisoformat(DAY), 24))[0]


def test_one_home_matches_the_household_optimiser(store):
    p = _p({"solar": {"capacity_kwp": 6}})
    g = C.solve_group([p])
    s = optimise(p)
    single = np.sum(s.import_kw * p.buy - s.export_kw * p.sell) * p.dt_h + np.sum(s.discharge_kw) * p.dt_h * p.battery.wear_eur_per_kwh
    single += s.terminal_shortfall_kwh * p.terminal_value_eur_per_kwh
    assert g.cost_eur == pytest.approx(single, abs=2e-3)


def test_negative_buy_prices_use_binaries_and_stay_feasible(store):
    p = _p({"solar": {"capacity_kwp": 6}})
    p.spot_eur_mwh = p.spot_eur_mwh - 200
    assert (p.buy < 0).any()
    g = C.solve_group([p, _p({"battery": None})])
    assert C.check_group([p, _p({"battery": None})], g) == []


def test_checker_catches_a_broken_balance(store):
    ps = [_p({}), _p({"battery": None})]
    g = C.solve_group(ps)
    g.import_kw = g.import_kw + 0.5
    assert "energy_balance" in C.check_group(ps, g)


def test_splits_share_exactly_the_saving_and_cooperation_never_costs(store):
    r = community.simulate(DAY, MEMBERS, SHARED, 10)["payload"]
    assert r["saving_eur"] >= -1e-6
    assert r["cost_together_eur"] == pytest.approx(r["cost_alone_eur"] - r["saving_eur"], abs=1e-3)
    for m in r["methods"].values():
        assert sum(m["saving_eur"]) == pytest.approx(r["saving_eur"], abs=1e-3)
        assert m["worst_off"]["saving_eur"] == min(m["saving_eur"])
    assert min(r["methods"]["marginal"]["saving_eur"]) >= -1e-6
    assert r["methods"]["equal"]["gini"] == pytest.approx(0, abs=1e-6)


def test_shapley_treats_identical_homes_alike(store):
    ps = [_p({"battery": None}), _p({"battery": None}), _p({"solar": {"capacity_kwp": 8}})]
    costs = C.coalition_costs(ps, Battery.model_validate(SHARED), np.zeros(ps[0].n))
    phi = C.shapley(costs, 3)
    assert phi[0] == pytest.approx(phi[1], abs=1e-5)
    assert phi.sum() == pytest.approx(sum(costs[(i,)] for i in range(3)) - costs[(0, 1, 2)], abs=1e-6)


def test_inputs_are_bounded(store):
    for bad in ([], MEMBERS[:1], [{"preset": "flat"}] * 7, [{"preset": "castle"}, {"preset": "flat"}]):
        with pytest.raises(NordgridError):
            community.simulate(DAY, bad)
    with pytest.raises(NordgridError):
        community.simulate(DAY, MEMBERS, {"capacity_kwh": -1})
