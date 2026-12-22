"""The public entry point (api/index.py), run as the server would: no lightgbm, no keys, and here no network either.
Real data is what a visitor gets; the made-up demonstration only when asked for."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from nordgrid.forecast.models import TreeModel

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = """
import json, sys
sys.modules["lightgbm"] = sys.modules["pyarrow"] = None  # not installed on the demo server
sys.path.insert(0, "api")
import httpx
def refuse(self, request): raise httpx.ConnectError("no network in tests", request=request)
httpx.HTTPTransport.handle_request = refuse
from index import app
from fastapi.testclient import TestClient
demo = {"data": "demo"}
with TestClient(app) as c:
    out = {
        "real": c.get("/v1/health").json(),
        "real_scene": c.get("/v1/market/scene", params={"day": "2026-04-02"}).json(),
        "real_forecast": c.get("/v1/grid/forecast", params={"task": "demand", "day": "2026-04-02"}).json(),
        "bulk": c.get("/v1/market/prices", params={"start": "2026-04-01T00:00:00Z", "end": "2026-05-01T00:00:00Z"}).json(),
        "health": c.get("/v1/health", params=demo).json(),
        "prices": c.get("/v1/market/prices", params={"start": "2026-04-02T00:00:00Z", "end": "2026-04-03T00:00:00Z", **demo}).json(),
        "market": c.get("/v1/market/scene", params={"day": "2026-04-02", **demo}).json(),
        "forecast": c.get("/v1/grid/forecast", params={"task": "demand", "day": "2026-04-02", **demo}).json(),
        "scene": c.post("/v1/scenes", params=demo, json={"profile": {}, "day": "2026-04-02", "run": True}).json(),
        "private": c.get("/v1/alerts").status_code,
    }
print("RESULT" + json.dumps(out))
"""


def test_public_entry_point_serves_real_data_and_demo_only_on_request(tmp_path):
    r = subprocess.run(
        [sys.executable, "-c", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=55, encoding="utf-8"
    )
    assert "RESULT" in r.stdout, r.stderr[-2000:]
    out = json.loads(r.stdout.split("RESULT", 1)[1])
    assert out["health"]["synthetic_prices"] is True and out["health"]["data"]["kind"] == "demo"
    assert out["real"]["synthetic_prices"] is False and out["real"]["data"]["kind"] == "real"
    # without its price sources the site says so; it never falls back to made-up prices
    assert out["real_scene"]["error"]["code"] == "UNAVAILABLE"
    # shipped history: Fingrid and Open-Meteo, real numbers
    assert min(out["real_forecast"]["payload"]["p50"]) > 5000
    assert {s["id"] for s in out["real_forecast"].get("sources", [])} <= {"fingrid", "open_meteo"}
    assert out["bulk"]["error"]["code"] == "FORBIDDEN"
    for k in ("prices", "market", "forecast", "scene"):
        assert out[k]["status"] == "ok", (k, out[k])
        assert out[k]["warnings"][0].startswith("Demo data"), k
        assert {s["id"] for s in out[k]["sources"]} <= {"synthetic"}, k  # no real provider is credited
    assert out["forecast"]["payload"]["p50"][0] is not None
    assert out["private"] == 403


def test_tree_reader_equals_lightgbm(tmp_path):
    lgb = pytest.importorskip("lightgbm")
    rng = np.random.default_rng(3)
    x = rng.normal(size=(600, 4))
    x[rng.random(x.shape) < 0.1] = np.nan
    x[:, 3] = rng.integers(0, 5, 600)  # a column without gaps: LightGBM learns no missing rule for it
    y = np.nan_to_num(x[:, 0]) * 2 + np.isnan(x[:, 1]) + x[:, 3] + rng.normal(size=600)
    b = lgb.train({"objective": "l1", "verbose": -1, "num_threads": 1}, lgb.Dataset(x, y), num_boost_round=40)
    b.save_model(str(tmp_path / "m.txt"))
    x[::7, 3] = np.nan
    assert np.array_equal(TreeModel((tmp_path / "m.txt").read_text()).predict(x), b.predict(x))


def test_tree_reader_refuses_what_it_cannot_read():
    with pytest.raises(ValueError):
        TreeModel("not a model")
    with pytest.raises(ValueError):
        TreeModel("\nTree=0\nnum_leaves=2\nnum_cat=1\n")
