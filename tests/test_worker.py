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


@pytest.mark.parametrize(
    ("covered_to", "now", "last_ok_h", "due"),
    [
        ("2026-12-22T23:00:00Z", "2026-12-22T08:00:00Z", 1, False),  # today complete, tomorrow not out yet
        ("2026-12-22T23:00:00Z", "2026-12-22T12:00:00Z", 1, True),  # 13:00 CET: tomorrow can be out
        ("2026-12-23T23:00:00Z", "2026-12-22T12:00:00Z", 1, False),
        ("2026-12-23T23:00:00Z", "2026-12-22T20:00:00Z", 7, True),  # look for corrections
        (None, "2026-12-22T08:00:00Z", 1, True),
    ],
)
def test_prices_are_requested_only_when_something_can_be_new(monkeypatch, covered_to, now, last_ok_h, due):
    from nordgrid.data.store import parse_iso

    n = parse_iso(now)
    monkeypatch.setattr(worker, "_last_ok", lambda st, j: n - timedelta(hours=last_ok_h))
    assert worker._prices_due(_Store(covered_to and parse_iso(covered_to)), "FI", n) is due
