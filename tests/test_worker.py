"""The worker catches up after the machine was off, without refetching hindsight."""

from datetime import timedelta

import pytest

from nordgrid.data.store import iso, utcnow
from nordgrid.eval import worker


class _Store:
    def __init__(self, end):
        self.end = end

    def coverage(self, metric, zone):
        return {"last_interval_end_utc": self.end and iso(self.end)}


@pytest.mark.parametrize(
    ("gap", "expected"),
    [
        (timedelta(hours=1), timedelta(hours=6)),
        (timedelta(days=5), timedelta(days=5)),
        (timedelta(days=90), timedelta(days=31)),
    ],
)
def test_resume_starts_at_the_gap_within_the_cap(gap, expected):
    now = utcnow()
    start = worker._resume(_Store(now - gap), "x", "FI", now - timedelta(hours=6), timedelta(days=31))
    assert abs(start - (now - expected)) < timedelta(seconds=5)


def test_resume_without_history_uses_the_default():
    d = utcnow() - timedelta(hours=6)
    assert worker._resume(_Store(None), "x", "FI", d, timedelta(days=31)) == d


def test_forecast_datasets_are_never_fetched_into_the_past(monkeypatch):
    from nordgrid.data import sources as src

    seen = {}
    old = utcnow() - timedelta(days=9)
    store = _Store(old)
    monkeypatch.setenv("FINGRID_API_KEY", "test")
    monkeypatch.setattr(src, "fetch_fingrid", lambda st, m, a, b, h: seen.__setitem__(m, a))
    monkeypatch.setattr(worker, "_job", lambda st, name, fn: fn() if name.startswith("fingrid_") else None)
    monkeypatch.setattr(worker, "_last_ok", lambda st, j: utcnow())
    worker.tick(store)
    for m, (_, _, kind) in src.FINGRID_DATASETS.items():
        age = utcnow() - seen[m]
        assert (age < timedelta(hours=7)) == (kind == "forecast"), m
