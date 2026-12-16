"""Daily briefing: facts first, text rendered from facts, and every number in the text must be backed by a fact."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.services import briefing


def test_fact_check_rejects_invented_numbers():
    facts = {"price_mean": {"id": "price_mean", "label": "x", "value": 79.0, "unit": "EUR/MWh"}}
    ok = "# t 2026\n\nPrices average 79.0 EUR/MWh over the 2-hour window."
    bad = "# t 2026\n\nPrices average 79.0 EUR/MWh and will rise by 12.5 tomorrow."
    assert briefing.check_text(ok, facts) == []
    assert briefing.check_text(bad, facts) == ["number '12.5' not backed by any fact"]


def test_briefing_on_synthetic_prices_passes_its_own_check(store):
    r = briefing.build("2026-03-10", as_of="2026-03-12T00:00:00Z")
    p = r["payload"]
    assert p["prices_published"] is True and p["fact_check"] == "passed"
    ids = {f["id"] for f in p["facts"]}
    assert {"price_mean", "price_min", "price_max", "cheapest_2h_mean", "two_hour_spread"} <= ids
    assert briefing.check_text(p["text_markdown"], {f["id"]: f for f in p["facts"]}, p["notes"]) == []
    assert all(f["status"] in ("published", "forecast", "observed", "predicted") for f in p["facts"])


def test_unpublished_day_says_so(store):
    p = briefing.build("2026-03-20", as_of="2026-03-19T10:00:00Z")["payload"]  # before 13:00 CET publication
    assert p["prices_published"] is False
    assert any("not yet published" in n for n in p["notes"])


def test_briefing_over_rest_and_mcp(store):
    from nordgrid.mcp import server as mcp_server

    rest = TestClient(app).get("/v1/market/briefing", params={"day": "2026-03-10"}).json()
    assert rest["status"] == "ok" and rest["payload"]["fact_check"] == "passed"
    res = asyncio.run(mcp_server.server.call_tool("market_get_briefing", {"day": "2026-03-10"}))
    from test_services import _mcp_json

    assert _mcp_json(res)["payload"]["text_markdown"] == rest["payload"]["text_markdown"]


def test_powerbi_export_writes_star_schema(store, tmp_path):
    import pyarrow.parquet as pq

    from nordgrid.data.export import export_all

    out = export_all(store, tmp_path / "export")
    names = {p.stem for p in out.glob("*.parquet")}
    assert names == {"fact_price", "fact_system", "fact_forecast", "dim_model", "dim_source"}
    prices = pq.read_table(out / "fact_price.parquet")
    assert prices.num_rows > 0 and str(prices.schema.field("interval_start_utc").type).startswith("timestamp")
    assert "Licence" in (out / "README.md").read_text(encoding="utf-8")
