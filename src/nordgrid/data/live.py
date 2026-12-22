"""A store that fills itself with real data on demand, for the public site and for anyone without an archive.

* Grid data (demand, generation, flows, carbon intensity): a history bundle built from Fingrid Open Data (CC BY 4.0),
  shipped with the server; days after the bundle come from Fingrid's API when FINGRID_API_KEY is set.
* Prices: fetched per day from services whose terms allow showing them (docs/data_sources.md). Nothing is fetched
  twice within 15 minutes, and a complete day is fetched once per server instance.
* Estonia's price is used by the market model but not shown: no terms for republishing it were found.

Everything lands in the ordinary tables, so every service, revision rule and point-in-time query works unchanged.
A source that fails leaves a gap. Nothing is made up to fill it.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import numpy as np

from . import sources as src
from .store import Store, iso, parse_iso, utcnow

log = logging.getLogger("nordgrid.live")
HEL, BRU = ZoneInfo("Europe/Helsinki"), ZoneInfo("Europe/Brussels")
FIRST_DAY = date(2025, 2, 1)  # the market model reads the 30 days before, and the bundle starts in January 2025
RETRY = 900  # seconds before an incomplete day or a failed source is asked again (Pörssisähkövahti asks for 15 min)
FAILED_RETRY = 60
DAILY_FI = 3  # up to this many days come one by one, longer periods in one request

FLOWS = ("flow_fi_se1_mw", "flow_fi_se3_mw", "flow_fi_ee_mw", "flow_fi_no_mw")
DEMAND = ("consumption_mw", "consumption_forecast_da_mw", "solar_forecast_da_mw")
DAY = (
    *DEMAND, *FLOWS, "wind_generation_mw", "production_mw", "nuclear_generation_mw", "hydro_generation_mw",
    "chp_district_heat_mw", "chp_industry_mw", "reserve_small_mw", "co2_consumed_g_per_kwh", "wind_forecast_da_mw",
    "cap_ee_fi_mw", "cap_fi_ee_mw",
)
SURPLUS = ("smallscale_solar_surplus_kwh", "smallscale_solar_sites")
RESERVE = ("fcr_d_up_eur_mw", "fcr_d_down_eur_mw")  # what a battery can earn; Fingrid Open Data, so it may ship
BUNDLED = (*DAY, *SURPLUS, *RESERVE)


def _days(start: datetime, end: datetime, tz) -> list[date]:
    a, b = start.astimezone(tz).date(), (end - timedelta(seconds=1)).astimezone(tz).date()
    return [a + timedelta(days=k) for k in range((b - a).days + 1)]


def _bounds(d: date, tz) -> tuple[datetime, datetime]:
    return tuple(datetime.combine(x, dtime(0), tz).astimezone(UTC) for x in (d, d + timedelta(days=1)))


class LiveStore(Store):
    price_sources = ("porssisahkovahti", "sahkotin", "elprisetjustnu", "hvakosterstrommen")
    max_raw_price_window = timedelta(hours=49)  # one day with a clock change, or the published two days
    withheld_prices = {"EE": "Used by the model but not shown: Elering states no terms for republishing it."}

    def __init__(self, data_dir: Path | str, bundle: Path | str | None = None):
        super().__init__(data_dir)
        self._http = httpx.Client(timeout=12, headers={"User-Agent": src.USER_AGENT}, follow_redirects=True)
        self._locks: dict = defaultdict(threading.RLock)
        self._asked: dict = {}  # (series, day) -> (monotonic time of the last attempt, seconds until the next one)
        self._months: set = set()
        self._fingrid_at = 0.0
        self._bundle = dict(np.load(bundle)) if bundle and Path(bundle).exists() else {}
        self._t0 = parse_iso(str(self._bundle["t0"])) if self._bundle else None
        n = len(self._bundle["consumption_mw"]) if self._bundle else 0
        self._weather_t1 = self._t0 + timedelta(hours=self._bundle["weather"].shape[2]) if self._bundle else None
        self._t1 = self._t0 + timedelta(hours=n) if self._bundle else datetime(2025, 1, 1, tzinfo=UTC)

    def archive_payload(self, source_id, endpoint, params, body, status) -> str:
        return hashlib.sha256(body).hexdigest()  # the instance's disk is temporary: keep the fingerprint only

    # when to ask --------------------------------------------------------
    def _due(self, key) -> bool:
        at = self._asked.get(key)
        return at is None or time.monotonic() - at[0] > at[1]

    def _mark(self, key, seconds: float) -> None:
        self._asked[key] = (time.monotonic(), seconds)

    # entry points -------------------------------------------------------
    def ensure(self, metric: str, zone: str, start: datetime, end: datetime) -> None:
        if metric == "da_price":
            self._prices(zone, start, end)
        elif metric in BUNDLED:
            self._grid(metric, start, end)

    def prefetch_day(self, start: datetime, end: datetime) -> None:
        """Everything the market model reads for one day, side by side."""
        jobs = [lambda z=z: self._prices(z, start, end) for z in ("FI", "SE1", "SE3", "EE", "NO4")]
        jobs += [lambda: self._grid(DAY[0], start, end), lambda: self._grid(FLOWS[0], start - timedelta(days=30), start)]
        with ThreadPoolExecutor(len(jobs)) as pool:
            for f in [pool.submit(j) for j in jobs]:
                f.result()

    def stamp(self, day: date) -> int:
        """Changes while a day can still gain data, so that results for it are not cached for good."""
        return 0 if day < utcnow().astimezone(HEL).date() - timedelta(days=2) else int(time.time() // RETRY)

    def coverage(self, metric: str, zone: str) -> dict:
        cov = super().coverage(metric, zone)
        if metric != "da_price":
            return cov
        now, tz = utcnow(), HEL if zone in ("FI", "EE") else BRU
        for d in (now.astimezone(tz).date() + timedelta(days=k) for k in (1, 0, -1)):
            a, b = _bounds(d, tz)
            self._prices(zone, a, b)
            if self._complete(zone, a, b):
                cov["last_interval_end_utc"] = iso(b)
                break
        cov["first_interval_start_utc"] = iso(_bounds(FIRST_DAY, tz)[0])
        return cov

    def last_grid_day(self) -> date:
        """The latest Helsinki day whose grid data should be complete."""
        yesterday = utcnow().astimezone(HEL).date() - timedelta(days=1)
        if os.environ.get("FINGRID_API_KEY"):
            return yesterday
        return min(yesterday, self._t1.astimezone(HEL).date() - timedelta(days=1))

    # prices -------------------------------------------------------------
    def _complete(self, zone: str, a: datetime, b: datetime) -> bool:
        with self.connect() as c:
            rows = c.execute(
                "SELECT DISTINCT interval_start_utc, interval_end_utc FROM observations WHERE metric='da_price' AND zone=? "
                "AND interval_start_utc>=? AND interval_start_utc<?",
                (zone, iso(a), iso(b)),
            ).fetchall()
        hours: dict = defaultdict(float)  # sources can differ in resolution, so count covered hours, not rows
        for s, e in rows:
            hours[s[:13]] += (parse_iso(e) - parse_iso(s)).total_seconds()
        return sum(v >= 3599 for v in hours.values()) >= round((b - a).total_seconds() / 3600)

    def _prices(self, zone: str, start: datetime, end: datetime) -> None:
        if zone not in ("FI", "SE1", "SE3", "EE", "NO4"):
            return
        now, tz = utcnow(), HEL if zone in ("FI", "EE") else BRU
        with self._locks[zone]:
            due = [
                d for d in _days(start, end, tz)
                if d >= FIRST_DAY - timedelta(days=31) and now >= src.da_publication_time(d) and self._due((zone, d))
            ]
            if not due:
                return
            for d in due:
                self._mark((zone, d), FAILED_RETRY)
            try:
                rows = self._fetch_prices(zone, due)
            except Exception as e:  # noqa: BLE001 - a source that is down is a gap in the data, not an error page
                log.warning("prices for %s failed: %s %s", zone, type(e).__name__, str(e)[:120])
                return
            self.upsert_observations(rows)
            for d in due:
                self._mark((zone, d), float("inf") if self._complete(zone, *_bounds(d, tz)) else RETRY)

    def _get(self, url: str, params: dict | None = None):
        r = self._http.get(url, params=params)
        r.raise_for_status()
        return r.json(), hashlib.sha256(r.content).hexdigest()

    def _fetch_prices(self, zone: str, days: list[date]) -> list[dict]:
        if zone == "FI":
            routes = [self._porssisahkovahti, self._sahkotin]
            if len(days) > DAILY_FI:
                routes = routes[1:]
            for k, route in enumerate(routes):
                try:
                    rows = route(days)
                    if rows or k == len(routes) - 1:
                        return rows  # an empty answer: that service does not have the day yet, the other one may
                except Exception:  # noqa: BLE001 - try the other service before giving up
                    if k == len(routes) - 1:
                        raise
        if zone == "EE":
            return self._elering(days)
        base, sid = {
            "NO4": ("https://www.hvakosterstrommen.no/api/v1/prices", "hvakosterstrommen"),
        }.get(zone, ("https://www.elprisetjustnu.se/api/v1/prices", "elprisetjustnu"))

        def one(d: date) -> list[dict]:
            try:
                items, sha = self._get(f"{base}/{d:%Y/%m-%d}_{zone}.json")
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:  # not published yet
                    return []
                raise
            return src._price_rows(
                sid,
                [datetime.fromisoformat(x["time_start"]) for x in items],
                [datetime.fromisoformat(x["time_end"]) for x in items],
                [round(1000 * x["EUR_per_kWh"], 4) for x in items],
                sha, utcnow(), zone,
            )

        with ThreadPoolExecutor(4) as pool:
            return [r for rows in pool.map(one, days[-40:]) for r in rows]

    def _porssisahkovahti(self, days: list[date]) -> list[dict]:
        out = []
        for d in days:
            j, sha = self._get("https://porssisahkovahti.fi/api/v1/hinnat.json", {"paiva": d.isoformat()})
            h = j.get("hinnat") or []
            out += src._price_rows(
                "porssisahkovahti",
                [datetime.fromisoformat(x["alkaa"]) for x in h],
                [datetime.fromisoformat(x["paattyy"]) for x in h],
                [round(10 * x["hinta_alv0"], 4) for x in h],  # c/kWh without VAT to EUR/MWh
                sha, utcnow(),
            )
        return out

    def _series(self, sid: str, zone: str, points: list[tuple[datetime, float]], sha: str) -> list[dict]:
        points = sorted(points)
        starts = [p[0] for p in points]
        steps = [b - a for a, b in zip(starts, starts[1:], strict=False)] or [timedelta(hours=1)]
        ends = [s + min(d, timedelta(hours=1)) for s, d in zip(starts, [*steps, steps[-1]], strict=False)]
        return src._price_rows(sid, starts, ends, [p[1] for p in points], sha, utcnow(), zone)

    def _sahkotin(self, days: list[date]) -> list[dict]:
        a, b = _bounds(days[0], HEL)[0], _bounds(days[-1], HEL)[1]
        j, sha = self._get(f"https://sahkotin.fi/prices?quarter&start={iso(a)}&end={iso(b)}")
        pts = [(parse_iso(p["date"]), float(p["value"])) for p in j["prices"]]
        return self._series("sahkotin", "FI", [p for p in pts if a <= p[0] < b], sha)

    def _elering(self, days: list[date]) -> list[dict]:
        a, b = _bounds(days[0], HEL)[0], _bounds(days[-1], HEL)[1]
        # the end is inclusive: leave out the first interval of the next day
        j, sha = self._get(
            "https://dashboard.elering.ee/api/nps/price", {"start": iso(a), "end": iso(b - timedelta(seconds=1))}
        )
        pts = [(datetime.fromtimestamp(p["timestamp"], UTC), float(p["price"])) for p in j["data"]["ee"] if p["price"] is not None]
        return self._series("elering", "EE", [p for p in pts if a <= p[0] < b], sha)

    # grid ---------------------------------------------------------------
    def _grid(self, metric: str, start: datetime, end: datetime) -> None:
        self._shipped(start, end, metric in RESERVE)
        if end <= self._t1 or not os.environ.get("FINGRID_API_KEY"):
            return
        now = utcnow()
        days = _days(max(start, self._t1), min(end, now + timedelta(days=2)), UTC)
        if metric in SURPLUS:
            group = SURPLUS
        elif metric in RESERVE:
            group = RESERVE
        elif len(days) <= 3:
            group = DAY
        else:
            group = next((g for g in (FLOWS, DEMAND) if metric in g), (metric,))
        with self._locks["fingrid"]:
            due = [d for d in days if self._due((metric, d))]
            if not due:
                return
            a = datetime.combine(due[0], dtime(0), UTC)
            b = datetime.combine(due[-1] + timedelta(days=1), dtime(0), UTC)
            time.sleep(max(0.0, 2.1 - (time.monotonic() - self._fingrid_at)))  # Fingrid: one request per 2 s and key
            ok = False
            try:
                if group is SURPLUS:
                    from .forecast_inputs import fetch_smallscale_solar

                    fetch_smallscale_solar(self, a, b, src._Http(2.1))
                else:
                    src.fetch_fingrid_many(self, group, a, b, src._Http(2.1))
                ok = True
            except Exception as e:  # noqa: BLE001 - the page shows the gap; the key never reaches the log
                log.warning("Fingrid request failed: %s", type(e).__name__)
            self._fingrid_at = time.monotonic()
            for d in due:
                done = now > datetime.combine(d + timedelta(days=1), dtime(3), UTC)
                for g in group:
                    self._mark((g, d), (float("inf") if done else RETRY) if ok else FAILED_RETRY)

    def _shipped(self, start: datetime, end: datetime, reserve: bool = False) -> None:
        """Copy the months of [start, end) that ship with the server into the tables, once each. Reserve prices go apart: the
        payback replay needs a year of them and nothing else."""
        with self._locks["bundle"]:
            m = max(start, self._t0 or end).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            while self._bundle and m < min(end, self._t1):
                if (m, reserve) not in self._months:
                    self._load_month(m, reserve)
                    self._months.add((m, reserve))
                m = (m + timedelta(days=32)).replace(day=1)

    def _load_month(self, m: datetime, reserve: bool) -> None:
        a = max(m, self._t0)
        b = min((m + timedelta(days=32)).replace(day=1), self._t1)
        lo, n = int((a - self._t0).total_seconds() // 3600), int((b - a).total_seconds() // 3600)
        at = [a + timedelta(hours=k) for k in range(n + 1)]
        text, ingested, rows = [iso(t) for t in at], iso(self._t1), []
        for metric in RESERVE if reserve else (*DAY, *SURPLUS):
            if metric not in self._bundle:
                continue
            unit = src.FINGRID_DATASETS[metric][1] if metric in src.FINGRID_DATASETS else "kWh" if "kwh" in metric else "count"
            for k, v in enumerate(self._bundle[metric][lo : lo + n].tolist()):
                if v == v:
                    pub, basis = src.fingrid_published(metric, at[k], at[k + 1])
                    rows.append(("fingrid", metric, "FI", text[k], text[k + 1], v, unit, iso(pub), basis, ingested, 0, None))
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.executemany("INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            if not reserve:
                c.executemany("INSERT OR IGNORE INTO forecast_vintages VALUES (?,?,?,?,?,?,?,?,?,?,?)", self._weather_rows(at, text, lo))
            c.execute("COMMIT")

    # weather ------------------------------------------------------------
    def _weather_rows(self, at: list[datetime], text: list[str], lo: int):
        from .forecast_inputs import FC_POINTS, FC_UNITS, FC_VARS

        issued = [iso(t - timedelta(hours=48)) for t in at]
        for i, place in enumerate(FC_POINTS):
            for j, var in enumerate(FC_VARS):
                for k, v in enumerate(self._bundle["weather"][i, j, lo : lo + len(at) - 1].tolist()):
                    if v == v:
                        yield ("open_meteo", "previous_day2", place, var, issued[k], "previous_runs_day2_rule", text[k], v,
                               FC_UNITS[var], issued[k], None)

    def ensure_weather(self, start: datetime, end: datetime) -> None:
        from .forecast_inputs import fetch_weather_points

        self._shipped(start, end)
        if self._weather_t1:
            start = max(start, self._weather_t1)
        if start >= end:
            return
        last = utcnow().date() + timedelta(days=2)
        with self._locks["weather"]:
            due = [d for d in _days(start, end, UTC) if d <= last and self._due(("weather", d))]
            if not due:
                return
            for d in due:
                self._mark(("weather", d), FAILED_RETRY)
            try:
                fetch_weather_points(self, due[0], due[-1], self._http)
            except Exception as e:  # noqa: BLE001
                log.warning("weather failed: %s", type(e).__name__)
                return
            for d in due:
                self._mark(("weather", d), 3600 if d >= last - timedelta(days=2) else float("inf"))
