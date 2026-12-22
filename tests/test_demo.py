"""The public demo entry point (api/index.py), run as the server would: made-up data only, no lightgbm, no keys."""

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
from index import app
from fastapi.testclient import TestClient
with TestClient(app) as c:
    out = {
        "health": c.get("/v1/health").json(),
        "prices": c.get("/v1/market/prices", params={"start": "2026-04-02T00:00:00Z", "end": "2026-04-03T00:00:00Z"}).json(),
        "market": c.get("/v1/market/scene", params={"day": "2026-04-02"}).json(),
        "forecast": c.get("/v1/grid/forecast", params={"task": "demand", "day": "2026-04-02"}).json(),
        "scene": c.post("/v1/scenes", json={"profile": {}, "day": "2026-04-02", "run": True}).json(),
        "private": c.get("/v1/alerts").status_code,
    }
print("RESULT" + json.dumps(out))
"""


def test_demo_entry_point_serves_only_made_up_data(tmp_path):
    r = subprocess.run(
        [sys.executable, "-c", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=55, encoding="utf-8"
    )
    assert "RESULT" in r.stdout, r.stderr[-2000:]
    out = json.loads(r.stdout.split("RESULT", 1)[1])
    assert out["health"]["synthetic_prices"] is True
    for k in ("prices", "market", "forecast", "scene"):
        assert out[k]["status"] == "ok", (k, out[k])
        assert out[k]["warnings"][0].startswith("Demo server"), k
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
