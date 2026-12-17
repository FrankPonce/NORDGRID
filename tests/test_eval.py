"""Continuous evaluation engine: leakage, immutability, scoring, hash chain, DST targets."""

from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from nordgrid.data.sources import _parse_entsoe_a44, da_gate_closure
from nordgrid.eval import engine
from nordgrid.eval.models import B01_MODELS

BRU = ZoneInfo("Europe/Brussels")


def test_delivery_targets_dst():
    assert len(engine.delivery_targets(date(2026, 3, 29))) == 92
    assert len(engine.delivery_targets(date(2026, 10, 25))) == 100
    assert len(engine.delivery_targets(date(2025, 3, 30))) == 23  # hourly MTU before Oct 2025


def test_history_is_point_in_time(store):
    origin = datetime.combine(date(2026, 3, 14), time(10), BRU).astimezone(UTC)
    h = engine.load_history(store, origin)
    target_day_start = datetime.combine(date(2026, 3, 15), time(0), BRU).astimezone(UTC)
    assert max(h.ends) <= target_day_start  # D+1 prices (published 13:00 CET) are invisible at 10:00


def test_backtest_score_and_immutability(store):
    engine.register_models(store)
    counts = engine.run_backtest(store, date(2026, 3, 10), date(2026, 3, 16))
    assert counts["naive_1d"] == 7 * 96
    assert counts.get("fundamental_v1", 0) == 0
    again = engine.run_backtest(store, date(2026, 3, 10), date(2026, 3, 16))
    assert again == {}  # never overwritten
    n = engine.score_outstanding(store)
    assert n == sum(counts.values())
    lb = engine.leaderboard(store, "backtest")
    # store-backed models (fundamental) need Fingrid inputs the synthetic test store lacks: they abstain, never guess
    assert {m["model"] for m in lb["models"]} == {m.name for m in B01_MODELS if not m.needs_store}
    assert engine.leaderboard(store, "prospective")["models"] == []  # tracks never merged
    with store.connect() as c, pytest.raises(sqlite3.DatabaseError):
        c.execute("UPDATE predictions SET value = 0 WHERE id = 1")
    with store.connect() as c, pytest.raises(sqlite3.DatabaseError):
        c.execute("DELETE FROM predictions")
    assert engine.verify_chain(store)["ok"]


def test_naive_1d_equals_previous_day(store):
    engine.register_models(store)
    engine.run_backtest(store, date(2026, 3, 12), date(2026, 3, 12))
    with store.connect() as c:
        p = c.execute(
            "SELECT value, target_start_utc FROM predictions WHERE model='naive_1d' ORDER BY id LIMIT 1"
        ).fetchone()
    t = datetime.fromisoformat(p["target_start_utc"].replace("Z", "+00:00"))
    prev = store.observations(
        "da_price", "FI", t - timedelta(days=1), t - timedelta(days=1) + timedelta(minutes=15)
    )
    assert p["value"] == pytest.approx(prev[0]["value"])


def test_prospective_respects_deadline(store):
    engine.register_models(store)
    late = datetime.combine(date(2026, 3, 20), time(12, 30), BRU).astimezone(UTC)
    assert engine.run_prospective(store, now=late) == []
    with store.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM missed_origins").fetchone()[0] == len(B01_MODELS)
    with pytest.raises(ValueError):
        engine.commit_predictions(
            store, "backtest", B01_MODELS[0], da_gate_closure(date(2026, 3, 21)), date(2026, 3, 21)
        )


def test_entsoe_a03_parser():
    # Hand-written XML in the documented A44 shape (not real data); A03 omits repeated values.
    xml = b"""<Publication_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3">
    <TimeSeries><curveType>A03</curveType><Period><timeInterval><start>2026-03-09T23:00Z</start>
    <end>2026-03-10T00:00Z</end></timeInterval><resolution>PT15M</resolution>
    <Point><position>1</position><price.amount>10.5</price.amount></Point>
    <Point><position>3</position><price.amount>-2</price.amount></Point></Period></TimeSeries>
    </Publication_MarketDocument>"""
    rows = _parse_entsoe_a44(xml)
    assert [r[2] for r in rows] == [10.5, 10.5, -2.0, -2.0]


def test_negative_zero_is_canonical_and_legacy_rows_verify(store):
    """-0.0 must hash like the 0.0 SQLite stores; rows hashed with '-0.0' before the fix still verify (counted)."""
    import hashlib
    import json

    from nordgrid.eval import engine

    keys = (
        "benchmark",
        "track",
        "model",
        "model_version",
        "origin_utc",
        "issued_at",
        "deadline_utc",
        "target_start_utc",
        "target_end_utc",
        "horizon_h",
        "value",
        "unit",
        "input_hash",
    )
    row = dict(
        zip(
            keys,
            (
                "B01_fi_da_price",
                "backtest",
                "m",
                "1",
                "2026-01-01T09:00:00Z",
                "2026-01-01T09:00:00Z",
                "2026-01-01T11:00:00Z",
                "2026-01-02T00:00:00Z",
                "2026-01-02T01:00:00Z",
                15.0,
                -0.0,
                "EUR/MWh",
                "x",
            ),
            strict=True,
        )
    )
    legacy = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()  # the old, buggy form
    with store.connect() as c:
        c.execute(
            "INSERT INTO predictions (benchmark, track, model, model_version, origin_utc, issued_at, deadline_utc, "
            "target_start_utc, target_end_utc, horizon_h, value, unit, input_hash, compute_ms, prev_hash, row_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (*row.values(), 0.0, None, legacy),
        )
    v = engine.verify_chain(store)
    assert v["ok"] and v["legacy_negative_zero"] == 1
    assert round((-0.0), 6) + 0.0 == 0.0 and json.dumps(round((-0.0), 6) + 0.0) == "0.0"
