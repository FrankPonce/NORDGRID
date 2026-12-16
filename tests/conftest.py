"""Test fixtures. Prices here are SYNTHETIC fixtures (source 'synthetic'), never real market data."""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import pytest

from nordgrid.data.store import Store
from nordgrid.devtools.fixtures import fixture_price, seed_prices  # noqa: F401  (re-exported for tests)
from nordgrid.services import common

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

