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
    tmp = Path(tempfile.mkdtemp(prefix="nordgrid-e2e-"))
    os.environ["NORDGRID_DATA_DIR"] = str(tmp)
    os.environ["NORDGRID_LOG_DIR"] = str(tmp / "logs")
    os.environ.setdefault("NORDGRID_COMPUTE_PER_MIN", "1000")
    from ..data.store import Store
    from ..services import common
    from .fixtures import seed_fi_day, seed_prices

    store = Store(tmp)
    seed_prices(store, date(2026, 3, 1), date(2026, 4, 3))
    seed_fi_day(store, date(2026, 4, 2))  # synthetic Fingrid + neighbour series for the market map
    common.set_store(store)
    import uvicorn

    from ..api.app import app

    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
