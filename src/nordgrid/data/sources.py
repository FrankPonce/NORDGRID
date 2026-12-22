"""Source adapters: Energy-Charts, ENTSO-E, Fingrid, Open-Meteo.

All HTTP payloads are archived verbatim (gzip + sha256) before parsing so every
stored value can be traced back to the exact bytes received. See
docs/data_sources.md for the licence audit; ``register_sources`` writes the same
facts into the database so they are exposed with every result.
"""

from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from zoneinfo import ZoneInfo

import httpx

from .store import Store, iso, utcnow

BRU = ZoneInfo("Europe/Brussels")
USER_AGENT = "nordgrid-research-prototype/0.1 (+local)"

SOURCES = [
    {
        "id": "energy_charts",
        "name": "Energy-Charts API (Fraunhofer ISE) – day-ahead prices",
        "url": "https://api.energy-charts.info/",
        "licence": "Payload license_info: 'for private and internal use only'; external or commercial use prohibited; "
        "licensing for market data via original providers (e.g. EPEX SPOT / Nord Pool).",
        "redistribution": "internal_only",
        "terms_checked_at": "2026-12-16",
        "notes": "Keyless. Used for local prototype + archive only. Must not be shown in a public deployment.",
    },
    {
        "id": "entsoe",
        "name": "ENTSO-E Transparency Platform – day-ahead prices (A44)",
        "url": "https://transparency.entsoe.eu/",
        "licence": "Free registered access with security token; reuse subject to ENTSO-E terms and data-owner rights.",
        "redistribution": "unverified",
        "terms_checked_at": None,
        "notes": "Requires ENTSOE_TOKEN (not configured). Price ownership/redistribution to be verified.",
    },
    {
        "id": "fingrid",
        "name": "Fingrid Open Data",
        "url": "https://data.fingrid.fi/",
        "licence": "Creative Commons Attribution 4.0 (dataset metadata, verified via API 2026-12-16).",
        "redistribution": "attribution",
        "terms_checked_at": "2026-12-16",
        "notes": "FINGRID_API_KEY from git-ignored .env. Quota per user brief: 10,000 req/day; >=2 s spacing.",
    },
    {
        "id": "porssisahkovahti",
        "name": "Pörssisähkövahti",
        "url": "https://porssisahkovahti.fi/",
        "licence": "Free to use with attribution and a link (terms in every response); cache for at least 15 minutes. "
        "Data from ENTSO-E.",
        "redistribution": "display",
        "terms_checked_at": "2026-12-22",
        "notes": "Finnish day-ahead prices per day. Shown with a link; not passed on in bulk by NORDGRID.",
    },
    {
        "id": "sahkotin",
        "name": "Sähkötin",
        "url": "https://sahkotin.fi/",
        "licence": "Open API, free for non-commercial use. Spot price data owned by Nord Pool.",
        "redistribution": "display",
        "terms_checked_at": "2026-12-22",
        "notes": "Finnish day-ahead prices for long periods (year replays). Not passed on in bulk by NORDGRID.",
    },
    {
        "id": "elprisetjustnu",
        "name": "Elpriset just nu.se",
        "url": "https://www.elprisetjustnu.se/elpris-api",
        "licence": "Free for anyone, for any purpose; asks for a credit where prices are shown publicly.",
        "redistribution": "display",
        "terms_checked_at": "2026-12-22",
        "notes": "Swedish day-ahead prices, SE1 to SE4.",
    },
    {
        "id": "hvakosterstrommen",
        "name": "Hva koster strømmen.no",
        "url": "https://www.hvakosterstrommen.no/strompris-api",
        "licence": "Free for anyone, for any purpose; asks for a credit where prices are shown publicly.",
        "redistribution": "display",
        "terms_checked_at": "2026-12-22",
        "notes": "Norwegian day-ahead prices, NO1 to NO5, hourly.",
    },
    {
        "id": "elering",
        "name": "Elering Live",
        "url": "https://dashboard.elering.ee/en/nps/price",
        "licence": "Open API without stated reuse terms; prices based on Nord Pool data.",
        "redistribution": "unverified",
        "terms_checked_at": "2026-12-22",
        "notes": "Estonian day-ahead price, read by the market model only. Never shown or passed on.",
    },
    {
        "id": "open_meteo",
        "name": "Open-Meteo Forecast API",
        "url": "https://open-meteo.com/",
        "licence": "Data CC BY 4.0; free API for non-commercial use (commercial use requires subscription).",
        "redistribution": "attribution",
        "terms_checked_at": "2026-12-16",
        "notes": "Keyless. Issue time not returned by the free endpoint; we record retrieval time as vintage.",
    },
    {
        "id": "synthetic",
        "name": "NORDGRID synthetic generators",
        "url": None,
        "licence": "Own work",
        "redistribution": "allowed",
        "terms_checked_at": "2026-12-16",
        "notes": "Labelled synthetic on every surface.",
    },
]
# lower = preferred when several sources report the same interval
SOURCE_PRIORITY = {"entsoe": 0, "energy_charts": 1, "sahkotin": 2, "porssisahkovahti": 3}

FI_ENTSOE_DOMAIN = "10YFI-1--------U"
FINGRID_DATASETS = {
    # metric: (dataset id, unit, kind). IDs, units and CC BY licence verified against
    # https://data.fingrid.fi/api/datasets/<id> on 2026-12-16 (real-time IDs first used by TaseHinta, MIT).
    # kind "realtime" = 3-minute series, stored as HOURLY MEANS (complete hours only); raw payloads are archived.
    "consumption_mw": (124, "MWh/h", "settled"),
    "wind_generation_mw": (75, "MW", "settled"),
    "production_mw": (74, "MWh/h", "settled"),
    "imbalance_price_eur_mwh": (319, "EUR/MWh", "settled"),
    "mfrr_direction": (369, "direction", "settled"),
    "flow_fi_se1_mw": (60, "MW", "settled"),  # measured, + = FI -> SE1 (sign verified in T13 tests)
    "flow_fi_se3_mw": (61, "MW", "settled"),
    "flow_fi_ee_mw": (55, "MWh/h", "settled"),
    "flow_fi_no_mw": (57, "MW", "settled"),
    "cap_se1_fi_mw": (24, "MW", "settled"),  # official day-ahead transfer capacities
    "cap_se3_fi_mw": (25, "MW", "settled"),
    "cap_fi_se1_mw": (26, "MW", "settled"),
    "cap_fi_se3_mw": (27, "MW", "settled"),
    "cap_ee_fi_mw": (112, "MW", "settled"),
    "cap_fi_ee_mw": (115, "MW", "settled"),
    "consumption_forecast_mw": (165, "MW", "forecast"),
    "wind_forecast_mw": (245, "MWh/h", "forecast"),
    "solar_forecast_mw": (248, "MWh/h", "forecast"),
    # once-a-day day-ahead forecasts: per dataset description published 12:00 EET on the previous day
    "consumption_forecast_da_mw": (165, "MW", "dayahead"),
    "wind_forecast_da_mw": (246, "MWh/h", "dayahead"),
    "solar_forecast_da_mw": (247, "MWh/h", "dayahead"),
    "nuclear_generation_mw": (188, "MW", "realtime"),
    "hydro_generation_mw": (191, "MW", "realtime"),
    "chp_district_heat_mw": (201, "MW", "realtime"),
    "chp_industry_mw": (202, "MW", "realtime"),
    "reserve_small_mw": (205, "MW", "realtime"),
    # gCO2/kWh, Fingrid's own real-time estimates (descriptions and unit read from the API on 2026-12-22)
    "co2_consumed_g_per_kwh": (265, "gCO2/kWh", "realtime"),
    "co2_produced_g_per_kwh": (266, "gCO2/kWh", "realtime"),
    "frequency_hz": (177, "Hz", "realtime"),
    # what one megawatt of reserve is paid for one hour, whether or not it is used (hourly market, marginal price)
    "fcr_d_up_eur_mw": (318, "EUR/MW", "reserve"),
    "fcr_d_down_eur_mw": (283, "EUR/MW", "reserve"),
}
# Conservative availability rules (TaseHinta conventions): 3-minute real-time series are usable 30 min after the
# interval ends; settled 15-minute series 60 min after. Forecasts are stamped when first seen (vintages).
FINGRID_DELAY = {"realtime": timedelta(minutes=30), "settled": timedelta(minutes=60)}



def fingrid_published(metric: str, s: datetime, e: datetime) -> tuple[datetime, str]:
    """When a Fingrid value for [s, e) became public, by the rules in docs/data_sources.md, and the rule's name."""
    if metric.startswith("smallscale_solar"):
        return e + timedelta(days=12), "delay_rule_corrected"
    kind = FINGRID_DATASETS[metric][2]
    if kind == "dayahead":  # published 12:00 Europe/Helsinki on the day before delivery (dataset description)
        hel = ZoneInfo("Europe/Helsinki")
        noon = datetime.combine(s.astimezone(hel).date() - timedelta(days=1), dtime(12, 0), hel)
        return noon.astimezone(UTC), "publication_rule"
    if kind == "reserve":  # published 22:45 Finnish time on the day before delivery (dataset description)
        hel = ZoneInfo("Europe/Helsinki")
        eve = datetime.combine(s.astimezone(hel).date() - timedelta(days=1), dtime(22, 45), hel)
        return eve.astimezone(UTC), "publication_rule"
    return e + FINGRID_DELAY[kind], "delay_rule"


WEATHER_POINTS = {
    "helsinki": (60.17, 24.94),
    "vaasa": (63.10, 21.62),
    "oulu": (65.01, 25.47),
    "jyvaskyla": (62.24, 25.75),
}
WEATHER_VARS = ["temperature_2m", "wind_speed_100m", "shortwave_radiation", "cloud_cover"]
WEATHER_UNITS = {
    "temperature_2m": "degC",
    "wind_speed_100m": "km/h",
    "shortwave_radiation": "W/m2",
    "cloud_cover": "%",
}


def register_sources(store: Store) -> None:
    with store.connect() as c:
        current = {r["id"]: dict(r) for r in c.execute("SELECT * FROM sources")}
        if all(current.get(s["id"]) == s for s in SOURCES):
            return  # nothing to write; avoids taking the write lock on every reader start-up
        for s in SOURCES:
            c.execute(
                "INSERT INTO sources VALUES (:id,:name,:url,:licence,:redistribution,:terms_checked_at,:notes) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, url=excluded.url, licence=excluded.licence, "
                "redistribution=excluded.redistribution, terms_checked_at=excluded.terms_checked_at, notes=excluded.notes",
                s,
            )


def da_publication_time(delivery_day_cet: date) -> datetime:
    """Conservative publication time of SDAC day-ahead results for a delivery day.

    Results are normally published around 12:45-13:00 CET on D-1; we use 13:00
    Europe/Brussels as the rule. Gate closure is 12:00 CET on D-1.
    """
    return datetime.combine(delivery_day_cet - timedelta(days=1), dtime(13, 0), BRU).astimezone(UTC)


def da_gate_closure(delivery_day_cet: date) -> datetime:
    return datetime.combine(delivery_day_cet - timedelta(days=1), dtime(12, 0), BRU).astimezone(UTC)


class _Http:
    def __init__(self, min_interval_s: float = 0.0):
        self.client = httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        self.min_interval_s = min_interval_s
        self._last = 0.0

    def get(self, url: str, params: dict, headers: dict | None = None, retries: int = 4) -> httpx.Response:
        delay = 2.0
        for attempt in range(retries):
            wait = self.min_interval_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self.client.get(url, params=params, headers=headers)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    retry_after = r.headers.get("Retry-After")
                    time.sleep(float(retry_after) + 1 if retry_after and retry_after.isdigit() else delay)
                    delay *= 2
                    continue
                return r
            except httpx.TransportError:
                if attempt == retries - 1:
                    raise
                time.sleep(delay)
                delay *= 2
        raise RuntimeError("unreachable")


def _price_rows(
    source_id: str,
    starts: list[datetime],
    ends: list[datetime],
    values: list[float],
    sha: str,
    ingested: datetime,
    zone: str = "FI",
) -> list[dict]:
    rows = []
    for s, e, v in zip(starts, ends, values, strict=True):
        if v is None:
            continue
        rule = da_publication_time(s.astimezone(BRU).date())
        pub = min(rule, ingested)
        rows.append(
            {
                "source_id": source_id,
                "metric": "da_price",
                "zone": zone,
                "interval_start_utc": iso(s),
                "interval_end_utc": iso(e),
                "value": float(v),
                "unit": "EUR/MWh",
                "published_at": iso(pub),
                "published_at_basis": "auction_rule" if pub == rule else "first_seen",
                "ingested_at": iso(ingested),
                "payload_sha256": sha,
            }
        )
    return rows


NEIGHBOUR_ZONES = ("SE1", "SE3", "EE", "NO4")  # FI's coupled neighbours (Russia: no trade since 2022)


def fetch_energy_charts_prices(
    store: Store, start: date, end: date, http: _Http | None = None, zone: str = "FI"
) -> dict:
    """Fetch day-ahead prices of one bidding zone for delivery days [start, end] (inclusive, local dates)."""
    http = http or _Http(min_interval_s=1.0)
    params = {"bzn": zone, "start": start.isoformat(), "end": end.isoformat()}
    r = http.get("https://api.energy-charts.info/price", params)
    sha = store.archive_payload("energy_charts", "/price", params, r.content, r.status_code)
    if r.status_code == 404:
        return {"new": 0, "revised": 0, "unchanged": 0, "note": "no data"}
    r.raise_for_status()
    d = r.json()
    if d.get("unit") != "EUR / MWh":
        raise ValueError(f"unexpected unit {d.get('unit')!r}")
    secs = d["unix_seconds"]
    starts = [datetime.fromtimestamp(s, UTC) for s in secs]
    ends = []
    for i, s in enumerate(starts):
        if i + 1 < len(starts):
            step = starts[i + 1] - s
        else:
            step = s - starts[i - 1] if i else timedelta(hours=1)
        ends.append(s + min(step, timedelta(hours=1)))
    return store.upsert_observations(
        _price_rows("energy_charts", starts, ends, d["price"], sha, utcnow(), zone)
    )


def _parse_entsoe_a44(xml_bytes: bytes) -> list[tuple[datetime, datetime, float]]:
    root = ET.fromstring(xml_bytes)
    ns = {"n": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {"n": ""}
    out = []
    for ts in root.iter(f"{{{ns['n']}}}TimeSeries"):
        curve = ts.findtext("n:curveType", default="A01", namespaces=ns)
        for period in ts.iter(f"{{{ns['n']}}}Period"):
            start = datetime.fromisoformat(
                period.findtext("n:timeInterval/n:start", namespaces=ns).replace("Z", "+00:00")
            )
            end = datetime.fromisoformat(
                period.findtext("n:timeInterval/n:end", namespaces=ns).replace("Z", "+00:00")
            )
            res = period.findtext("n:resolution", namespaces=ns)
            step = {
                "PT15M": timedelta(minutes=15),
                "PT30M": timedelta(minutes=30),
                "PT60M": timedelta(hours=1),
            }[res]
            n = int((end - start) / step)
            pts = {
                int(p.findtext("n:position", namespaces=ns)): float(
                    p.findtext("n:price.amount", namespaces=ns)
                )
                for p in period.iter(f"{{{ns['n']}}}Point")
            }
            last = None
            for pos in range(1, n + 1):
                if pos in pts:
                    last = pts[pos]
                elif curve != "A03":
                    continue  # A01: missing position = missing value
                if last is None:
                    continue
                s = start + (pos - 1) * step
                out.append((s, s + step, last))
    return out


def fetch_entsoe_prices(store: Store, start: date, end: date, http: _Http | None = None) -> dict:
    token = os.environ.get("ENTSOE_TOKEN")
    if not token:
        raise PermissionError("ENTSOE_TOKEN not configured")
    http = http or _Http(min_interval_s=1.0)
    p_start = datetime.combine(start, dtime(0), BRU).astimezone(UTC)
    p_end = datetime.combine(end + timedelta(days=1), dtime(0), BRU).astimezone(UTC)
    params = {
        "documentType": "A44",
        "in_Domain": FI_ENTSOE_DOMAIN,
        "out_Domain": FI_ENTSOE_DOMAIN,
        "periodStart": p_start.strftime("%Y%m%d%H%M"),
        "periodEnd": p_end.strftime("%Y%m%d%H%M"),
    }
    r = http.get("https://web-api.tp.entsoe.eu/api", {**params, "securityToken": token})
    sha = store.archive_payload("entsoe", "/api A44", params, r.content, r.status_code)  # token not archived
    r.raise_for_status()
    rows = _parse_entsoe_a44(r.content)
    return store.upsert_observations(
        _price_rows(
            "entsoe", [a for a, _, _ in rows], [b for _, b, _ in rows], [v for _, _, v in rows], sha, utcnow()
        )
    )


def fetch_fingrid(
    store: Store, metric: str, start: datetime, end: datetime, http: _Http | None = None
) -> dict:
    key = os.environ.get("FINGRID_API_KEY")
    if not key:
        raise PermissionError("FINGRID_API_KEY not configured")
    http = http or _Http(min_interval_s=2.5)
    ds, _, _ = FINGRID_DATASETS[metric]
    now = utcnow()
    rows, page, last_page = [], 1, 1
    while page <= last_page:
        params = {
            "startTime": iso(start),
            "endTime": iso(end),
            "format": "json",
            "pageSize": 20000,
            "page": page,
            "sortBy": "startTime",
            "sortOrder": "asc",
        }
        r = http.get(f"https://data.fingrid.fi/api/datasets/{ds}/data", params, headers={"x-api-key": key})
        sha = store.archive_payload("fingrid", f"/datasets/{ds}/data", params, r.content, r.status_code)
        r.raise_for_status()
        body = r.json()
        if page == 1:
            last_page = int((body.get("pagination") or {}).get("lastPage") or 1)
        rows += _fingrid_rows(metric, body.get("data", []), now, sha)
        page += 1
    return store.upsert_observations(rows)


def _fingrid_rows(metric: str, items: list[dict], now: datetime, sha: str) -> list[dict]:
    _, unit, kind = FINGRID_DATASETS[metric]
    if kind == "realtime":
        items = _hourly_means(items, now)
    rows = []
    for it in items:
        if it.get("value") is None:
            continue
        s = datetime.fromisoformat(it["startTime"].replace("Z", "+00:00"))
        e = datetime.fromisoformat(it["endTime"].replace("Z", "+00:00"))
        rule, basis = (now, "first_seen") if kind == "forecast" else fingrid_published(metric, s, e)
        rows.append(
            {
                "source_id": "fingrid",
                "metric": metric,
                "zone": "FI",
                "interval_start_utc": iso(s),
                "interval_end_utc": iso(e),
                "value": float(it["value"]),
                "unit": unit,
                "published_at": iso(min(rule, now)),
                "published_at_basis": basis if rule <= now else "first_seen",
                "ingested_at": iso(now),
                "payload_sha256": sha,
            }
        )
    return rows


def fetch_fingrid_many(
    store: Store, metrics: tuple[str, ...], start: datetime, end: datetime, http: _Http | None = None
) -> dict:
    """Several datasets in one request (Fingrid allows one request per 2 s and key). Values equal fetch_fingrid's."""
    key = os.environ.get("FINGRID_API_KEY")
    if not key:
        raise PermissionError("FINGRID_API_KEY not configured")
    http = http or _Http(min_interval_s=2.1)
    by_id = {FINGRID_DATASETS[m][0]: m for m in metrics}
    now, items, page, last = utcnow(), {m: [] for m in metrics}, 1, 1
    sha = ""
    while page <= last:
        params = {
            "datasets": ",".join(map(str, by_id)),
            "startTime": iso(start),
            "endTime": iso(end),
            "format": "json",
            "pageSize": 20000,
            "page": page,
            "sortBy": "startTime",
            "sortOrder": "asc",
        }
        r = http.get("https://data.fingrid.fi/api/data", params, headers={"x-api-key": key})
        sha = store.archive_payload("fingrid", "/data", params, r.content, r.status_code)
        r.raise_for_status()
        body = r.json()
        last = int((body.get("pagination") or {}).get("lastPage") or 1)
        for it in body.get("data", []):
            if it.get("datasetId") in by_id:
                items[by_id[it["datasetId"]]].append(it)
        page += 1
    return store.upsert_observations([r for m in metrics for r in _fingrid_rows(m, items[m], now, sha)])


def _hourly_means(items: list[dict], now: datetime) -> list[dict]:
    """Aggregate 3-minute samples to complete hours (>= 15 of 20 samples; the running hour is skipped)."""
    buckets: dict[datetime, list[float]] = {}
    for it in items:
        if it.get("value") is None:
            continue
        t = datetime.fromisoformat(it["startTime"].replace("Z", "+00:00"))
        buckets.setdefault(t.replace(minute=0, second=0, microsecond=0), []).append(float(it["value"]))
    out = []
    for h, vals in sorted(buckets.items()):
        if len(vals) >= 15 and h + timedelta(hours=1) <= now:
            out.append(
                {"startTime": iso(h), "endTime": iso(h + timedelta(hours=1)), "value": sum(vals) / len(vals)}
            )
    return out


def fetch_open_meteo_vintage(store: Store, http: _Http | None = None) -> int:
    """Archive the current forecast for each weather point as one vintage (retrieval time = vintage key)."""
    http = http or _Http(min_interval_s=0.5)
    total = 0
    for name, (lat, lon) in WEATHER_POINTS.items():
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(WEATHER_VARS),
            "forecast_days": 3,
            "timezone": "UTC",
            "timeformat": "unixtime",
        }
        r = http.get("https://api.open-meteo.com/v1/forecast", params)
        sha = store.archive_payload("open_meteo", "/v1/forecast", params, r.content, r.status_code)
        r.raise_for_status()
        d = r.json()
        retrieved = iso(utcnow())
        hourly = d["hourly"]
        rows = []
        for var in WEATHER_VARS:
            for ts, v in zip(hourly["time"], hourly[var], strict=True):
                rows.append(
                    (
                        "open_meteo",
                        "best_match",
                        name,
                        var,
                        retrieved,
                        "retrieval_time",
                        iso(datetime.fromtimestamp(ts, UTC)),
                        v,
                        WEATHER_UNITS[var],
                        retrieved,
                        sha,
                    )
                )
        with store.connect() as c:
            c.executemany("INSERT OR IGNORE INTO forecast_vintages VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        total += len(rows)
    return total
