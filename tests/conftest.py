"""Test fixtures. Prices here are SYNTHETIC fixtures (source 'synthetic'), never real market data."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from nordgrid.data.store import Store, iso
from nordgrid.services import common

BRU = ZoneInfo("Europe/Brussels")


def fixture_price(t: datetime) -> float:
    """Deterministic synthetic price with a daily cycle and a negative dip around 13:00 UTC."""
    h = t.hour + t.minute / 60
    p = 60 + 45 * math.sin(2 * math.pi * (h - 9) / 24) + 10 * math.sin(2 * math.pi * t.toordinal() / 7)
    if 12 <= h < 14:
        p = -15.0
    return round(p, 2)


def seed_prices(store: Store, start: date, end: date, step_min: int = 15) -> None:
    t = datetime.combine(start, time(0), BRU).astimezone(UTC)
    stop = datetime.combine(end, time(0), BRU).astimezone(UTC)
    rows = []
    while t < stop:
        e = t + timedelta(minutes=step_min)
        day = t.astimezone(BRU).date()
        pub = datetime.combine(day - timedelta(days=1), time(13), BRU).astimezone(UTC)
        rows.append({"source_id": "synthetic", "metric": "da_price", "zone": "FI", "interval_start_utc": iso(t),
                     "interval_end_utc": iso(e), "value": fixture_price(t), "unit": "EUR/MWh", "published_at": iso(pub),
                     "published_at_basis": "auction_rule", "ingested_at": iso(pub), "payload_sha256": None})
        t = e
    store.upsert_observations(rows)


@pytest.fixture()
def store(tmp_path):
    s = Store(tmp_path / "data")
    seed_prices(s, date(2026, 3, 1), date(2026, 4, 3))
    seed_prices(s, date(2026, 10, 20), date(2026, 10, 28))
    common.set_store(s)
    yield s
    common.set_store(None)
