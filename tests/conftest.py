"""Test fixtures. Prices here are SYNTHETIC fixtures (source 'synthetic'), never real market data."""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from nordgrid.data.store import Store
from nordgrid.devtools.fixtures import fixture_price, seed_prices  # noqa: F401  (re-exported for tests)
from nordgrid.services import common

if sys.platform == "win32":  # temp files on the repo's drive: the system drive may be full
    _scratch = Path(__file__).resolve().parents[1] / "data" / "tmp"
    _scratch.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = tempfile.tempdir = str(_scratch)

BRU = ZoneInfo("Europe/Brussels")


@pytest.fixture()
def store(tmp_path):
    s = Store(tmp_path / "data")
    seed_prices(s, date(2026, 3, 1), date(2026, 4, 3))
    seed_prices(s, date(2026, 10, 20), date(2026, 10, 28))
    common.set_store(s)
    yield s
    from nordgrid.services import jobs

    jobs.cancel_all()  # jobs are pinned to this temp store and stop at the next checkpoint
    common.set_store(None)


@pytest.fixture()
def seed_fi_day(store):
    """Seed SYNTHETIC Fingrid series (32 days back) and neighbour prices so the Finland model can run on `day`."""
    from nordgrid.devtools.fixtures import seed_fi_day as _seed_fi_day

    return lambda day: _seed_fi_day(store, day)
