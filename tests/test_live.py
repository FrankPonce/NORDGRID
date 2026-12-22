"""The self-filling store: right source, right units, one request per day, gaps instead of guesses. No network."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import numpy as np
import pytest

from nordgrid.data import live
from nordgrid.data import sources as src
from nordgrid.data.live import HEL, LiveStore, _bounds
from nordgrid.data.store import iso
from nordgrid.domain.fi_market import hourly
from nordgrid.services import common, market, market_scene
from nordgrid.services.common import NordgridError

NOW = datetime(2026, 12, 22, 14, 0, tzinfo=UTC)
FI, SE1, NO4, EE = 40.0, 30.0, 20.0, 50.0


def answer(request: httpx.Request, asked: list, broken: set) -> httpx.Response:
    u = urlparse(str(request.url))
    q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
    asked.append((u.netloc, u.path, q))
    if u.netloc in broken:
        return httpx.Response(503)
    quarter = timedelta(minutes=15)
    if u.netloc == "porssisahkovahti.fi":
        a, b = _bounds(date.fromisoformat(q["paiva"]), HEL)
        rows, t = [], a
        while t < b:
            rows.append({"alkaa": t.astimezone(HEL).isoformat(), "paattyy": (t + quarter).astimezone(HEL).isoformat(),
                         "hinta": 1.255 * FI / 10, "hinta_alv0": FI / 10})
            t += quarter
        return httpx.Response(200, json={"hinnat": rows})
    if u.netloc == "sahkotin.fi":
        t, b, rows = live.parse_iso(q["start"]), live.parse_iso(q["end"]), []
        while t < b:
            rows.append({"date": iso(t), "value": FI})
            t += quarter
        return httpx.Response(200, json={"prices": rows})
    if u.netloc == "dashboard.elering.ee":
        t, b, rows = live.parse_iso(q["start"]), live.parse_iso(q["end"]), []
        while t < b:
            rows.append({"timestamp": int(t.timestamp()), "price": EE})
            t += quarter
        return httpx.Response(200, json={"data": {"ee": rows}})
    zone = u.path[-8:-5].strip("_")
    y, md = u.path.split("/")[-2], u.path.split("/")[-1][:5]
    a, b = _bounds(date.fromisoformat(f"{y}-{md}"), live.BRU)
    step = timedelta(hours=1) if zone == "NO4" else quarter
    rows, t = [], a
    while t < b:
        rows.append({"EUR_per_kWh": (NO4 if zone == "NO4" else SE1) / 1000, "time_start": t.isoformat(), "time_end": (t + step).isoformat()})
        t += step
    return httpx.Response(200, content=json.dumps(rows))


@pytest.fixture()
def world(tmp_path, monkeypatch):
    monkeypatch.delenv("FINGRID_API_KEY", raising=False)
    monkeypatch.setattr(live, "utcnow", lambda: NOW)
    hours = 24 * 60
    bundle = {m: np.full(hours, 1000.0, "float32") for m in live.BUNDLED}
    bundle |= {"consumption_mw": np.full(hours, 9000.0, "float32"), "production_mw": np.full(hours, 7000.0, "float32")}
    bundle["weather"] = np.full((8, 3, hours), 5.0, "float32")
    np.savez(tmp_path / "grid.npz", t0=np.array("2026-10-23T00:00:00Z"), **bundle)
    s = LiveStore(tmp_path / "live", tmp_path / "grid.npz")
    asked, broken = [], set()
    s._http = httpx.Client(transport=httpx.MockTransport(lambda r: answer(r, asked, broken)))
    common.set_store(s)
    yield s, asked, broken
    common.set_store(None)


DAY = date(2026, 12, 15)


def test_a_market_day_from_permitted_sources_only(world):
    s, asked, _ = world
    e = market_scene.get_scene(DAY.isoformat())
    z = e["payload"]["zones"]
    assert set(z["FI"]["price"]) == {FI} and set(z["SE1"]["price"]) == {SE1} and set(z["NO4"]["price"]) == {NO4}
    assert z["FI"]["demand_mw"][0] == 9000 and None not in z["FI"]["model_price"]
    # Estonia feeds the model but is not shown, and the answer says so
    assert set(z["EE"]["price"]) == {None} and "EE" in e["payload"]["withheld_prices"]
    assert set(hourly(s, "da_price", "EE", *_bounds(DAY, HEL))) == {EE}
    assert "energy_charts" not in {x["id"] for x in e["sources"]} and not any("energy-charts" in a[0] for a in asked)
    assert "elering" not in {x["id"] for x in e["sources"]}
    assert any("porssisahkovahti.fi" in w for w in e["warnings"])  # credited, with a link


def test_nothing_complete_is_fetched_twice(world):
    s, asked, _ = world
    market_scene.get_scene(DAY.isoformat())
    n = len(asked)
    market_scene._prepared.cache_clear()
    market_scene.get_scene(DAY.isoformat())
    assert len(asked) == n
    assert sum(a[0] == "porssisahkovahti.fi" for a in asked) == 1


def test_a_year_is_one_request(world):
    s, asked, _ = world
    a, b = _bounds(date(2025, 12, 20), HEL)[0], _bounds(date(2026, 12, 19), HEL)[1]
    rows = s.observations("da_price", "FI", a, b)
    assert len(rows) == 365 * 96 and [x[0] for x in asked] == ["sahkotin.fi"]


def test_a_broken_source_is_replaced_or_leaves_a_gap(world):
    s, asked, broken = world
    broken |= {"porssisahkovahti.fi", "www.elprisetjustnu.se"}
    a, b = _bounds(DAY, HEL)
    assert {r["source_id"] for r in s.observations("da_price", "FI", a, b)} == {"sahkotin"}
    assert np.isnan(hourly(s, "da_price", "SE1", a, b)).all()
    n = len(asked)
    s.observations("da_price", "SE1", a, b)
    assert len(asked) == n  # a failing source is left alone for a while


def test_two_sources_for_one_hour_count_once(world):
    s, _, _ = world
    a, b = _bounds(DAY, HEL)
    s.ensure("da_price", "FI", a, b)
    s.upsert_observations(s._sahkotin([DAY]))
    assert set(hourly(s, "da_price", "FI", a, b)) == {FI}


def test_unpublished_days_are_not_asked_for(world, monkeypatch):
    s, asked, _ = world
    monkeypatch.setattr(live, "utcnow", lambda: datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
    a, b = _bounds(date(2026, 12, 23), HEL)
    assert s.observations("da_price", "FI", a, b) == [] and asked == []
    assert s.coverage("da_price", "FI")["last_interval_end_utc"] == iso(a)


def test_raw_prices_stop_at_two_days(world):
    a, _ = _bounds(DAY, HEL)
    assert market.get_prices(iso(a), iso(a + timedelta(days=2)))["payload"]["count"] == 192
    with pytest.raises(NordgridError) as e:
        market.get_prices(iso(a), iso(a + timedelta(days=3)))
    assert e.value.code == "FORBIDDEN"


def test_grid_data_ends_where_it_ends_without_a_key(world):
    s, _, _ = world
    assert s.last_grid_day() == date(2026, 12, 21)
    v = hourly(s, "consumption_mw", "FI", datetime(2026, 12, 21, 12, tzinfo=UTC), datetime(2026, 12, 22, 12, tzinfo=UTC), "fingrid")
    assert (v[:12] == 9000).all() and np.isnan(v[12:]).all()


def test_shipped_values_keep_their_publication_time(world):
    s, _, _ = world
    a = datetime(2026, 12, 1, 0, tzinfo=UTC)
    v = hourly(s, "consumption_mw", "FI", a, a + timedelta(hours=6), "fingrid", as_of=a + timedelta(hours=3))
    assert np.isfinite(v).tolist() == [True, True, False, False, False, False]  # public one hour after the hour ends
    assert src.fingrid_published("wind_forecast_da_mw", a, a + timedelta(hours=1))[0] == datetime(2026, 11, 30, 10, tzinfo=UTC)


def test_newer_grid_days_come_in_one_request(world, monkeypatch):
    s, _, _ = world
    calls = []
    monkeypatch.setenv("FINGRID_API_KEY", "test")
    monkeypatch.setattr(src, "fetch_fingrid_many", lambda store, metrics, a, b, http: calls.append((metrics, a, b)))
    a, b = datetime(2026, 12, 22, 0, tzinfo=UTC), datetime(2026, 12, 22, 14, tzinfo=UTC)
    for m in ("consumption_mw", "wind_generation_mw", "co2_consumed_g_per_kwh"):
        hourly(s, m, "FI", a, b, "fingrid")
    assert len(calls) == 1 and calls[0][0] == live.DAY
