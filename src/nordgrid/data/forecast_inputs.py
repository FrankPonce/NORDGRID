"""Inputs for T18 demand and solar forecasting, collected point-in-time.

* Weather: Open-Meteo Previous Runs API, `<var>_previous_day2`: the value forecast for each hour by the run
  roughly 48 h earlier. For a day-ahead origin at 12:00 Helsinki on D-1, every hour of D (00:00..23:00 local)
  has a previous_day2 issue time before the origin, so these are genuine forecasts available at issue time, not
  revised observations. Stored in `forecast_vintages` with model 'previous_day2' and issued_at = valid - 48 h
  (basis 'previous_runs_day2_rule').
* Small-scale solar surplus: Fingrid dataset 362 (Datahub metering), production type AV06 = solar. Hourly kWh fed
  to the grid by small-scale solar sites and the number of accounting points. Published with ~4 days' delay and
  estimated readings are corrected within 11 days, so observations are stamped available 12 days after the hour
  ('delay_rule_corrected'): features may only use values at least 12 days old.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

from .sources import _Http
from .store import Store, iso, utcnow

# Population-weighted points for demand (weights ~ regional population shares, rounded; documented approximation)
FC_POINTS = {
    "helsinki": ((60.17, 24.94), 0.36),
    "turku": ((60.45, 22.27), 0.10),
    "tampere": ((61.50, 23.76), 0.13),
    "jyvaskyla": ((62.24, 25.75), 0.08),
    "kuopio": ((62.89, 27.68), 0.10),
    "vaasa": ((63.10, 21.62), 0.08),
    "oulu": ((65.01, 25.47), 0.12),
    "rovaniemi": ((66.50, 25.73), 0.03),
}
FC_VARS = ("temperature_2m", "shortwave_radiation", "cloud_cover")
FC_UNITS = {"temperature_2m": "degC", "shortwave_radiation": "W/m2", "cloud_cover": "%"}
PREV_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
SURPLUS_DATASET = 362
SOLAR_TYPE = "AV06"
SURPLUS_AVAILABLE_AFTER = timedelta(days=12)


def fetch_weather_previous_day2(store: Store, start: date, end: date, http: _Http | None = None) -> int:
    """Archive previous_day2 hourly vintages for every point over [start, end] (inclusive), in 30-day chunks.
    Resumable: chunks already archived (>= 95 % of hours) are skipped."""
    http = http or _Http(min_interval_s=1.0)
    total = 0
    for name, ((lat, lon), _) in FC_POINTS.items():
        d0 = start
        while d0 <= end:
            d1 = min(end, d0 + timedelta(days=29))
            with store.connect() as c:
                have = c.execute(
                    "SELECT COUNT(DISTINCT target_start_utc) FROM forecast_vintages WHERE model='previous_day2' "
                    "AND location=? AND target_start_utc >= ? AND target_start_utc < ?",
                    (
                        name,
                        f"{d0.isoformat()}T00:00:00Z",
                        f"{(d1 + timedelta(days=1)).isoformat()}T00:00:00Z",
                    ),
                ).fetchone()[0]
            if have >= 0.95 * 24 * ((d1 - d0).days + 1):
                d0 = d1 + timedelta(days=1)
                continue
            params = {
                "latitude": lat,
                "longitude": lon,
                "start_date": d0.isoformat(),
                "end_date": d1.isoformat(),
                "hourly": ",".join(f"{v}_previous_day2" for v in FC_VARS),
                "timezone": "UTC",
                "timeformat": "unixtime",
            }
            r = http.get(PREV_RUNS_URL, params)
            sha = store.archive_payload(
                "open_meteo", "/v1/forecast(previous_runs)", params, r.content, r.status_code
            )
            r.raise_for_status()
            h = r.json()["hourly"]
            rows = []
            for var in FC_VARS:
                for ts, v in zip(h["time"], h[f"{var}_previous_day2"], strict=True):
                    if v is None:
                        continue
                    valid = datetime.fromtimestamp(ts, UTC)
                    issued = iso(
                        valid - timedelta(hours=48)
                    )  # also the retrieval key: re-fetching is idempotent
                    rows.append(
                        (
                            "open_meteo",
                            "previous_day2",
                            name,
                            var,
                            issued,
                            "previous_runs_day2_rule",
                            iso(valid),
                            float(v),
                            FC_UNITS[var],
                            issued,
                            sha,
                        )
                    )
            with store.connect() as c:
                c.executemany("INSERT OR IGNORE INTO forecast_vintages VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
            total += len(rows)
            d0 = d1 + timedelta(days=1)
    return total


def fetch_weather_points(store: Store, start: date, end: date, client) -> int:
    """The same previous_day2 values for every point in one request (Open-Meteo accepts lists of coordinates)."""
    points = list(FC_POINTS)
    params = {
        "latitude": ",".join(str(FC_POINTS[p][0][0]) for p in points),
        "longitude": ",".join(str(FC_POINTS[p][0][1]) for p in points),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": ",".join(f"{v}_previous_day2" for v in FC_VARS),
        "timezone": "UTC",
        "timeformat": "unixtime",
    }
    r = client.get(PREV_RUNS_URL, params=params)
    r.raise_for_status()
    sha = store.archive_payload("open_meteo", "/v1/forecast(previous_runs)", params, r.content, r.status_code)
    rows = []
    for name, place in zip(points, r.json(), strict=True):
        h = place["hourly"]
        for var in FC_VARS:
            for ts, v in zip(h["time"], h[f"{var}_previous_day2"], strict=True):
                if v is not None:
                    valid = datetime.fromtimestamp(ts, UTC)
                    issued = iso(valid - timedelta(hours=48))
                    rows.append(
                        ("open_meteo", "previous_day2", name, var, issued, "previous_runs_day2_rule", iso(valid),
                         float(v), FC_UNITS[var], issued, sha)
                    )
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.executemany("INSERT OR REPLACE INTO forecast_vintages VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        c.execute("COMMIT")
    return len(rows)


def fetch_smallscale_solar(store: Store, start: datetime, end: datetime, http: _Http | None = None) -> dict:
    """Fingrid 362, AV06 rows only: surplus kWh and accounting-point count per hour."""
    key = os.environ.get("FINGRID_API_KEY")
    if not key:
        raise PermissionError("FINGRID_API_KEY not configured")
    http = http or _Http(min_interval_s=2.5)
    now = utcnow()
    rows, page, last = [], 1, 1
    while page <= last:
        params = {
            "startTime": iso(start),
            "endTime": iso(end),
            "format": "json",
            "pageSize": 20000,
            "page": page,
            "sortBy": "startTime",
            "sortOrder": "asc",
        }
        r = http.get(
            f"https://data.fingrid.fi/api/datasets/{SURPLUS_DATASET}/data", params, headers={"x-api-key": key}
        )
        sha = store.archive_payload(
            "fingrid", f"/datasets/{SURPLUS_DATASET}/data", params, r.content, r.status_code
        )
        r.raise_for_status()
        body = r.json()
        if page == 1:
            last = int((body.get("pagination") or {}).get("lastPage") or 1)
        for it in body.get("data", []):
            extra = it.get("additionalJson") or {}
            if extra.get("ProductionType") != SOLAR_TYPE:
                continue
            s = datetime.fromisoformat(it["startTime"].replace("Z", "+00:00"))
            e = datetime.fromisoformat(it["endTime"].replace("Z", "+00:00"))
            pub = min(e + SURPLUS_AVAILABLE_AFTER, now)
            basis = "delay_rule_corrected" if pub < now else "first_seen"
            base = {
                "source_id": "fingrid",
                "zone": "FI",
                "interval_start_utc": iso(s),
                "interval_end_utc": iso(e),
                "published_at": iso(pub),
                "published_at_basis": basis,
                "ingested_at": iso(now),
                "payload_sha256": sha,
            }
            rows.append(
                {**base, "metric": "smallscale_solar_surplus_kwh", "value": float(it["value"]), "unit": "kWh"}
            )
            if extra.get("Count") not in (None, ""):
                rows.append(
                    {
                        **base,
                        "metric": "smallscale_solar_sites",
                        "value": float(extra["Count"]),
                        "unit": "count",
                    }
                )
        page += 1
    return store.upsert_observations(rows)


def backfill(store: Store, since: date, until: date | None = None) -> dict:
    """Weather vintages + solar surplus in monthly Fingrid chunks (polite pacing)."""
    until = until or (utcnow().date() - timedelta(days=1))
    out = {"weather_rows": fetch_weather_previous_day2(store, since, until)}
    http = _Http(min_interval_s=2.5)
    d = since
    solar = {"new": 0}
    while d <= until:
        e = min(until + timedelta(days=1), (d.replace(day=1) + timedelta(days=32)).replace(day=1))
        res = fetch_smallscale_solar(
            store,
            datetime(d.year, d.month, d.day, tzinfo=UTC),
            datetime(e.year, e.month, e.day, tzinfo=UTC),
            http,
        )
        solar["new"] += res.get("new", 0)
        d = e
    out["solar"] = solar
    return out
