"""Day-ahead feature rows for T18 (national demand, small-scale solar surplus per site).

Issue time ("origin") for delivery day D (Helsinki) is 12:00 Helsinki on D-1, the moment Fingrid publishes its
day-ahead forecasts. One row per delivery hour.

Leakage defence: `rows_for_day` reads only from a `Series` bundle. Research loads the bundle once from the full
archive (fast); `series_as_of` reloads it as it existed at the origin (`published_at <= origin`). The test suite
asserts both give identical rows, so any feature that peeks past the origin is caught.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ..data.forecast_inputs import FC_POINTS, FC_VARS
from ..data.store import Store, iso
from ..domain.fi_market import hourly

HEL = ZoneInfo("Europe/Helsinki")
SURPLUS_FINAL_DAYS = (
    12  # Fingrid 362 values are final only after the 11-day correction window (stamped +12 d)
)
SOLAR_LAG_DAYS = 14  # 12 d to be final + up to 36 h between the origin and the last delivery hour


def origin_of(day: date) -> datetime:
    return datetime.combine(day - timedelta(days=1), time(12), HEL).astimezone(UTC)


def delivery_hours(day: date) -> list[datetime]:
    s = datetime.combine(day, time(0), HEL).astimezone(UTC)
    e = datetime.combine(day + timedelta(days=1), time(0), HEL).astimezone(UTC)
    return [s + timedelta(hours=k) for k in range(int((e - s).total_seconds() // 3600))]


# ---------------------------------------------------------------- Finnish public holidays (+ de facto eves)
def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    return date(y, month, (h + l_ - 7 * m + 114) % 31 + 1)


def holidays(y: int) -> set[date]:
    ea = _easter(y)
    midsummer_eve = next(date(y, 6, d) for d in range(19, 26) if date(y, 6, d).weekday() == 4)
    all_saints = next(
        date(y, m, d)
        for m, d in ((10, 31), (11, 1), (11, 2), (11, 3), (11, 4), (11, 5), (11, 6))
        if date(y, m, d).weekday() == 5
    )
    return {
        date(y, 1, 1),
        date(y, 1, 6),
        ea - timedelta(days=2),
        ea,
        ea + timedelta(days=1),
        date(y, 5, 1),
        ea + timedelta(days=39),
        ea + timedelta(days=49),
        midsummer_eve,
        midsummer_eve + timedelta(days=1),
        all_saints,
        date(y, 12, 6),
        date(y, 12, 24),
        date(y, 12, 25),
        date(y, 12, 26),
    }


def solar_elevation_deg(t: datetime, lat: float = 62.0, lon: float = 25.0) -> float:
    """Approximate solar elevation (NOAA-style, accurate to ~0.5 deg; enough for a feature)."""
    doy = t.timetuple().tm_yday
    g = 2 * math.pi / 365 * (doy - 1 + (t.hour + t.minute / 60 - 12) / 24)
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    eqt = 229.18 * (
        0.000075
        + 0.001868 * math.cos(g)
        - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g)
        - 0.040849 * math.sin(2 * g)
    )
    tst = t.hour * 60 + t.minute + 30 + eqt + 4 * lon  # mid-hour, true solar time in minutes (UTC input)
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    return math.degrees(
        math.asin(math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha))
    )


# ---------------------------------------------------------------- series bundle
@dataclass
class Series:
    t0: datetime  # UTC hour of index 0
    demand: np.ndarray
    tso_demand: np.ndarray
    solar_da: np.ndarray
    surplus_kwh: np.ndarray
    sites: np.ndarray
    temp: np.ndarray  # population-weighted previous_day2 temperature
    ghi: np.ndarray
    cloud: np.ndarray

    def idx(self, t: datetime) -> int:
        return int((t - self.t0).total_seconds() // 3600)

    def at(self, arr: np.ndarray, i: int) -> float:
        return float(arr[i]) if 0 <= i < len(arr) else float("nan")


def _weather(store: Store, start: datetime, end: datetime, as_of: datetime | None) -> dict[str, np.ndarray]:
    store.ensure_weather(start, end)
    n = int((end - start).total_seconds() // 3600)
    acc = {v: np.zeros(n) for v in FC_VARS}
    wsum = {v: np.zeros(n) for v in FC_VARS}
    q = (
        "SELECT DISTINCT location, variable, target_start_utc, value FROM forecast_vintages "
        "WHERE source_id='open_meteo' AND model='previous_day2' AND target_start_utc >= ? AND target_start_utc < ?"
    )
    params: list = [iso(start), iso(end)]
    if as_of is not None:
        q += " AND issue_time_utc <= ?"
        params.append(iso(as_of))
    with store.connect() as c:
        for point, var, valid, value in c.execute(q, params):
            if point not in FC_POINTS or var not in acc:
                continue
            i = int((datetime.fromisoformat(valid.replace("Z", "+00:00")) - start).total_seconds() // 3600)
            if 0 <= i < n:
                w = FC_POINTS[point][1]
                acc[var][i] += w * value
                wsum[var][i] += w
    out = {}
    for v in FC_VARS:
        with np.errstate(invalid="ignore", divide="ignore"):
            out[v] = np.where(
                wsum[v] > 0.6, acc[v] / np.maximum(wsum[v], 1e-9), np.nan
            )  # need most of the weight
    return out


def load_series(store: Store, start: datetime, end: datetime, as_of: datetime | None = None) -> Series:
    """Hourly bundle on [start, end). With as_of, only what was published by then is visible."""
    w = _weather(store, start, end, as_of)
    return Series(
        t0=start,
        demand=hourly(store, "consumption_mw", "FI", start, end, "fingrid", as_of),
        tso_demand=hourly(store, "consumption_forecast_da_mw", "FI", start, end, "fingrid", as_of),
        solar_da=hourly(store, "solar_forecast_da_mw", "FI", start, end, "fingrid", as_of),
        surplus_kwh=hourly(store, "smallscale_solar_surplus_kwh", "FI", start, end, "fingrid", as_of),
        sites=hourly(store, "smallscale_solar_sites", "FI", start, end, "fingrid", as_of),
        temp=w["temperature_2m"],
        ghi=w["shortwave_radiation"],
        cloud=w["cloud_cover"],
    )


def series_as_of(store: Store, day: date, lookback_days: int = 21) -> Series:
    """The bundle exactly as it existed at the origin of `day` (used by live forecasting and the leakage test)."""
    o = origin_of(day)
    start = datetime.combine(day - timedelta(days=lookback_days), time(0), HEL).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), HEL).astimezone(UTC) + timedelta(hours=1)
    return load_series(store, start, end, as_of=o)


# ---------------------------------------------------------------- rows
DEMAND_FEATURES = [
    "hour",
    "dow",
    "holiday",
    "offday",
    "doy_sin",
    "doy_cos",
    "temp",
    "hdd",
    "ghi",
    "cloud",
    "lag_d2",
    "lag_d7",
    "level24",
]
SOLAR_FEATURES = ["hour", "doy_sin", "doy_cos", "elev", "ghi", "cloud", "temp", "lag14", "clim14_20"]


def _per_site(s: Series, i: int) -> float:
    k, n = s.at(s.surplus_kwh, i), s.at(s.sites, i)
    return k / n if n and n > 0 and not math.isnan(k) else float("nan")


def rows_for_day(s: Series, day: date, task: str) -> list[dict]:
    """Feature rows + target + benchmarks for every delivery hour of `day`."""
    o = origin_of(day)
    io = s.idx(o)
    hol = holidays(day.year)
    out = []
    for t in delivery_hours(day):
        i = s.idx(t)
        lt = t.astimezone(HEL)
        doy = 2 * math.pi * lt.timetuple().tm_yday / 365.25
        base = {
            "day": day.isoformat(),
            "t_utc": iso(t),
            "hour": lt.hour,
            "doy_sin": math.sin(doy),
            "doy_cos": math.cos(doy),
            "temp": s.at(s.temp, i),
            "ghi": s.at(s.ghi, i),
            "cloud": s.at(s.cloud, i),
        }
        if task == "demand":
            lvl = s.demand[
                max(0, io - 26) : max(0, io - 2)
            ]  # 24 h ending 2 h before the origin (published by then)
            out.append(
                {
                    **base,
                    "dow": lt.weekday(),
                    "holiday": int(lt.date() in hol),
                    "offday": int(lt.weekday() >= 5 or lt.date() in hol),
                    "hdd": max(0.0, 17.0 - base["temp"]) if not math.isnan(base["temp"]) else float("nan"),
                    "lag_d2": s.at(s.demand, i - 48),
                    "lag_d7": s.at(s.demand, i - 168),
                    "level24": float(np.nanmean(lvl))
                    if len(lvl) and not np.isnan(lvl).all()
                    else float("nan"),
                    "y": s.at(s.demand, i),
                    "tso": s.at(s.tso_demand, i),
                }
            )
        elif task == "solar":
            lag = SOLAR_LAG_DAYS * 24
            clim = [_per_site(s, i - 24 * d) for d in range(SOLAR_LAG_DAYS, SOLAR_LAG_DAYS + 7)]
            clim = [c for c in clim if not math.isnan(c)]
            out.append(
                {
                    **base,
                    "elev": solar_elevation_deg(t),
                    "lag14": _per_site(s, i - lag),
                    "clim14_20": float(np.mean(clim)) if clim else float("nan"),
                    "solar_da": s.at(s.solar_da, i),
                    "y": _per_site(s, i),
                    "sites": s.at(s.sites, i),
                }
            )
        else:
            raise ValueError(task)
    return out
