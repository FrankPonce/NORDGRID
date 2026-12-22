"""A market scenario followed into home, community and appliances: ids, baselines, safeguards. Synthetic data only."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.domain import coupling
from nordgrid.services import community, everyday, home, scenario, scene, shares
from nordgrid.services import market_scene as ms
from nordgrid.services.common import NordgridError

DAY = date(2026, 3, 10)
D = DAY.isoformat()
NOTHING = {"wind_scale": 1.0}
WINDY = {"wind_scale": 2.0}
MEMBERS = [{"preset": "flat"}, {"preset": "solar"}, {"preset": "battery"}]


@pytest.fixture()
def seeded(store, seed_fi_day):
    seed_fi_day(DAY)
    ms._prepared.cache_clear()
    yield store
    ms._prepared.cache_clear()


def _same(a: dict, b: dict, keys) -> None:
    for k in keys:
        assert a[k] == b[k], k


def test_a_scenario_that_changes_nothing_is_exactly_the_baseline(seeded):
    a, b = home.optimise({}, D)["payload"], home.optimise({}, D, market_scenario=NOTHING)["payload"]
    _same(a, b, ("cost_eur", "baseline_cost_eur", "savings_eur", "intervals"))
    assert {k: v["cost_eur"] for k, v in a["policies"].items()} == {k: v["cost_eur"] for k, v in b["policies"].items()}
    assert b["market_scenario"]["baseline"]["cost_eur"] == a["cost_eur"]
    a, b = community.simulate(D, MEMBERS)["payload"], community.simulate(D, MEMBERS, market_scenario=NOTHING)["payload"]
    _same(a, b, ("cost_alone_eur", "cost_together_eur", "homes", "methods", "intervals"))
    _same(b["market_scenario"]["baseline"], a, ("cost_alone_eur", "cost_together_eur", "saving_eur"))
    a, b = everyday.plan_day(D)["payload"], everyday.plan_day(D, market_scenario=NOTHING)["payload"]
    _same(a, b, ("loads", "intervals", "usual_cost_eur", "best_cost_eur"))
    _same(b["market_scenario"]["baseline"], a, ("usual_cost_eur", "best_cost_eur", "saving_eur"))


def test_every_route_gives_the_household_the_same_bill(seeded):
    impact = ms.household_impact({}, D, **WINDY)["payload"]
    run = home.optimise({}, D, market_scenario=WINDY)["payload"]
    assert run["cost_eur"] == pytest.approx(impact["household"]["scenario_cost_eur"]["optimised"], abs=1e-4)
    assert run["baseline_cost_eur"] == pytest.approx(impact["household"]["scenario_cost_eur"]["no_battery"], abs=1e-4)
    assert run["market_scenario"]["baseline"]["cost_eur"] == pytest.approx(impact["household"]["base_cost_eur"]["optimised"], abs=1e-4)
    assert run["market_scenario"]["scenario_id"] == impact["scenario_id"]


def test_prices_downstream_are_published_plus_the_hourly_change(seeded):
    sim = ms.simulate(D, **WINDY)["payload"]
    change = np.subtract(sim["scenario_result"]["fi_price"], sim["base"]["fi_price"])
    run = home.optimise({}, D, market_scenario=WINDY)["payload"]
    before = run["market_scenario"]["baseline"]["price_eur_mwh"]
    per_hour = len(before) // 24
    got = np.subtract([i["price_eur_mwh"] for i in run["intervals"]], before)
    assert got == pytest.approx(np.repeat(change, per_hour), abs=0.0101)  # the market's answer is rounded to cents, twice


def test_market_ids_follow_inputs_and_data_and_differ_from_simulation_ids(seeded):
    one, again = ms.simulate(D, **WINDY)["payload"], ms.simulate(D, **WINDY)["payload"]
    assert one["scenario_id"] == again["scenario_id"] != one["baseline_id"]
    assert ms.simulate(D)["payload"]["scenario_id"] == one["baseline_id"]
    assert {"dataset", "model", "model_settings", "solver", "inputs", "day"} <= set(one["scenario_basis"])
    run, other = home.optimise({}, D, market_scenario=WINDY)["payload"], home.optimise({}, D)["payload"]
    assert run["simulation_id"].startswith("sim_") and run["market_scenario"]["scenario_id"] == one["scenario_id"]
    assert run["simulation_id"] == home.optimise({}, D, market_scenario=WINDY)["payload"]["simulation_id"]
    assert run["simulation_id"] != other["simulation_id"] and other["simulation_basis"]["market_scenario_id"] is None
    # a revised observation is new data, so the same inputs must not keep their id
    t = home._day_bounds(DAY, 24)[0]
    row = dict(seeded.observations("wind_generation_mw", "FI", t, t + timedelta(hours=1))[0])
    seeded.upsert_observations([{**row, "value": row["value"] + 50}])
    ms._prepared.cache_clear()
    assert ms.simulate(D, **WINDY)["payload"]["scenario_id"] != one["scenario_id"]


def test_no_downstream_result_when_the_market_runs_short(seeded):
    short = {"nuclear_outage_mw": 4400, "demand_scale": 1.2, "capacity_scale": {"se1": 0, "se3": 0, "ee": 0}}
    for f in (
        lambda: home.optimise({}, D, market_scenario=short),
        lambda: community.simulate(D, MEMBERS, market_scenario=short),
        lambda: everyday.plan_day(D, market_scenario=short),
    ):
        with pytest.raises(NordgridError) as e:
            f()
        assert e.value.code == "INFEASIBLE" and e.value.details["unserved_mwh"] > 0


def test_combinations_the_models_cannot_answer_are_refused(seeded):
    for kw in ({"objective": "min_carbon"}, {"price_basis": "forecast"}):
        with pytest.raises(NordgridError) as e:
            home.optimise({}, D, market_scenario=WINDY, **kw)
        assert e.value.code == "INVALID_INPUT"
    with pytest.raises(NordgridError):
        everyday.plan_day(D, market_scenario={"wind": 2})
    assert home.optimise({}, D, market_scenario=WINDY)["payload"]["co2"] is None  # the real day's carbon does not apply


def test_scene_and_share_say_that_it_is_a_what_if(seeded):
    r = scene.create({}, D, run=True, market_scenario=WINDY)["payload"]
    assert r["scene"]["market_scenario_id"] == r["market_scenario"]["scenario_id"]
    snap, _ = shares.snapshot(r["scene"]["scene_id"], False)
    assert any("What-if" in n for n in snap["notices"])
    again = scene.run_scene(r["scene"]["scene_id"])["payload"]
    assert again["market_scenario"] is None and again["scene"]["market_scenario_id"] is None


def test_rest_accepts_a_scenario_and_stays_compatible_without_one(seeded):
    c = TestClient(app)
    old = c.post("/v1/scenes", json={"profile": {}, "day": D, "run": True}).json()["payload"]
    sid = old["scene"]["scene_id"]
    assert c.post(f"/v1/scenes/{sid}/run?day={D}").json()["payload"]["cost_eur"] == old["cost_eur"]
    new = c.post(f"/v1/scenes/{sid}/run?day={D}", json={"market_scenario": WINDY}).json()
    assert new["payload"]["market_scenario"]["coupling"]["status"] == "approximation"
    assert any("not a cleared market" in a for a in new["assumptions"])
    assert c.post("/v1/everyday/plan", json={"day": D, "market_scenario": WINDY}).status_code == 200
    assert c.post("/v1/community/simulate", json={"day": D, "members": MEMBERS, "market_scenario": WINDY}).status_code == 200


@pytest.mark.parametrize("shape", coupling.SHAPES)
def test_every_shape_keeps_the_hourly_mean_change(shape):
    rng = np.random.default_rng(1)
    hours = [h for h in range(24) for _ in range(4)]
    change = {h: float(v) for h, v in enumerate(rng.normal(0, 40, 24))}
    spot = rng.normal(50, 30, 96)
    out = coupling.spread(spot, hours, change, shape)
    assert out.reshape(24, 4).mean(1) == pytest.approx(list(change.values()))
    assert scenario.coupling.METHOD == "hourly-change-flat-1"
