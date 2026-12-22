"""Lightweight scheduled worker: ingestion, prospective forecasts, scoring, reports.

No LLM and no Claude Code session required. Run once per ~15 minutes from any
scheduler (Windows Task Scheduler, cron, docker compose service, GitHub Actions):

    uv run nordgrid-worker tick             # one cycle (idempotent)
    uv run nordgrid-worker loop --every 900 # foreground loop
    uv run nordgrid-worker backfill --since 2023-01-01
    uv run nordgrid-worker backtest --since 2024-01-01
    uv run nordgrid-worker report
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import traceback
from datetime import UTC, date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from ..data import sources as src
from ..data.store import ROOT, Store, iso, parse_iso, utcnow
from . import demand, engine

log = logging.getLogger("nordgrid.worker")
REPORT_DIR = Path(os.environ.get("NORDGRID_REPORT_DIR", ROOT / "reports"))


def _job(store: Store, name: str, fn) -> object:
    started = utcnow()
    try:
        res = fn()
        rows = (
            res.get("new", 0) + res.get("revised", 0)
            if isinstance(res, dict)
            else (res if isinstance(res, int) else 0)
        )
        store.log(name, started, "ok", rows, json.dumps(res, default=str)[:1000])
        log.info("%s ok %s", name, res)
        return res
    except PermissionError as e:
        store.log(name, started, "skipped", 0, str(e))
        log.info("%s skipped: %s", name, e)
    except Exception as e:  # noqa: BLE001 - worker must survive single-source failures
        store.log(name, started, "error", 0, f"{e}\n{traceback.format_exc()}")
        log.error("%s failed: %s", name, e)
    return None


def _last_ok(store: Store, job: str) -> datetime | None:
    with store.connect() as c:
        r = c.execute(
            "SELECT MAX(started_at) FROM ingest_log WHERE job=? AND status='ok'", (job,)
        ).fetchone()[0]
    return parse_iso(r) if r else None


def _resume(store: Store, metric: str, zone: str, default: datetime, max_back: timedelta) -> datetime:
    """Where to fetch from: the usual short look-back, or the end of what is archived if the worker was off longer.

    Without this a machine that sleeps over a weekend leaves a permanent hole. Capped so one cycle stays bounded;
    a longer gap closes over the following cycles only up to the cap (use `backfill*` beyond it).
    """
    last = store.coverage(metric, zone)["last_interval_end_utc"]
    if last is None:
        return default
    return max(min(default, parse_iso(last)), utcnow() - max_back)


def _prices_due(store: Store, zone: str, now: datetime | None = None) -> bool:
    """Ask the price API only when a new day can be there, plus a check for corrections every 6 hours.

    Prices change once a day; asking for all five zones every 15 minutes earned HTTP 429 replies.
    """
    now = now or utcnow()
    local = now.astimezone(src.BRU)
    last_day = local.date() + timedelta(days=1 if (local.hour, local.minute) >= (12, 45) else 0)
    want = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), src.BRU).astimezone(UTC)
    have = store.coverage("da_price", zone)["last_interval_end_utc"]
    if have is None or parse_iso(have) < want:
        return True
    last = _last_ok(store, "prices_energy_charts" if zone == "FI" else f"prices_{zone}")
    return last is None or now - last >= timedelta(hours=6)


def tick(store: Store) -> dict:
    today = datetime.now(src.BRU).date()

    def price_from(zone: str, days: int) -> date:
        usual = datetime.combine(today - timedelta(days=days), datetime.min.time(), src.BRU).astimezone(UTC)
        return _resume(store, "da_price", zone, usual, timedelta(days=30)).astimezone(src.BRU).date()

    out: dict = {}
    if _prices_due(store, "FI"):
        out["prices_energy_charts"] = _job(
            store,
            "prices_energy_charts",
            lambda: src.fetch_energy_charts_prices(store, price_from("FI", 2), today + timedelta(days=1)),
        )
    for zone in src.NEIGHBOUR_ZONES:
        if not _prices_due(store, zone):
            continue
        out[f"prices_{zone}"] = _job(
            store,
            f"prices_{zone}",
            lambda z=zone: src.fetch_energy_charts_prices(
                store, price_from(z, 1), today + timedelta(days=1), zone=z
            ),
        )
    out["prices_entsoe"] = _job(
        store,
        "prices_entsoe",
        lambda: src.fetch_entsoe_prices(store, today - timedelta(days=2), today + timedelta(days=1)),
    )
    last = _last_ok(store, "weather_open_meteo")
    if last is None or utcnow() - last >= timedelta(minutes=55):
        out["weather_open_meteo"] = _job(
            store, "weather_open_meteo", lambda: src.fetch_open_meteo_vintage(store)
        )
    if os.environ.get("FINGRID_API_KEY"):
        fg_http = src._Http(min_interval_s=2.5)
        for metric, (_, _, kind) in src.FINGRID_DATASETS.items():
            usual = utcnow() - timedelta(hours=6)
            # "forecast" datasets return only the latest revision, so fetching their past would leak hindsight
            start = (
                usual
                if kind == "forecast"
                else _resume(store, metric, "FI", usual, timedelta(days=13 if kind == "realtime" else 31))
            )
            out[f"fingrid_{metric}"] = _job(
                store,
                f"fingrid_{metric}",
                lambda m=metric, a=start: src.fetch_fingrid(
                    store, m, a, utcnow() + timedelta(hours=48), fg_http
                ),
            )
    out["forecast_b01"] = _job(store, "forecast_b01", lambda: {"committed": engine.run_prospective(store)})
    out["forecast_b03"] = _job(store, "forecast_b03", lambda: {"committed": demand.run_prospective(store)})
    out["score"] = _job(store, "score", lambda: engine.score_outstanding(store))
    out["score_b03"] = _job(store, "score_b03", lambda: demand.score(store))
    from ..services import alerts

    out["alerts"] = _job(store, "alerts", alerts.run)
    # market briefings: tomorrow once its prices are published (~13:00 CET), and today
    if datetime.now(src.BRU).hour >= 14:
        for d in (today, today + timedelta(days=1)):
            out[f"briefing_{d}"] = _job(store, "briefing", lambda dd=d: {"path": str(write_briefing(dd))})
    yesterday = (utcnow() - timedelta(days=1)).date()
    if not (REPORT_DIR / "daily" / f"{yesterday.isoformat()}.json").exists():
        out["report"] = _job(
            store, "report_daily", lambda: {"path": str(write_daily_report(store, yesterday))}
        )
    return out


def backfill_neighbour_prices(store: Store, since: date) -> dict:
    """Day-ahead prices of FI's coupled neighbours (Energy-Charts; internal-use licence like FI prices)."""
    until = datetime.now(src.BRU).date() + timedelta(days=1)
    http = src._Http(min_interval_s=6.0)
    out = {}
    for zone in src.NEIGHBOUR_ZONES:
        d = since
        while d <= until:
            e = min(d + timedelta(days=30), until)
            r = _job(
                store,
                f"backfill_prices_{zone}",
                lambda a=d, b=e, z=zone: src.fetch_energy_charts_prices(store, a, b, http, z),
            )
            if r:
                out[zone] = out.get(zone, 0) + r.get("new", 0)
            d = e + timedelta(days=1)
    return out


def backfill(store: Store, since: date, until: date | None = None) -> dict:
    until = until or datetime.now(src.BRU).date() + timedelta(days=1)
    total = {"new": 0, "revised": 0, "unchanged": 0}
    d = since
    http = src._Http(min_interval_s=6.0)  # Energy-Charts returns 429 at ~1 req/s
    while d <= until:
        e = min(d + timedelta(days=30), until)
        a_utc = datetime.combine(d, datetime.min.time(), src.BRU).astimezone(UTC)
        b_utc = datetime.combine(e + timedelta(days=1), datetime.min.time(), src.BRU).astimezone(UTC)
        hours = (b_utc - a_utc).total_seconds() / 3600
        with store.connect() as c:
            have = c.execute(
                "SELECT SUM((julianday(interval_end_utc)-julianday(interval_start_utc))*24) FROM "
                "observations WHERE metric='da_price' AND zone='FI' AND revision=0 AND "
                "interval_start_utc>=? AND interval_start_utc<?",
                (iso(a_utc), iso(b_utc)),
            ).fetchone()[0]
        if have and have >= hours - 0.01 and e < until - timedelta(days=2):
            d = e + timedelta(days=1)
            continue  # chunk already complete
        r = _job(
            store,
            "backfill_energy_charts",
            lambda a=d, b=e: src.fetch_energy_charts_prices(store, a, b, http),
        )
        if r:
            for k in total:
                total[k] += r.get(k, 0)
        d = e + timedelta(days=1)
    return total


def backfill_fingrid(
    store: Store,
    since: date,
    until: date | None = None,
    only_skip: tuple = ("frequency_hz",),
    only: tuple | None = None,
) -> dict:
    """Backfill settled Fingrid series only. Forecast datasets are NOT backfilled: the API returns the latest
    revision per target, which would leak information into backtests. Their vintages are collected live."""
    until = until or datetime.now(UTC).date()
    http = src._Http(min_interval_s=2.5)
    out: dict = {}
    for metric, (_, _, kind) in src.FINGRID_DATASETS.items():
        if only and metric not in only:
            continue
        if (
            kind == "forecast" or metric in only_skip
        ):  # 'dayahead' forecasts are single daily vintages: safe to backfill
            continue
        d = since
        span = 13 if kind == "realtime" else 31  # 3-minute series: keep each request under the 20k page size
        while d < until:
            e = min(d + timedelta(days=span), until)
            a = datetime.combine(d, datetime.min.time(), UTC)
            b = datetime.combine(e, datetime.min.time(), UTC)
            r = _job(
                store,
                f"backfill_fingrid_{metric}",
                lambda m=metric, a=a, b=b: src.fetch_fingrid(store, m, a, b, http),
            )
            if r:
                out[metric] = out.get(metric, 0) + r.get("new", 0)
            d = e
    return out


def write_briefing(day: date) -> Path:
    from ..services import briefing

    b = briefing.build(day.isoformat())["payload"]
    out = REPORT_DIR / "briefings"
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{day.isoformat()}.md"
    p.write_text(b["text_markdown"], encoding="utf-8")
    (out / f"{day.isoformat()}.json").write_text(json.dumps(b, indent=2, default=str), encoding="utf-8")
    return p


def write_daily_report(store: Store, day: date) -> Path:
    REPORT_DIR.joinpath("daily").mkdir(parents=True, exist_ok=True)
    with store.connect() as c:
        jobs = [
            dict(r)
            for r in c.execute(
                "SELECT job, status, COUNT(*) n, SUM(rows) rows FROM ingest_log WHERE started_at >= ? AND started_at < ? "
                "GROUP BY job, status",
                (f"{day.isoformat()}T00:00:00Z", f"{(day + timedelta(days=1)).isoformat()}T00:00:00Z"),
            )
        ]
    rep = {
        "report_date": day.isoformat(),
        "generated_at": iso(utcnow()),
        "price_coverage": store.coverage("da_price", "FI"),
        "ingestion": jobs,
        "prospective": engine.leaderboard(store, "prospective"),
        "backtest": engine.leaderboard(store, "backtest"),
        "chain": engine.verify_chain(store),
        "benchmarks": engine.BENCHMARKS,
    }
    jp = REPORT_DIR / "daily" / f"{day.isoformat()}.json"
    jp.write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    md = [
        f"# NORDGRID daily evaluation report — {day.isoformat()}",
        "",
        f"Generated {rep['generated_at']}. Values are computed from archived observations; nothing is imputed.",
        "",
    ]
    for track in ("prospective", "backtest"):
        lb = rep[track]
        md += [
            f"## B01 FI day-ahead price — {track}",
            "",
            f"Pending (unscored) predictions: {lb['pending_predictions']}; missed origins: {lb['missed_origins']}",
            "",
        ]
        if lb["models"]:
            md += [
                "| model | n | origins | MAE €/MWh | RMSE | bias | skill vs naive_7d |",
                "|---|---|---|---|---|---|---|",
            ]
            for m in lb["models"]:
                md.append(
                    f"| {m['model']} {m['model_version']} | {m['n']} | {m['origins']} | {m['mae']} | {m['rmse']} | "
                    f"{m['bias']} | {m['skill_vs_naive_7d']} |"
                )
        else:
            md.append("_No scored predictions yet._")
        md.append("")
    md += ["## Ingestion", "", "| job | status | runs | rows |", "|---|---|---|---|"]
    md += [f"| {j['job']} | {j['status']} | {j['n']} | {j['rows']} |" for j in jobs]
    md += ["", f"Prediction hash chain: {rep['chain']}"]
    mp = jp.with_suffix(".md")
    mp.write_text("\n".join(md), encoding="utf-8")
    return mp


def main(argv: list[str] | None = None) -> None:
    fmt = "%(asctime)s %(levelname)s %(message)s"
    if sys.stdout is None:  # started by the scheduled task through pythonw: no console, so log to a file
        logs = Path(os.environ.get("NORDGRID_LOG_DIR", ROOT / "data" / "logs"))
        logs.mkdir(parents=True, exist_ok=True)
        rotating = RotatingFileHandler(
            logs / "worker.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        )
        logging.basicConfig(level=logging.INFO, format=fmt, handlers=[rotating])
    else:
        logging.basicConfig(level=logging.INFO, format=fmt)
    ap = argparse.ArgumentParser(prog="nordgrid-worker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tick")
    lp = sub.add_parser("loop")
    lp.add_argument("--every", type=int, default=900)
    bf = sub.add_parser("backfill")
    bf.add_argument("--since", type=date.fromisoformat, default=date(2023, 1, 1))
    bfg = sub.add_parser("backfill-fingrid")
    bfg.add_argument("--since", type=date.fromisoformat, default=date(2025, 1, 1))
    bfg.add_argument("--only", nargs="*", default=None, help="limit to these metrics")
    bnp = sub.add_parser("backfill-neighbours")
    bnp.add_argument("--since", type=date.fromisoformat, default=date(2025, 1, 1))
    bd = sub.add_parser("backtest-demand")
    bd.add_argument("--since", type=date.fromisoformat, default=date(2026, 7, 1))
    bd.add_argument("--until", type=date.fromisoformat, default=None)
    bt = sub.add_parser("backtest")
    bt.add_argument("--since", type=date.fromisoformat, default=date(2024, 1, 1))
    bt.add_argument("--until", type=date.fromisoformat, default=None)
    rp = sub.add_parser("report")
    rp.add_argument("--day", type=date.fromisoformat, default=None)
    sub.add_parser("verify")
    sub.add_parser("export")
    br = sub.add_parser("briefing")
    br.add_argument("--day", type=date.fromisoformat, default=None)
    a = ap.parse_args(argv)
    store = Store()
    engine.register_models(store)
    if a.cmd == "tick":
        print(json.dumps(tick(store), default=str, indent=1))
    elif a.cmd == "loop":
        while True:
            tick(store)
            time.sleep(a.every)
    elif a.cmd == "backfill":
        print(backfill(store, a.since))
    elif a.cmd == "backfill-fingrid":
        print(backfill_fingrid(store, a.since, only=tuple(a.only) if a.only else None))
    elif a.cmd == "backfill-neighbours":
        print(backfill_neighbour_prices(store, a.since))
    elif a.cmd == "backtest-demand":
        until = a.until or (datetime.now(src.BRU).date() - timedelta(days=2))
        print("committed", demand.run_backtest(store, a.since, until), "scored", demand.score(store))
    elif a.cmd == "backtest":
        until = a.until or (datetime.now(src.BRU).date())
        print(engine.run_backtest(store, a.since, until))
        print("scored", engine.score_outstanding(store))
    elif a.cmd == "report":
        print(write_daily_report(store, a.day or (datetime.now(UTC).date() - timedelta(days=1))))
    elif a.cmd == "briefing":
        print(write_briefing(a.day or (datetime.now(src.BRU).date() + timedelta(days=1))))
    elif a.cmd == "export":
        from ..data.export import export_all

        print(export_all(store))
    elif a.cmd == "verify":
        print(engine.verify_chain(store))
    if sys.stdout is not None:
        sys.stdout.flush()


if __name__ == "__main__":
    main()
