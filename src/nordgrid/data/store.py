"""Persistent storage: a single SQLite database (WAL) plus gzip raw payload archive.

ADR-0003: SQLite is used for observations, vintages, predictions, scores and
scenarios because it supports one writer (the worker) with concurrent readers
(API, MCP) without any server process. Parquet/DuckDB exports are for analysis.

Immutability: predictions are append-only, enforced by triggers that abort any
UPDATE or DELETE. Observations are versioned by ``revision``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = Path(os.environ.get("NORDGRID_DATA_DIR", ROOT / "data"))

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT,
    licence TEXT NOT NULL,
    redistribution TEXT NOT NULL,       -- 'allowed' | 'attribution' | 'display' | 'internal_only' | 'unverified'
    terms_checked_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS raw_payloads (
    sha256 TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(id),
    endpoint TEXT NOT NULL,
    params_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    http_status INTEGER,
    path TEXT NOT NULL,
    bytes INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
    source_id TEXT NOT NULL REFERENCES sources(id),
    metric TEXT NOT NULL,               -- e.g. 'da_price'
    zone TEXT NOT NULL,                 -- e.g. 'FI'
    interval_start_utc TEXT NOT NULL,
    interval_end_utc TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    published_at TEXT NOT NULL,         -- when the value became public (best knowledge)
    published_at_basis TEXT NOT NULL,   -- 'source' | 'auction_rule' | 'first_seen'
    ingested_at TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    payload_sha256 TEXT,
    PRIMARY KEY (source_id, metric, zone, interval_start_utc, revision)
);
CREATE INDEX IF NOT EXISTS obs_lookup ON observations(metric, zone, interval_start_utc);

CREATE TABLE IF NOT EXISTS forecast_vintages (
    source_id TEXT NOT NULL REFERENCES sources(id),
    model TEXT NOT NULL,                -- upstream NWP model, e.g. 'best_match'
    location TEXT NOT NULL,
    variable TEXT NOT NULL,
    issue_time_utc TEXT NOT NULL,       -- upstream issue/run time if known, else retrieval time
    issue_time_basis TEXT NOT NULL,
    target_start_utc TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    payload_sha256 TEXT,
    PRIMARY KEY (source_id, model, location, variable, retrieved_at, target_start_utc)
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    rows INTEGER DEFAULT 0,
    message TEXT
);

-- Continuous evaluation -------------------------------------------------
CREATE TABLE IF NOT EXISTS models (
    benchmark TEXT NOT NULL,
    model TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT NOT NULL,
    config_json TEXT NOT NULL,
    training_cutoff_utc TEXT,
    registered_at TEXT NOT NULL,
    PRIMARY KEY (benchmark, model, version)
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    benchmark TEXT NOT NULL,
    track TEXT NOT NULL CHECK (track IN ('prospective', 'backtest')),
    model TEXT NOT NULL,
    model_version TEXT NOT NULL,
    origin_utc TEXT NOT NULL,           -- information cutoff: only data published <= origin used
    issued_at TEXT NOT NULL,            -- wall-clock commit time
    deadline_utc TEXT NOT NULL,         -- must be committed before this (e.g. auction publication)
    target_start_utc TEXT NOT NULL,
    target_end_utc TEXT NOT NULL,
    horizon_h REAL NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    compute_ms REAL,
    prev_hash TEXT,
    row_hash TEXT NOT NULL,
    UNIQUE (benchmark, track, model, model_version, origin_utc, target_start_utc)
);
CREATE INDEX IF NOT EXISTS pred_target ON predictions(benchmark, target_start_utc);

CREATE TRIGGER IF NOT EXISTS predictions_no_update BEFORE UPDATE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS predictions_no_delete BEFORE DELETE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are immutable'); END;

-- A model version found to be wrong after commit is retracted here, never deleted from predictions.
-- Leaderboards exclude retracted versions and list them with the reason; this table is append-only too.
CREATE TABLE IF NOT EXISTS retractions (
    benchmark TEXT NOT NULL, model TEXT NOT NULL, model_version TEXT NOT NULL, reason TEXT NOT NULL,
    retracted_at TEXT NOT NULL, PRIMARY KEY (benchmark, model, model_version)
);
CREATE TRIGGER IF NOT EXISTS retractions_no_update BEFORE UPDATE ON retractions
BEGIN SELECT RAISE(ABORT, 'retractions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS retractions_no_delete BEFORE DELETE ON retractions
BEGIN SELECT RAISE(ABORT, 'retractions are append-only'); END;

CREATE TABLE IF NOT EXISTS scores (
    prediction_id INTEGER PRIMARY KEY REFERENCES predictions(id),
    actual REAL NOT NULL,
    actual_revision INTEGER NOT NULL,
    error REAL NOT NULL,
    abs_error REAL NOT NULL,
    scored_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS missed_origins (
    benchmark TEXT NOT NULL,
    model TEXT NOT NULL,
    origin_utc TEXT NOT NULL,
    reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (benchmark, model, origin_utc)
);

-- Household scenarios, runs, scenes -------------------------------------
CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    profile_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (scenario_id, revision)
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    scenario_id TEXT,
    scenario_revision INTEGER,
    kind TEXT NOT NULL,
    request_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scenes (
    scene_id TEXT PRIMARY KEY,
    manifest_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    request_json TEXT NOT NULL,
    result_run_id TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("naive datetime; all timestamps must be timezone-aware UTC")
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


class Store:
    # what LiveStore (live.py) does differently; an archive answers from what it holds
    price_sources: tuple[str, ...] = ("energy_charts",)
    max_raw_price_window = None  # longest period of raw prices the API may pass on, None = only the general limit
    withheld_prices: dict[str, str] = {}

    def ensure(self, metric: str, zone: str, start: datetime, end: datetime) -> None:
        """Called before observations are read, so that a live store can fetch them."""

    def ensure_weather(self, start: datetime, end: datetime) -> None: ...

    def prefetch_day(self, start: datetime, end: datetime) -> None: ...

    def stamp(self, day) -> int:
        return 0

    def last_grid_day(self):
        return None

    def __init__(self, data_dir: Path | str | None = None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "raw").mkdir(exist_ok=True)
        self.db_path = self.data_dir / "nordgrid.sqlite"
        # Readers (API, MCP) must not need the write lock: only migrate/register when something is missing.
        with self.connect() as c:
            have = {
                r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type IN ('table','trigger')")
            }
        if (
            not {
                "sources",
                "observations",
                "predictions",
                "scores",
                "jobs",
                "predictions_no_update",
                "retractions",
                "retractions_no_delete",
            }
            <= have
        ):
            with self.connect() as c:
                c.executescript(SCHEMA)
        from .sources import register_sources

        register_sources(self)
        from ..services.auth import ensure_schema

        ensure_schema(self)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            yield conn
        finally:
            conn.close()

    # raw archive --------------------------------------------------------
    def archive_payload(self, source_id: str, endpoint: str, params: dict, body: bytes, status: int) -> str:
        sha = hashlib.sha256(body).hexdigest()
        now = utcnow()
        rel = Path("raw") / source_id / now.strftime("%Y-%m-%d") / f"{sha[:16]}.json.gz"
        path = self.data_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with gzip.open(path, "wb") as f:
                f.write(body)
        with self.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO raw_payloads VALUES (?,?,?,?,?,?,?,?)",
                (
                    sha,
                    source_id,
                    endpoint,
                    json.dumps(params, sort_keys=True),
                    iso(now),
                    status,
                    str(rel).replace("\\", "/"),
                    len(body),
                ),
            )
        return sha

    # observations -------------------------------------------------------
    def upsert_observations(self, rows: list[dict]) -> dict:
        """Insert new observations; a changed value for an existing key becomes a new revision."""
        new = revised = unchanged = 0
        with _lock, self.connect() as c:
            c.execute("BEGIN IMMEDIATE")  # wait for the write lock instead of failing half-way
            for r in rows:
                cur = c.execute(
                    "SELECT value, revision FROM observations WHERE source_id=? AND metric=? AND zone=? "
                    "AND interval_start_utc=? ORDER BY revision DESC LIMIT 1",
                    (r["source_id"], r["metric"], r["zone"], r["interval_start_utc"]),
                ).fetchone()
                if cur is None:
                    rev = 0
                    new += 1
                elif abs(cur["value"] - r["value"]) > 1e-9:
                    rev = cur["revision"] + 1
                    revised += 1
                else:
                    unchanged += 1
                    continue
                c.execute(
                    "INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        r["source_id"],
                        r["metric"],
                        r["zone"],
                        r["interval_start_utc"],
                        r["interval_end_utc"],
                        r["value"],
                        r["unit"],
                        r["published_at"],
                        r["published_at_basis"],
                        r["ingested_at"],
                        rev,
                        r.get("payload_sha256"),
                    ),
                )
            c.execute("COMMIT")
        return {"new": new, "revised": revised, "unchanged": unchanged}

    def observations(
        self,
        metric: str,
        zone: str,
        start: datetime,
        end: datetime,
        as_of: datetime | None = None,
        source_id: str | None = None,
    ) -> list[sqlite3.Row]:
        """Latest revision per interval in [start, end), optionally as known at ``as_of`` (point-in-time)."""
        self.ensure(metric, zone, start, end)
        params: list = [metric, zone, iso(start), iso(end)]
        # Point-in-time filtering uses published_at. For backfilled data the publication
        # time is derived from the auction rule (published_at_basis='auction_rule').
        pit = ""
        if as_of is not None:
            pit = " AND published_at <= ?"
            params.append(iso(as_of))
        src = ""
        if source_id:
            src = " AND source_id = ?"
            params.append(source_id)
        q = f"""
            SELECT o.* FROM observations o
            JOIN (
                SELECT source_id, interval_start_utc, MAX(revision) AS rev FROM observations
                WHERE metric=? AND zone=? AND interval_start_utc >= ? AND interval_start_utc < ? {pit} {src}
                GROUP BY source_id, interval_start_utc
            ) m ON o.source_id=m.source_id AND o.interval_start_utc=m.interval_start_utc AND o.revision=m.rev
            WHERE o.metric=? AND o.zone=?
            ORDER BY o.interval_start_utc
        """
        with self.connect() as c:
            rows = c.execute(q, params + [metric, zone]).fetchall()
        # one value per interval: prefer the first source by priority
        by_start: dict[str, sqlite3.Row] = {}
        from .sources import SOURCE_PRIORITY

        for r in rows:
            cur = by_start.get(r["interval_start_utc"])
            if cur is None or SOURCE_PRIORITY.get(r["source_id"], 99) < SOURCE_PRIORITY.get(
                cur["source_id"], 99
            ):
                by_start[r["interval_start_utc"]] = r
        return [by_start[k] for k in sorted(by_start)]

    def coverage(self, metric: str, zone: str) -> dict:
        with self.connect() as c:
            r = c.execute(
                "SELECT MIN(interval_start_utc) a, MAX(interval_end_utc) b, COUNT(DISTINCT interval_start_utc) n, "
                "MAX(ingested_at) last_ingest FROM observations WHERE metric=? AND zone=?",
                (metric, zone),
            ).fetchone()
        return {
            "first_interval_start_utc": r["a"],
            "last_interval_end_utc": r["b"],
            "intervals": r["n"],
            "last_ingested_at": r["last_ingest"],
        }

    def log(self, job: str, started: datetime, status: str, rows: int = 0, message: str = "") -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO ingest_log(job, started_at, finished_at, status, rows, message) VALUES (?,?,?,?,?,?)",
                (job, iso(started), iso(utcnow()), status, rows, message[:2000]),
            )
