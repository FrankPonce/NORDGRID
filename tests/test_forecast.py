"""T18 forecasting: point-in-time features (leakage test), calendar, baselines, metrics."""

from __future__ import annotations

import math
import shutil
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from nordgrid.data.store import Store
from nordgrid.devtools.fixtures import seed_forecast_inputs, seed_prices
from nordgrid.forecast import features as F
from nordgrid.forecast import models as M

DAYS = [
    date(2026, 3, 20),
    date(2026, 3, 29),
    date(2026, 3, 30),
    date(2026, 4, 2),
]  # incl. the DST switch (29 Mar)
NOT_FEATURES = {"y", "sites", "day", "t_utc"}  # target and metadata, never model inputs


@pytest.fixture(scope="module")
def seeded_archive(tmp_path_factory):
    """Seeding takes seconds; build the archive once and give every test its own copy."""
    root = tmp_path_factory.mktemp("seed") / "data"
    s = Store(root)
    seed_prices(s, date(2026, 3, 1), date(2026, 4, 3))
    seed_forecast_inputs(s, date(2026, 2, 1), date(2026, 4, 6))
    return root


@pytest.fixture()
def fc_store(store, seeded_archive):
    shutil.copytree(seeded_archive, store.data_dir, dirs_exist_ok=True)
    return store


@pytest.mark.parametrize("task", ["demand", "solar"])
def test_features_equal_their_point_in_time_reconstruction(fc_store, task):
    """Rows built from the full archive must equal rows built from what was published at the origin.
    Any feature that uses information from after 12:00 Helsinki on D-1 makes these differ."""
    full = F.load_series(fc_store, datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 4, 6, tzinfo=UTC))
    for day in DAYS:
        a = F.rows_for_day(full, day, task)
        b = F.rows_for_day(F.series_as_of(fc_store, day), day, task)
        assert len(a) == len(b) == (23 if day == date(2026, 3, 29) else 24)
        for ra, rb in zip(a, b, strict=True):
            for k in ra.keys() - NOT_FEATURES:
                va, vb = ra[k], rb[k]
                assert (math.isnan(va) and math.isnan(vb)) or va == pytest.approx(vb), (
                    day,
                    ra["t_utc"],
                    k,
                    va,
                    vb,
                )
        # and the target is genuinely unknown at the origin
        assert all(math.isnan(r["y"]) for r in b)


def test_a_leaky_feature_would_be_caught(fc_store):
    """Sanity check of the test itself: yesterday-afternoon demand (published after the origin) differs."""
    day = DAYS[0]
    full = F.load_series(fc_store, datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 4, 6, tzinfo=UTC))
    pit = F.series_as_of(fc_store, day)
    t = F.origin_of(day) + timedelta(hours=3)
    assert not math.isnan(full.at(full.demand, full.idx(t))) and math.isnan(pit.at(pit.demand, pit.idx(t)))


def test_finnish_holidays():
    h = F.holidays(2026)
    assert {date(2026, 4, 3), date(2026, 4, 5), date(2026, 4, 6)} <= h  # Good Friday, Easter, Easter Monday
    assert {date(2026, 6, 19), date(2026, 6, 20)} <= h  # Midsummer Eve (Fri) and Day (Sat)
    assert date(2026, 10, 31) in h and date(2026, 5, 14) in h  # All Saints' (Sat), Ascension
    assert date(2026, 12, 6) in h and date(2026, 3, 10) not in h


def test_solar_elevation_is_plausible():
    noon = F.solar_elevation_deg(datetime(2026, 6, 21, 10, 0, tzinfo=UTC))  # ~local solar noon at 25E
    midnight = F.solar_elevation_deg(datetime(2026, 12, 21, 22, 0, tzinfo=UTC))
    assert 48 < noon < 54 and midnight < -40


def test_ridge_recovers_a_linear_signal_and_metrics():
    rng = np.random.default_rng(0)
    rows = [
        {"hour": h % 24, "a": float(x), "b": float(z)} for h, (x, z) in enumerate(rng.normal(size=(500, 2)))
    ]
    y = np.array([3 * r["a"] - 2 * r["b"] + (r["hour"] == 5) * 4 for r in rows])
    p = M.Ridge(["a", "b"], alpha=0.01).fit(rows, y).predict(rows)
    assert np.max(np.abs(p - y)) < 0.05
    m = M.metrics(y, y + 1, y - 1, y + 2)
    assert m["mae"] == 1 and m["coverage_80"] == 1 and m["mean_width_80"] == 3
    assert M.pinball(np.array([0.0]), np.array([1.0]), 0.9) == pytest.approx(0.1)


def test_gbm_quantiles_do_not_cross():
    pytest.importorskip("lightgbm")
    rng = np.random.default_rng(1)
    rows = [{"hour": i % 24, "x": float(v)} for i, v in enumerate(rng.normal(size=400))]
    y = np.array([r["x"] * 2 + rng.normal() for r in rows])
    p = M.GBM(["hour", "x"], {"n_estimators": 60}).fit(rows, y).predict(rows)
    assert np.all(p["q10"] <= p["q90"])


# ---------------------------------------------------------------- live service + B03 ledger
@pytest.fixture()
def trained(fc_store, tmp_path, monkeypatch):
    pytest.importorskip("lightgbm")
    from nordgrid.services import forecast as svc

    s = F.load_series(fc_store, datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 4, 6, tzinfo=UTC))
    rows = [r for d in range(25) for r in F.rows_for_day(s, date(2026, 2, 20) + timedelta(days=d), "demand")]
    y = np.array([r["y"] for r in rows])
    M.GBM(F.DEMAND_FEATURES + ["tso"], {"n_estimators": 40}).fit(rows, y).save(
        tmp_path / "models" / "t18_demand"
    )
    monkeypatch.setenv("NORDGRID_MODEL_DIR", str(tmp_path / "models"))
    svc._load_model.cache_clear()
    yield fc_store
    svc._load_model.cache_clear()


def test_grid_forecast_service_rest_and_mcp_agree(trained):
    import asyncio

    from fastapi.testclient import TestClient
    from test_services import _mcp_json

    from nordgrid.api.app import app
    from nordgrid.mcp import server as mcp_server

    rest = TestClient(app).get("/v1/grid/forecast", params={"task": "demand", "day": "2026-03-25"}).json()
    p = rest["payload"]
    assert len(p["p50"]) == 24 and all(lo <= hi for lo, hi in zip(p["p10"], p["p90"], strict=True))
    assert p["inputs_as_of_utc"] == p["origin_utc"] and not p["early"]
    assert rest["data_status"] == "forecast" and p["fingrid_forecast"][0] is not None
    mcp = _mcp_json(asyncio.run(mcp_server.server.call_tool("grid_get_forecast", {"day": "2026-03-25"})))
    assert mcp["payload"]["p50"] == p["p50"]


def test_b03_ledger_backtest_prospective_window_and_scoring(trained):
    from nordgrid.eval import demand, engine

    n = demand.run_backtest(trained, date(2026, 3, 24), date(2026, 3, 26))
    assert n == 3 * 24 * len(demand.MODELS)
    assert demand.run_backtest(trained, date(2026, 3, 24), date(2026, 3, 26)) == 0  # never overwritten
    with pytest.raises(ValueError):  # a late prospective commit is refused
        demand.commit(
            trained, "prospective", date(2026, 3, 25), F.origin_of(date(2026, 3, 25)) + timedelta(hours=2)
        )
    assert demand.score(trained) == n
    board = engine.leaderboard(trained, "backtest", demand.B03)
    assert {m["model"] for m in board["models"]} == set(demand.MODELS)
    assert engine.verify_chain(trained)["ok"]


def test_residual_mode_extrapolates_with_its_base():
    """Trees cannot predict beyond the training range; residual mode (y - base) can, via the base."""
    pytest.importorskip("lightgbm")
    rng = np.random.default_rng(2)
    rows = [{"hour": i % 24, "b": float(v)} for i, v in enumerate(rng.uniform(5000, 13000, 600))]
    y = np.array([r["b"] + 50 for r in rows])
    out = [{"hour": 3, "b": 16000.0}]  # far above anything seen in training
    plain = M.GBM(["hour", "b"], {"n_estimators": 80}).fit(rows, y).predict(out)["p50"][0]
    resid = M.GBM(["hour", "b"], {"n_estimators": 80}, base="b").fit(rows, y).predict(out)["p50"][0]
    assert plain < 13200 and abs(resid - 16050) < 30


def test_save_load_round_trip_keeps_residual_mode(tmp_path):
    """Regression: the card once dropped `base`, so a residual model reloaded as a direct one (~0 MW forecasts)."""
    pytest.importorskip("lightgbm")
    rng = np.random.default_rng(3)
    rows = [{"hour": i % 24, "b": float(v)} for i, v in enumerate(rng.uniform(5000, 13000, 300))]
    y = np.array([r["b"] + 50 for r in rows])
    g = M.GBM(["hour", "b"], {"n_estimators": 40}, base="b").fit(rows, y)
    g.save(tmp_path / "m")
    again = M.GBM.load(tmp_path / "m")
    assert again.base == "b"
    assert np.allclose(again.predict(rows[:5])["p50"], g.predict(rows[:5])["p50"])


def test_retracted_versions_leave_the_leaderboard_but_stay_in_the_ledger(trained):
    from nordgrid.eval import demand, engine

    demand.run_backtest(trained, date(2026, 3, 24), date(2026, 3, 24))
    demand.score(trained)
    version = engine.leaderboard(trained, "backtest", demand.B03)["models"][0]["model_version"]
    model = engine.leaderboard(trained, "backtest", demand.B03)["models"][0]["model"]
    engine.retract(trained, demand.B03, model, version, "test retraction")
    board = engine.leaderboard(trained, "backtest", demand.B03)
    assert all((m["model"], m["model_version"]) != (model, version) for m in board["models"])
    assert board["retracted"][0]["reason"] == "test retraction"
    assert engine.verify_chain(trained)["ok"]
    with trained.connect() as c, pytest.raises(Exception, match="append-only"):
        c.execute("DELETE FROM retractions")


def test_hours_without_inputs_get_no_forecast(trained, monkeypatch):
    """Regression: with only the calendar to go on, the model gave every hour the same invented figure."""
    from nordgrid.services import forecast as svc

    real = svc.F.rows_for_day

    def blank_first_three(*a):
        rows = real(*a)
        return [{k: v if k in svc.CALENDAR or k == "t_utc" else None for k, v in r.items()} for r in rows[:3]] + rows[3:]

    monkeypatch.setattr(svc.F, "rows_for_day", blank_first_three)
    out = svc.forecast_day("demand", date(2026, 3, 28))
    for band in ("p10", "p50", "p90"):
        assert out[band][:3] == [None] * 3
        assert all(v is not None for v in out[band][3:])


@pytest.mark.parametrize("task", ["demand", "solar"])
def test_calibration_only_widens_the_range_and_reports_its_own_record(task):
    from nordgrid.services import forecast as S

    p = {"p50": np.array([0.0, 1.0]), "q10": np.array([0.0, 0.6]), "q90": np.array([0.0, 1.5])}
    w = S._widen(task, p)
    assert (w["q10"] <= p["q10"]).all() and (w["q90"] >= p["q90"]).all() and w["p50"] is p["p50"]
    if task == "solar":  # in proportion to the model's own range: next to nothing at night
        assert w["q90"][0] < 0.001 < w["q90"][1] - p["q90"][1]
    rec = S._record(task)
    assert rec["coverage_80"][rec["deployed"]] > rec["range_calibration"]["coverage_before"]
