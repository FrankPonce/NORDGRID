"""Market services: published prices, committed forecasts, benchmark results."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from datetime import time as dtime
from zoneinfo import ZoneInfo

from ..data.sources import da_publication_time
from ..data.store import iso, parse_iso, utcnow
from ..eval import engine
from .common import NordgridError, demo_available, envelope, get_store, source_refs, synthetic_server

HEL = ZoneInfo("Europe/Helsinki")
BRU = ZoneInfo("Europe/Brussels")
MAX_PRICE_WINDOW = timedelta(days=62)


def price_freshness(now: datetime | None = None) -> dict:
    store = get_store()
    now = now or utcnow()
    cov = store.coverage("da_price", "FI")
    last_end = parse_iso(cov["last_interval_end_utc"]) if cov["last_interval_end_utc"] else None
    today_cet = now.astimezone(BRU).date()
    # after publication time today, tomorrow's prices are expected to exist
    expected_day = (
        today_cet + timedelta(days=1)
        if now >= da_publication_time(today_cet + timedelta(days=1)) + timedelta(minutes=45)
        else today_cet
    )
    # a Finnish day: some sources publish the auction day's last hour with the next Finnish day
    expected_end = datetime.combine(expected_day + timedelta(days=1), dtime(0), HEL).astimezone(UTC)
    stale = last_end is None or last_end < expected_end
    return {
        "last_interval_end_utc": cov["last_interval_end_utc"],
        "last_ingested_at": cov["last_ingested_at"],
        "expected_through_utc": iso(expected_end),
        "stale": stale,
        "first_interval_start_utc": cov["first_interval_start_utc"],
    }


def get_prices(start: str, end: str, zone: str = "FI", as_of: str | None = None) -> dict:
    if zone != "FI":
        raise NordgridError("INVALID_INPUT", "Only zone 'FI' is available in this release", {"zone": zone})
    try:
        s, e = parse_iso(start), parse_iso(end)
        a = parse_iso(as_of) if as_of else None
    except ValueError as ex:
        raise NordgridError("INVALID_INPUT", f"Timestamps must be ISO 8601 with timezone: {ex}") from ex
    if e <= s or e - s > MAX_PRICE_WINDOW:
        raise NordgridError("INVALID_INPUT", "end must be after start and the window at most 62 days")
    store = get_store()
    longest = store.max_raw_price_window
    if longest and e - s > longest:
        raise NordgridError(
            "FORBIDDEN",
            "This server may show prices but not pass them on in bulk: at most two days per request",
            {"max_hours": int(longest.total_seconds() // 3600)},
            "Long series: https://porssisahkovahti.fi/api, or run NORDGRID with your own archive.",
        )
    rows = store.observations("da_price", zone, s, e, as_of=a)
    fresh = price_freshness()
    warnings = []
    if fresh["stale"]:
        warnings.append("Price data is stale: the latest expected delivery day is not yet archived.")
    if not rows:
        warnings.append("No published prices in the requested window.")
    intervals = [
        {
            "start_utc": r["interval_start_utc"],
            "end_utc": r["interval_end_utc"],
            "value": r["value"],
            "status": "published",
            "source_id": r["source_id"],
            "published_at": r["published_at"],
            "published_at_basis": r["published_at_basis"],
            "revision": r["revision"],
        }
        for r in rows
    ]
    return envelope(
        {"zone": zone, "metric": "day_ahead_price", "intervals": intervals, "count": len(intervals)},
        as_of=as_of,
        units={"value": "EUR/MWh"},
        sources=source_refs(store, sorted({r["source_id"] for r in rows})),
        assumptions=[
            "Day-ahead prices are SDAC auction results ('published'), not observations of consumption."
        ],
        warnings=warnings,
        freshness=fresh,
        data_status="published",
    )


def get_forecast(target_day: str | None = None, model: str | None = None) -> dict:
    """Return committed (immutable) B01 predictions for a CET delivery day, separate from published prices."""
    store = get_store()
    day = target_day or (utcnow().astimezone(BRU).date() + timedelta(days=1)).isoformat()
    s, _ = engine.delivery_targets(datetime.fromisoformat(day).date())[0]
    e = engine.delivery_targets(datetime.fromisoformat(day).date())[-1][1]
    q = (
        "SELECT model, model_version, track, origin_utc, issued_at, target_start_utc, target_end_utc, value "
        "FROM predictions WHERE benchmark=? AND target_start_utc >= ? AND target_start_utc < ? AND track='prospective'"
    )
    params = [engine.B01, iso(s), iso(e)]
    if model:
        q += " AND model=?"
        params.append(model)
    with store.connect() as c:
        rows = [dict(r) for r in c.execute(q + " ORDER BY model, target_start_utc", params).fetchall()]
    by_model: dict[str, dict] = {}
    for r in rows:
        m = by_model.setdefault(
            r["model"],
            {
                "model": r["model"],
                "version": r["model_version"],
                "issued_at": r["issued_at"],
                "origin_utc": r["origin_utc"],
                "intervals": [],
            },
        )
        m["intervals"].append(
            {
                "start_utc": r["target_start_utc"],
                "end_utc": r["target_end_utc"],
                "value": r["value"],
                "status": "predicted",
            }
        )
    warnings = [] if rows else [f"No prospective forecast committed for delivery day {day}."]
    return envelope(
        {"delivery_day_cet": day, "forecasts": list(by_model.values())},
        units={"value": "EUR/MWh"},
        warnings=warnings,
        data_status="predicted",
        assumptions=["Baseline statistical forecasts; no learned model registered yet."],
    )


def prices_are_synthetic() -> bool:
    return synthetic_server()


def data_in_use() -> dict:
    """What a reader is looking at: real or demonstration data, how far it reaches, and whom to credit."""
    store = get_store()
    last = store.last_grid_day()
    demo = synthetic_server()
    return {
        "kind": "demo" if demo else "real",
        "last_grid_day": last.isoformat() if last else None,
        "demo_available": demo_available(),
        "withheld_prices": store.withheld_prices,
        "sources": []
        if demo
        else [
            {k: s[k] for k in ("id", "name", "url", "licence", "redistribution")}
            for s in source_refs(store, [*store.price_sources, "fingrid", "open_meteo"])
        ],
    }


def get_benchmarks() -> dict:
    store = get_store()
    return envelope(
        {
            "benchmarks": engine.BENCHMARKS,
            "B01": {
                "prospective": engine.leaderboard(store, "prospective"),
                "backtest": engine.leaderboard(store, "backtest"),
            },
            "B03": {
                "prospective": engine.leaderboard(store, "prospective", "B03_fi_demand"),
                "backtest": engine.leaderboard(store, "backtest", "B03_fi_demand"),
            },
            "chain": engine.verify_chain(store),
        },
        units={"B01": "EUR/MWh", "B03": "MW"},
        assumptions=["Prospective and backtest tracks are reported separately and never merged."],
    )
