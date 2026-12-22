"""New tools give the same numbers through service, REST, SDK and MCP; scenario comparison and drivers hold together."""

import asyncio
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.mcp import server as mcp
from nordgrid.sdk import ApiError, Client
from nordgrid.services import market_scene

DAY = "2026-04-01"
SC = [{"label": "More wind", "wind_scale": 1.5}, {"label": "Reactor out", "nuclear_outage_mw": 1600}]


@pytest.fixture()
def sdk(store, seed_fi_day):
    seed_fi_day(date(2026, 4, 1))
    http = TestClient(app)

    class T:
        def request(self, method, path, headers=None, **kw):
            return http.request(method, path, headers=headers, **kw)

    c = Client()
    c._http = T()
    return c


def test_comparison_columns(sdk):
    r = sdk.compare_scenarios(SC, DAY)
    base, wind, outage = r.payload["columns"]
    assert base["co2_t_change"] == 0 and base["household_change_eur"]["optimised"] == 0
    assert wind["price_mean"] <= base["price_mean"] <= outage["price_mean"]
    assert wind["co2_t"] <= outage["co2_t"]
    one = market_scene.simulate(DAY, nuclear_outage_mw=1600)["payload"]["summary"]
    assert outage["price_mean"] == one["mean_price_scenario"]
    assert r.data_status == "simulated"
    assert outage["co2_g_per_kwh_anchored"] >= r.payload["measured_co2_g_per_kwh"]


def test_generation_and_trade_add_up_to_demand(store, seed_fi_day):
    seed_fi_day(date(2026, 4, 1))
    base, alt, _ = market_scene._solve_scenario(date(2026, 4, 1), nuclear_outage_mw=1600)
    for r in (base, alt):
        total = sum(r.generation_mw.values()) + sum(r.imports_mw.values()) + r.unserved_mw
        load = market_scene._prepared(date(2026, 4, 1), id(market_scene.get_store()))["consumption_mw"]
        assert total == pytest.approx(load[: len(total)], abs=1)


def test_sdk_and_mcp_agree(sdk):
    a = sdk.community("2026-03-28", [{"preset": "flat"}, {"preset": "battery"}]).payload
    b = mcp.community_simulate("2026-03-28", [{"preset": "flat"}, {"preset": "battery"}])["payload"]
    assert a == json.loads(json.dumps(b))
    assert sdk.drivers(DAY).payload == json.loads(json.dumps(mcp.market_get_drivers(DAY)["payload"]))
    assert sdk.plan_day("2026-03-28").payload == json.loads(json.dumps(mcp.everyday_plan_day("2026-03-28")["payload"]))


def test_sdk_raises_typed_errors(sdk):
    with pytest.raises(ApiError) as e:
        sdk.optimise("2020-01-01")
    assert e.value.code == "UNAVAILABLE" and e.value.next_step


def test_agent_sets_up_an_authorised_alert_over_mcp(store):
    """Acceptance: compare batteries, then create an alert the owner agreed to, without a browser."""
    options = [{"label": f"{k} kWh", "capex_eur": 600 * k, "battery": {"capacity_kwh": k}} for k in (5, 10)]
    inv = mcp.home_compare_investments(options)
    assert inv["status"] == "ok" and all("simple_payback_years" in o["by_policy"]["optimised"] for o in inv["payload"]["options"])
    rule = {"kind": "price_below", "limit_c_per_kwh": 10}
    p = mcp.alerts_preview(rule)["payload"]
    assert "I agree" in p["consent_text"]
    refused = mcp.alerts_create(rule, p["confirmation_token"], "a1", consent=False)
    assert refused["error"]["code"] == "FORBIDDEN"
    ok = mcp.alerts_create(rule, p["confirmation_token"], "a1", consent=True)["payload"]
    assert [a["alert_id"] for a in mcp.alerts_list()["payload"]["alerts"]] == [ok["alert_id"]]
    assert mcp.alerts_delete(ok["alert_id"])["payload"]["deleted"]


def test_tools_prompts_and_resources_are_listed():
    tools = {t.name for t in asyncio.run(mcp.server.list_tools())}
    assert {"market_compare", "market_get_drivers", "home_get_profile", "home_cost_carbon", "community_simulate", "alerts_create"} <= tools
    prompts = {p.name for p in asyncio.run(mcp.server.list_prompts())}
    assert {"compare_batteries", "cheap_hours_alert", "explain_price"} <= prompts
