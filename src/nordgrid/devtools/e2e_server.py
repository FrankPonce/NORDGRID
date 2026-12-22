"""Throwaway API for browser tests: a temporary store with synthetic fixture prices (March 2026) + the web build.

uv run python -m nordgrid.devtools.e2e_server --port 8020
"""

from __future__ import annotations

import argparse
import os
import tempfile
from datetime import date
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8020)
    a = ap.parse_args()
    scratch = Path(__file__).resolve().parents[3] / "data" / "tmp"  # beside the repo, not on the system drive
    scratch.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="nordgrid-e2e-", dir=scratch))
    os.environ["NORDGRID_DATA_DIR"] = str(tmp)
    os.environ["NORDGRID_LOG_DIR"] = str(tmp / "logs")
    os.environ["NORDGRID_SYNTHETIC_DATA"] = "1"
    os.environ.setdefault("NORDGRID_COMPUTE_PER_MIN", "1000")
    from ..services import common

    common.set_store(seed_demo(tmp))
    import uvicorn

    from ..api.app import app

    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning", access_log=False)


def seed_demo(tmp: Path):
    """The whole made-up data set: also what the public demo ships (tools/build_demo_data.py)."""
    from ..data.store import Store
    from .fixtures import seed_fi_day, seed_prices, seed_reserve

    store = Store(tmp)
    seed_prices(store, date(2026, 3, 1), date(2026, 4, 3))
    seed_reserve(store, date(2026, 2, 20), date(2026, 4, 3))
    seed_fi_day(store, date(2026, 4, 2))  # synthetic Fingrid + neighbour series for the market map
    _train_tiny_forecaster(store, tmp)  # synthetic T18 inputs + a small model, so the Tomorrow view has data
    return store


def _train_tiny_forecaster(store, tmp: Path) -> None:
    from datetime import UTC, datetime, timedelta

    import numpy as np

    from ..forecast import features as F
    from ..forecast import models as M
    from .fixtures import seed_forecast_inputs

    # seeded with or without lightgbm: these series also feed the market scenarios, whose results must not depend on it
    seed_forecast_inputs(store, date(2026, 2, 1), date(2026, 4, 8))
    try:
        import lightgbm  # noqa: F401
    except ImportError:
        return  # the Tomorrow view then shows "no trained model"
    s = F.load_series(store, datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 4, 8, tzinfo=UTC))
    for task, extra, name in (
        ("demand", ["tso"], "t18_demand"),
        ("solar", ["solar_da"], "t18_solar"),
    ):
        feats = (F.DEMAND_FEATURES if task == "demand" else F.SOLAR_FEATURES) + extra
        rows = [r for d in range(30) for r in F.rows_for_day(s, date(2026, 2, 25) + timedelta(days=d), task)]
        y = np.array([r["y"] for r in rows])
        M.GBM(feats, {"n_estimators": 60}).fit(rows, y).save(tmp / "models" / name)
    os.environ["NORDGRID_MODEL_DIR"] = str(tmp / "models")


if __name__ == "__main__":
    main()
