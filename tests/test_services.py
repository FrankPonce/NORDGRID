"""Service-level, DST, tariff, API, MCP parity and scene contract tests (research E6)."""

from __future__ import annotations

import asyncio
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.domain.models import Tariff
from nordgrid.domain.tariff import buy_price_eur_per_kwh, sell_price_eur_per_kwh
from nordgrid.services import home, scene
from nordgrid.services.common import NordgridError

DEMO = {"solar": {"capacity_kwp": 5}}


def test_tariff_arithmetic():
    t = Tariff(
        retail_margin_c_per_kwh=0.5, distribution_c_per_kwh=5, electricity_tax_c_per_kwh=2.253, vat_rate=0.255
    )
    # 100 EUR/MWh = 10 c/kWh; (10+0.5+5+2.253) c * 1.255 = 22.280015 c/kWh
    assert buy_price_eur_per_kwh(t, np.array([100.0]))[0] == pytest.approx(0.22280015)
    assert sell_price_eur_per_kwh(t, np.array([100.0]))[0] == pytest.approx(0.097)
    assert sell_price_eur_per_kwh(t, np.array([-50.0]))[0] < 0


@pytest.mark.parametrize("day,expected", [("2026-03-29", 92), ("2026-10-25", 100), ("2026-03-28", 96)])
def test_dst_days(store, day, expected):
    res = home.optimise(DEMO, day)
    assert len(res["payload"]["intervals"]) == expected


def test_optimise_envelope_and_feasibility(store):
    res = home.optimise(DEMO, "2026-03-10")
    for k in (
        "schema_version",
        "request_id",
        "status",
        "generated_at",
        "as_of",
        "timezone",
        "units",
        "sources",
        "assumptions",
        "warnings",
        "model_version",
        "freshness",
        "payload",
    ):
        assert k in res
    p = res["payload"]
    assert p["feasible"] and p["savings_are"] == "simulated"
    assert all(v["feasible"] for v in p["policies"].values())
    assert p["policies"]["optimised"]["cost_eur"] <= min(v["cost_eur"] for v in p["policies"].values()) + 1e-6
    assert p["savings_eur"] == pytest.approx(p["baseline_cost_eur"] - p["cost_eur"], abs=2e-4)
    assert any("synthetic" in s["id"] for s in res["sources"])


def test_missing_prices_are_not_imputed(store):
    with pytest.raises(NordgridError) as e:
        home.optimise(DEMO, "2026-04-03", horizon_hours=48)
    assert e.value.code in ("STALE_DATA", "UNAVAILABLE")


def test_invalid_profile(store):
    with pytest.raises(NordgridError) as e:
        home.validate_profile({"battery": {"capacity_kwh": 5, "reserve_kwh": 9}})
    assert e.value.code == "INVALID_INPUT"


def test_backtest_carries_soc_and_ranks(store):
    res = home.backtest(DEMO, "2026-03-02", "2026-03-08")["payload"]
    assert res["days"] == 7
    for t in res["policies"].values():
        assert t["violations"] == 0
    assert res["policies"]["no_battery"]["savings_vs_no_battery_eur"] == 0


def test_csv_import_and_use(store):
    lines = ["timestamp,kwh"] + [
        f"2026-03-10T{h:02d}:00:00+02:00,{0.5 + (h % 5) * 0.1:.2f}" for h in range(24)
    ]
    lines += [f"2026-03-11T{h:02d}:00:00+02:00,0.5" for h in range(24)]
    sid = home.import_consumption_csv("\n".join(lines))["payload"]["csv_series_id"]
    prof = {"synthetic": False, "consumption": {"source": "csv", "csv_series_id": sid}}
    res = home.optimise(prof, "2026-03-10")["payload"]
    # hourly CSV spread evenly over 15-minute intervals -> first interval load = 0.5 kWh / 1 h
    assert res["intervals"][0]["load_kw"] == pytest.approx(0.5)
    with pytest.raises(NordgridError):
        home.import_consumption_csv("timestamp,kwh\n2026-03-10T00:00:00,1\n")


def test_investment_negative_case_reports_no_payback(store):
    res = home.compare_investments(
        DEMO,
        [
            {"label": "10 kWh", "capex_eur": 6000, "battery": {"capacity_kwh": 10}},
            {"label": "absurd price", "capex_eur": 10_000_000, "battery": {"capacity_kwh": 5}},
        ],
    )["payload"]
    absurd = res["options"][1]["by_policy"]["optimised"]
    assert absurd["simple_payback_years"] is None and absurd["npv_eur"] < 0


def test_explain(store):
    run_id = home.optimise(DEMO, "2026-03-10")["payload"]["run_id"]
    ex = home.explain_schedule(run_id)["payload"]["explanations"]
    assert {e["action"] for e in ex} <= {"charge", "discharge", "idle"}


def test_scene_contract(store):
    s = scene.create(DEMO, "2026-03-10", run=True)
    m = s["payload"]["scene"]
    assert m["result_status"] == "current" and m["run_id"]
    t = scene.set_time(m["scene_id"], 40)["payload"]
    assert t["interval"] == s["payload"]["intervals"][40]  # renderer values == solver values
    with pytest.raises(NordgridError) as e:
        scene.configure_asset(m["scene_id"], "battery", {"capacity_kwh": 15}, expected_revision=99)
    assert e.value.code == "CONFLICT"
    c = scene.configure_asset(m["scene_id"], "battery", {"capacity_kwh": 15}, expected_revision=1)["payload"][
        "scene"
    ]
    assert c["revision"] == 2 and c["run_id"] is None and c["result_status"] == "stale_needs_rerun"
    with pytest.raises(NordgridError):
        scene.set_time(m["scene_id"], 0)
    r = scene.run_scene(m["scene_id"])["payload"]
    assert r["profile"]["battery"]["capacity_kwh"] == 15


def _strip(d):
    """Remove per-call identifiers so numbers can be compared."""
    if isinstance(d, dict):
        return {
            k: _strip(v)
            for k, v in d.items()
            if k not in ("run_id", "request_id", "generated_at", "as_of", "solve_seconds", "freshness")
        }
    if isinstance(d, list):
        return [_strip(x) for x in d]
    return d


def test_ui_rest_mcp_parity(store):
    import contextlib
    import io

    from nordgrid.mcp import server as mcp_server

    # the same principal on every surface: a REST token for the local tenant that MCP stdio runs as
    from nordgrid.services.auth import main as admin

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        admin(["token-create", "--tenant", "local"])
    hdr = {"Authorization": f"Bearer {buf.getvalue().strip()}"}
    direct = home.optimise(DEMO, "2026-03-10")
    rest = (
        TestClient(app)
        .post("/v1/home/optimise", json={"profile": DEMO, "day": "2026-03-10"}, headers=hdr)
        .json()
    )
    res = asyncio.run(mcp_server.server.call_tool("home_optimise", {"day": "2026-03-10", "profile": DEMO}))
    mcp_payload = _mcp_json(res)
    assert _strip(direct["payload"]) == _strip(rest["payload"]) == _strip(mcp_payload["payload"])
    # same run id resolves identically through REST and MCP
    rid = rest["payload"]["run_id"]
    a = TestClient(app).get(f"/v1/runs/{rid}/explain", headers=hdr).json()["payload"]["explanations"]
    b = _mcp_json(asyncio.run(mcp_server.server.call_tool("home_explain_schedule", {"run_id": rid})))
    assert a == b["payload"]["explanations"]


def _mcp_json(res):
    if isinstance(res, tuple):
        res = res[1] if isinstance(res[1], dict) else res[0]
    if isinstance(res, dict):
        return res.get("result", res)
    if hasattr(res, "structured_content") and res.structured_content:
        sc = res.structured_content
        return sc.get("result", sc)
    content = res.content if hasattr(res, "content") else res
    return json.loads(content[0].text)


def test_rest_error_envelope(store):
    r = TestClient(app).post("/v1/home/optimise", json={"day": "not-a-date"})
    assert r.status_code == 422
    body = r.json()
    assert body["status"] == "error" and body["error"]["code"] == "INVALID_INPUT"
    r = TestClient(app).post("/v1/home/optimise", json={"day": "2026-03-10", "horizon_hours": 500})
    assert r.json()["error"]["code"] == "INVALID_INPUT"


def test_concurrent_solves_do_not_block(store):
    """Regression guard for the unexplained API stall of 2026-12-16: parallel solves + a health read."""
    import concurrent.futures as cf

    client = TestClient(app)
    days = [f"2026-03-{d:02d}" for d in range(2, 14)]
    with cf.ThreadPoolExecutor(12) as ex:
        codes = list(
            ex.map(
                lambda d: client.post("/v1/home/optimise", json={"profile": DEMO, "day": d}).status_code, days
            )
        )
    assert set(codes) <= {200, 429}
    assert client.get("/v1/health").status_code == 200
