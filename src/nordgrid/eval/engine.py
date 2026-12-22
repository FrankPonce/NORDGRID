"""Continuous real-world evaluation engine (P0 infrastructure).

B01 – FI day-ahead price, delivery day D+1, committed before SDAC gate closure
(12:00 Europe/Brussels on D). Two separate tracks:

* ``prospective``: issued in real time by the scheduled worker; origin = issue time.
* ``backtest``: chronological replay over archived history; origin = D-1 10:00 CET
  (simulated), inputs restricted to observations with published_at <= origin.

Predictions are immutable (DB triggers) and hash-chained. Scoring happens only when
the actual observation exists; nothing is ever imputed.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from zoneinfo import ZoneInfo

from ..data.sources import da_gate_closure
from ..data.store import Store, iso, parse_iso, utcnow
from .models import B01_MODELS, History, Model

BRU = ZoneInfo("Europe/Brussels")
B01 = "B01_fi_da_price"
BENCHMARKS = {
    B01: {
        "title": "FI day-ahead price (SDAC), delivery day D+1",
        "unit": "EUR/MWh",
        "deadline_rule": "gate closure 12:00 Europe/Brussels on D",
        "origin_rule_backtest": "10:00 Europe/Brussels on D",
        "status": "active",
    },
    "B02_imbalance_price": {"title": "Imbalance price", "status": "baselines replayed offline (research/results/imbalance_baselines.json); no live record"},
    "B03_fi_demand": {
        "title": "FI electricity demand (hourly MW), delivery day D+1",
        "unit": "MW",
        "deadline_rule": "within 1 h of the origin (12:00 Europe/Helsinki on D-1)",
        "origin_rule_backtest": "12:00 Europe/Helsinki on D-1",
        "status": "active",
    },
    "B04_fi_wind": {"title": "FI wind generation", "status": "not started: Fingrid's own forecast is used"},
    "B05_fi_solar": {"title": "FI solar generation", "status": "planned"},
    "B06_battery_value": {"title": "Battery scheduling economic value", "status": "planned"},
}
MTU_15MIN_START = date(2025, 10, 1)  # SDAC 15-minute MTU go-live (delivery day)
PROSPECTIVE_WINDOW_CET = (dtime(8, 0), dtime(11, 45))


def delivery_targets(day: date) -> list[tuple[datetime, datetime]]:
    """Target intervals for a CET delivery day (handles 23/25-hour DST days)."""
    start = datetime.combine(day, dtime(0), BRU).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), dtime(0), BRU).astimezone(UTC)
    step = timedelta(minutes=15) if day >= MTU_15MIN_START else timedelta(hours=1)
    out, t = [], start
    while t < end:
        out.append((t, t + step))
        t += step
    return out


def register_models(store: Store) -> None:
    with store.connect() as c:
        for m in B01_MODELS:
            c.execute(
                "INSERT OR IGNORE INTO models VALUES (?,?,?,?,?,?,?)",
                (
                    B01,
                    m.name,
                    m.version,
                    m.description,
                    json.dumps(m.config, sort_keys=True),
                    None,
                    iso(utcnow()),
                ),
            )


def load_history(store: Store, as_of: datetime, lookback_days: int = 21) -> History:
    rows = store.observations(
        "da_price", "FI", as_of - timedelta(days=lookback_days), as_of + timedelta(days=3), as_of=as_of
    )
    return History(
        [parse_iso(r["interval_start_utc"]) for r in rows],
        [parse_iso(r["interval_end_utc"]) for r in rows],
        [r["value"] for r in rows],
    )


def _input_hash(h: History) -> str:
    m = hashlib.sha256()
    for s, v in zip(h.starts, h.values, strict=True):
        m.update(f"{iso(s)}={v:.6f};".encode())
    return m.hexdigest()


def _last_hash(conn) -> str | None:
    r = conn.execute("SELECT row_hash FROM predictions ORDER BY id DESC LIMIT 1").fetchone()
    return r["row_hash"] if r else None


def commit_predictions(store: Store, track: str, model: Model, origin: datetime, day: date) -> dict:
    deadline = da_gate_closure(day)
    if origin >= deadline:
        raise ValueError("origin must precede the deadline")
    issued = utcnow()
    if track == "prospective" and issued >= deadline:
        raise ValueError("prospective predictions must be committed before the deadline")
    hist = load_history(store, origin)
    if (
        hist.last_end is not None
        and hist.ends
        and max(hist.ends) > datetime.combine(day, dtime(0), BRU).astimezone(UTC)
    ):
        raise AssertionError("leakage guard: history contains target-day data")
    targets = delivery_targets(day)
    t0 = time.perf_counter()
    if getattr(model, "needs_store", False):
        preds = model.predict(hist, [s for s, _ in targets], store=store, origin=origin, day=day)
    else:
        preds = model.predict(hist, [s for s, _ in targets])
    compute_ms = (time.perf_counter() - t0) * 1000
    ih = _input_hash(hist)
    inserted = skipped = 0
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        prev = _last_hash(c)
        for (s, e), v in zip(targets, preds, strict=True):
            if v is None or not math.isfinite(v):
                skipped += 1
                continue
            row = {
                "benchmark": B01,
                "track": track,
                "model": model.name,
                "model_version": model.version,
                "origin_utc": iso(origin),
                "issued_at": iso(issued),
                "deadline_utc": iso(deadline),
                "target_start_utc": iso(s),
                "target_end_utc": iso(e),
                "horizon_h": round((s - origin).total_seconds() / 3600, 4),
                "value": round(float(v), 6) + 0.0,  # + 0.0 turns -0.0 into 0.0 (SQLite stores both as 0.0)
                "unit": "EUR/MWh",
                "input_hash": ih,
            }
            rh = hashlib.sha256(((prev or "") + json.dumps(row, sort_keys=True)).encode()).hexdigest()
            cur = c.execute(
                "INSERT OR IGNORE INTO predictions (benchmark, track, model, model_version, origin_utc, issued_at, "
                "deadline_utc, target_start_utc, target_end_utc, horizon_h, value, unit, input_hash, compute_ms, "
                "prev_hash, row_hash) VALUES (:benchmark,:track,:model,:model_version,:origin_utc,:issued_at,"
                ":deadline_utc,:target_start_utc,:target_end_utc,:horizon_h,:value,:unit,:input_hash,:cm,:prev,:rh)",
                {**row, "cm": compute_ms / max(1, len(targets)), "prev": prev, "rh": rh},
            )
            if cur.rowcount:
                inserted += 1
                prev = rh
        c.execute("COMMIT")
    return {"model": model.name, "day": day.isoformat(), "inserted": inserted, "skipped_no_input": skipped}


def has_predictions(store: Store, track: str, model: str, day: date) -> bool:
    s, _ = delivery_targets(day)[0]
    with store.connect() as c:
        r = c.execute(
            "SELECT 1 FROM predictions WHERE benchmark=? AND track=? AND model=? AND target_start_utc=? LIMIT 1",
            (B01, track, model, iso(s)),
        ).fetchone()
    return r is not None


def run_prospective(store: Store, now: datetime | None = None) -> list[dict]:
    """Issue tomorrow's B01 forecasts if inside the issue window; record missed origins after the deadline."""
    now = now or utcnow()
    local = now.astimezone(BRU)
    target_day = local.date() + timedelta(days=1)
    out = []
    for m in B01_MODELS:
        if has_predictions(store, "prospective", m.name, target_day):
            continue
        if max(PROSPECTIVE_WINDOW_CET[0], m.origin_time) <= local.time() < PROSPECTIVE_WINDOW_CET[1]:
            origin = now.replace(second=0, microsecond=0)
            out.append(commit_predictions(store, "prospective", m, origin, target_day))
        elif local.time() >= dtime(12, 0):
            with store.connect() as c:
                c.execute(
                    "INSERT OR IGNORE INTO missed_origins VALUES (?,?,?,?,?)",
                    (
                        B01,
                        m.name,
                        iso(da_gate_closure(target_day)),
                        "worker did not run inside issue window",
                        iso(now),
                    ),
                )
    return out


def run_backtest(store: Store, start: date, end: date, only: set[str] | None = None) -> dict:
    """Chronological backtest; already-committed days are skipped (never overwritten)."""
    counts: dict[str, int] = {}
    day = start
    while day <= end:
        for m in B01_MODELS:
            if only and m.name not in only:
                continue
            origin = datetime.combine(day - timedelta(days=1), m.origin_time, BRU).astimezone(UTC)
            if has_predictions(store, "backtest", m.name, day):
                continue
            r = commit_predictions(store, "backtest", m, origin, day)
            if r["inserted"]:  # abstentions (missing inputs) are retried on the next run, not counted
                counts[m.name] = counts.get(m.name, 0) + r["inserted"]
        day += timedelta(days=1)
    return counts


def score_outstanding(store: Store) -> int:
    """Score every unscored prediction whose actual has been published (latest revision)."""
    now = iso(utcnow())
    with store.connect() as c:
        rows = c.execute(
            "SELECT p.id, p.value, p.target_start_utc FROM predictions p LEFT JOIN scores s ON s.prediction_id=p.id "
            "WHERE s.prediction_id IS NULL AND p.target_end_utc <= ? AND p.benchmark=?",
            (iso(utcnow() + timedelta(days=2)), B01),
        ).fetchall()
        n = 0
        c.execute("BEGIN")
        for k, r in enumerate(rows):
            if k and k % 2000 == 0:  # short transactions so API readers/writers are never starved
                c.execute("COMMIT")
                c.execute("BEGIN")
            # index-ordered lookup of the interval covering the target start (O(log n) per prediction)
            a = c.execute(
                "SELECT value, revision, interval_end_utc FROM observations WHERE metric='da_price' AND zone='FI' AND "
                "interval_start_utc <= ? AND published_at <= ? "
                "ORDER BY interval_start_utc DESC, CASE source_id WHEN 'entsoe' THEN 0 ELSE 1 END, revision DESC LIMIT 1",
                (r["target_start_utc"], now),
            ).fetchone()
            if a is None or a["interval_end_utc"] <= r["target_start_utc"]:
                continue
            err = r["value"] - a["value"]
            c.execute(
                "INSERT INTO scores VALUES (?,?,?,?,?,?)",
                (r["id"], a["value"], a["revision"], err, abs(err), now),
            )
            n += 1
        c.execute("COMMIT")
    return n


def leaderboard(store: Store, track: str, benchmark: str = B01, since: str | None = None) -> dict:
    q = (
        "SELECT p.model, p.model_version, COUNT(*) n, COUNT(DISTINCT p.origin_utc) origins, AVG(s.abs_error) mae, "
        "AVG(s.error*s.error) mse, AVG(s.error) bias, MIN(p.target_start_utc) first_target, "
        "MAX(p.target_start_utc) last_target, AVG(p.compute_ms) compute_ms "
        "FROM predictions p JOIN scores s ON s.prediction_id=p.id WHERE p.benchmark=? AND p.track=?"
    )
    params: list = [benchmark, track]
    if since:
        q += " AND p.target_start_utc >= ?"
        params.append(since)
    q += (
        " AND NOT EXISTS (SELECT 1 FROM retractions x WHERE x.benchmark=p.benchmark AND x.model=p.model "
        "AND x.model_version=p.model_version)"
    )
    q += " GROUP BY p.model, p.model_version ORDER BY mae"
    with store.connect() as c:
        rows = [dict(r) for r in c.execute(q, params).fetchall()]
        pending = c.execute(
            "SELECT COUNT(*) FROM predictions p LEFT JOIN scores s ON s.prediction_id=p.id "
            "WHERE s.prediction_id IS NULL AND p.benchmark=? AND p.track=?",
            (benchmark, track),
        ).fetchone()[0]
        missed = c.execute("SELECT COUNT(*) FROM missed_origins WHERE benchmark=?", (benchmark,)).fetchone()[
            0
        ]
        retracted = [
            dict(r)
            for r in c.execute(
                "SELECT model, model_version, reason, retracted_at FROM retractions WHERE benchmark=?",
                (benchmark,),
            )
        ]
    ref = next((r["mae"] for r in rows if r["model"] == "naive_7d"), None)
    for r in rows:
        r["rmse"] = math.sqrt(r.pop("mse"))
        r["skill_vs_naive_7d"] = (1 - r["mae"] / ref) if ref else None
        for k in ("mae", "rmse", "bias", "compute_ms", "skill_vs_naive_7d"):
            if r[k] is not None:
                r[k] = round(r[k], 4)
    return {
        "benchmark": benchmark,
        "track": track,
        "unit": BENCHMARKS[benchmark]["unit"],
        "models": rows,
        "pending_predictions": pending,
        "missed_origins": missed,
        "retracted": retracted,
        "note": "Point forecasts only; pinball/coverage added when quantile models are registered. "
        "No statistical superiority claimed; see research spec §04.",
    }


def retract(store: Store, benchmark: str, model: str, model_version: str, reason: str) -> dict:
    """Withdraw a model version from leaderboards. Its predictions stay in the ledger (immutable, still chained)."""
    if not reason.strip():
        raise ValueError("a retraction needs a reason")
    with store.connect() as c:
        n = c.execute(
            "SELECT COUNT(*) FROM predictions WHERE benchmark=? AND model=? AND model_version=?",
            (benchmark, model, model_version),
        ).fetchone()[0]
        if not n:
            raise ValueError("no such predictions")
        c.execute(
            "INSERT OR IGNORE INTO retractions VALUES (?,?,?,?,?)",
            (benchmark, model, model_version, reason.strip(), iso(utcnow())),
        )
    return {"benchmark": benchmark, "model": model, "model_version": model_version, "predictions": n}


def verify_chain(store: Store) -> dict:
    with store.connect() as c:
        rows = c.execute("SELECT * FROM predictions ORDER BY id").fetchall()
    prev = None
    legacy_zero = 0
    for r in rows:
        row = {
            k: r[k]
            for k in (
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
        }
        if row["value"] == 0:
            row["value"] = 0.0  # newer SQLite builds hand -0.0 back as stored; the canonical form is 0.0
        h = hashlib.sha256(((prev or "") + json.dumps(row, sort_keys=True)).encode()).hexdigest()
        if r["prev_hash"] == prev and r["row_hash"] != h and row["value"] == 0:
            # Rows committed before 2026-12-17 hashed a negative zero as "-0.0"; most SQLite builds store it as 0.0.
            # Accept exactly that legacy form (and count it) instead of rewriting immutable rows.
            legacy = hashlib.sha256(
                ((prev or "") + json.dumps({**row, "value": -0.0}, sort_keys=True)).encode()
            )
            if legacy.hexdigest() == r["row_hash"]:
                h = r["row_hash"]
                legacy_zero += 1
        if r["prev_hash"] != prev or r["row_hash"] != h:
            return {
                "ok": False,
                "first_bad_id": r["id"],
                "checked": len(rows),
                "legacy_negative_zero": legacy_zero,
            }
        prev = r["row_hash"]
    return {"ok": True, "checked": len(rows), "legacy_negative_zero": legacy_zero}
