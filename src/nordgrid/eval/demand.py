"""Benchmark B03 (FI demand, day-ahead) on the immutable prediction ledger.

Same `predictions` table and hash chain as B01; separate tracks. Models: the T18 LightGBM (p50), Fingrid's own
day-ahead forecast (dataset 165, published 12:00 Helsinki D-1) and naive_7d. Origin 12:00 Helsinki on D-1;
prospective rows must be committed within an hour of the origin (deadline = origin + 1 h), so a late worker
cannot quietly peek at more data. Scored against Fingrid 124 hourly means once published.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import UTC, date, datetime, timedelta

import numpy as np

from ..data.store import Store, iso, utcnow
from ..domain.fi_market import hourly
from ..forecast import features as F
from ..forecast import models as M
from .engine import _last_hash

B03 = "B03_fi_demand"
COMMIT_WINDOW = timedelta(hours=1)
MODELS = ("lightgbm_t18", "fingrid_tso", "naive_7d")


def _predict(store: Store, day: date, as_of: datetime) -> tuple[list[dict], dict[str, np.ndarray], str]:
    from ..services.forecast import _model

    s = F.series_as_of(store, day) if as_of >= F.origin_of(day) else None
    if s is None:
        raise ValueError("B03 commits only at or after the origin")
    rows = F.rows_for_day(s, day, "demand")
    gbm, version = _model("demand")
    return (
        rows,
        {
            "lightgbm_t18": gbm.predict(rows)["p50"],
            "fingrid_tso": np.array([r["tso"] for r in rows], dtype=float),
            "naive_7d": M.naive(rows, "demand"),
        },
        version,
    )


def commit(store: Store, track: str, day: date, now: datetime | None = None) -> dict:
    origin = F.origin_of(day)
    deadline = origin + COMMIT_WINDOW
    issued = now or utcnow()
    if track == "prospective" and not (origin <= issued < deadline):
        raise ValueError("prospective B03 predictions are committed between the origin and origin + 1 h")
    t0 = time.perf_counter()
    rows, preds, version = _predict(store, day, origin)
    cm = (time.perf_counter() - t0) * 1000 / max(1, len(rows))
    ih = hashlib.sha256(
        json.dumps(
            [{k: v for k, v in r.items() if k not in ("y",)} for r in rows], sort_keys=True, default=str
        ).encode()
    ).hexdigest()
    n = 0
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        prev = _last_hash(c)
        for name, vals in preds.items():
            for r, v in zip(rows, vals, strict=True):
                if v is None or not math.isfinite(v):
                    continue
                s = datetime.fromisoformat(r["t_utc"].replace("Z", "+00:00"))
                row = {
                    "benchmark": B03,
                    "track": track,
                    "model": name,
                    "model_version": version if name == "lightgbm_t18" else "1",
                    "origin_utc": iso(origin),
                    "issued_at": iso(issued),
                    "deadline_utc": iso(deadline),
                    "target_start_utc": iso(s),
                    "target_end_utc": iso(s + timedelta(hours=1)),
                    "horizon_h": round((s - origin).total_seconds() / 3600, 4),
                    "value": round(float(v), 3) + 0.0,
                    "unit": "MW",
                    "input_hash": ih,
                }
                rh = hashlib.sha256(((prev or "") + json.dumps(row, sort_keys=True)).encode()).hexdigest()
                cur = c.execute(
                    "INSERT OR IGNORE INTO predictions (benchmark, track, model, model_version, origin_utc, issued_at, "
                    "deadline_utc, target_start_utc, target_end_utc, horizon_h, value, unit, input_hash, compute_ms, "
                    "prev_hash, row_hash) VALUES (:benchmark,:track,:model,:model_version,:origin_utc,:issued_at,"
                    ":deadline_utc,:target_start_utc,:target_end_utc,:horizon_h,:value,:unit,:input_hash,:cm,:prev,:rh)",
                    {**row, "cm": cm, "prev": prev, "rh": rh},
                )
                if cur.rowcount:
                    n += 1
                    prev = rh
        c.execute("COMMIT")
    return {"benchmark": B03, "day": day.isoformat(), "track": track, "inserted": n}


def _has(store: Store, track: str, day: date) -> bool:
    """True if the *current* LightGBM version already has this day (a retracted version does not count)."""
    from ..services.forecast import _model

    version = _model("demand")[1]
    first = F.delivery_hours(day)[0]
    with store.connect() as c:
        return (
            c.execute(
                "SELECT 1 FROM predictions WHERE benchmark=? AND track=? AND target_start_utc=? AND model=? "
                "AND model_version=? LIMIT 1",
                (B03, track, iso(first), "lightgbm_t18", version),
            ).fetchone()
            is not None
        )


def run_prospective(store: Store, now: datetime | None = None) -> dict | None:
    now = now or utcnow()
    day = now.astimezone(F.HEL).date() + timedelta(days=1)
    o = F.origin_of(day)
    if o <= now < o + COMMIT_WINDOW and not _has(store, "prospective", day):
        return commit(store, "prospective", day, now)
    return None


def run_backtest(store: Store, start: date, end: date) -> int:
    n, d = 0, start
    while d <= end:
        if not _has(store, "backtest", d):
            n += commit(store, "backtest", d, F.origin_of(d))["inserted"]
        d += timedelta(days=1)
    return n


def score(store: Store) -> int:
    """Score unscored B03 rows against published hourly demand (Fingrid 124)."""
    now = utcnow()
    with store.connect() as c:
        rows = c.execute(
            "SELECT p.id, p.value, p.target_start_utc FROM predictions p LEFT JOIN scores s ON s.prediction_id=p.id "
            "WHERE s.prediction_id IS NULL AND p.benchmark=? AND p.target_end_utc <= ?",
            (B03, iso(now)),
        ).fetchall()
    if not rows:
        return 0
    ts = sorted({r["target_start_utc"] for r in rows})
    t0 = datetime.fromisoformat(ts[0].replace("Z", "+00:00"))
    t1 = datetime.fromisoformat(ts[-1].replace("Z", "+00:00")) + timedelta(hours=1)
    actual = hourly(store, "consumption_mw", "FI", t0, t1, "fingrid", as_of=now)
    n = 0
    with store.connect() as c:
        c.execute("BEGIN")
        for r in rows:
            t = datetime.fromisoformat(r["target_start_utc"].replace("Z", "+00:00"))
            a = actual[int((t - t0).total_seconds() // 3600)]
            if math.isnan(a):
                continue
            err = r["value"] - a
            c.execute(
                "INSERT INTO scores VALUES (?,?,?,?,?,?)", (r["id"], float(a), 1, err, abs(err), iso(now))
            )
            n += 1
        c.execute("COMMIT")
    return n


__all__ = ["B03", "MODELS", "commit", "run_backtest", "run_prospective", "score", "UTC"]
