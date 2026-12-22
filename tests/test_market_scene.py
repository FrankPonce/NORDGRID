"""Market scene and scenarios (PR-09, T14): shapes, invariants, validation, REST/MCP parity. Synthetic data only."""

from __future__ import annotations

import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.services import market_scene as ms
from nordgrid.services.common import NordgridError

DAY = date(2026, 3, 10)


@pytest.fixture()
def seeded(store, seed_fi_day):
    seed_fi_day(DAY)
    ms._prepared.cache_clear()
    yield store
    ms._prepared.cache_clear()


def test_scene_shapes_and_flow_sign(seeded):
    p = ms.get_scene(DAY.isoformat())["payload"]
    n = len(p["hours_utc"])
    assert n == 24
    assert set(p["zones"]) == {"FI", "SE1", "SE3", "EE", "NO4"}
    assert len(p["zones"]["FI"]["price"]) == n and len(p["zones"]["FI"]["model_price"]) == n
    # synthetic measured flow FI->SE1 is -800 MW (+ = from Finland), so the scene reports an 800 MW import (+ = into FI)
    assert p["flows_mw"]["SE1"][0] == pytest.approx(800 - 0, abs=401)
    assert p["flow_sign"].startswith("positive = import")


def test_identity_scenario_equals_base_and_more_wind_never_raises_price(seeded):
    same = ms.simulate(DAY.isoformat())["payload"]
    assert same["base"]["fi_price"] == same["scenario_result"]["fi_price"]
    windy = ms.simulate(DAY.isoformat(), wind_scale=2.0)["payload"]["summary"]
    assert windy["mean_price_scenario"] <= windy["mean_price_base"] + 1e-6
    short = ms.simulate(DAY.isoformat(), nuclear_outage_mw=4000, demand_scale=1.2)["payload"]["summary"]
    assert short["mean_price_scenario"] >= short["mean_price_base"] - 1e-6


@pytest.mark.parametrize(
    "kw",
    [
        {"wind_scale": 3.0},
        {"nuclear_outage_mw": -1},
        {"demand_scale": 0.5},
        {"capacity_scale": {"se1": 2.0}},
        {"capacity_scale": {"de": 1.0}},
    ],
)
def test_out_of_bounds_inputs_rejected(seeded, kw):
    with pytest.raises(NordgridError) as e:
        ms.simulate(DAY.isoformat(), **kw)
    assert e.value.code == "INVALID_INPUT"


def test_rest_and_mcp_agree(seeded):
    from test_services import _mcp_json

    from nordgrid.mcp import server as mcp_server

    body = {"day": DAY.isoformat(), "wind_scale": 0.5, "capacity_scale": {"se3": 0.0}}
    rest = TestClient(app).post("/v1/market/simulate", json=body).json()
    mcp = _mcp_json(asyncio.run(mcp_server.server.call_tool("market_simulate", body)))
    assert rest["payload"]["summary"] == mcp["payload"]["summary"]


PROFILE = {
    "consumption": {"annual_kwh": 6000},
    "battery": {"capacity_kwh": 10, "max_charge_kw": 5, "max_discharge_kw": 5},
}


def test_household_impact_is_zero_for_the_identity_scenario(seeded):
    h = ms.household_impact(PROFILE, DAY.isoformat())["payload"]["household"]
    assert h["change_eur"] == {"no_battery": 0, "optimised": 0}
    assert h["base_cost_eur"]["optimised"] <= h["base_cost_eur"]["no_battery"] + 1e-6


def test_household_impact_follows_the_market_and_the_base_matches_the_household_service(seeded):
    from nordgrid.services import home

    r = ms.household_impact(PROFILE, DAY.isoformat(), nuclear_outage_mw=4000, demand_scale=1.2)["payload"]
    assert r["summary"]["mean_price_change"] >= 0
    assert r["household"]["change_eur"]["no_battery"] >= 0
    own = home.optimise(PROFILE, DAY.isoformat())["payload"]
    assert r["household"]["base_cost_eur"]["no_battery"] == pytest.approx(own["baseline_cost_eur"], abs=1e-3)
    assert r["household"]["base_cost_eur"]["optimised"] == pytest.approx(own["cost_eur"], abs=1e-3)


def test_household_impact_rest(seeded, monkeypatch):
    c = TestClient(app)
    body = {"day": DAY.isoformat(), "nuclear_outage_mw": 2000, "profile": PROFILE}
    r = c.post("/v1/market/household-impact", json=body)
    assert r.status_code == 200
    direct = ms.household_impact(PROFILE, DAY.isoformat(), nuclear_outage_mw=2000)["payload"]
    assert r.json()["payload"] == direct
    assert c.get("/v1/health").json()["synthetic_prices"] is False
    monkeypatch.setenv("NORDGRID_SYNTHETIC_DATA", "1")
    assert c.get("/v1/health").json()["synthetic_prices"] is True
