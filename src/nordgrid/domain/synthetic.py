"""Explicitly SYNTHETIC household load and solar profiles.

These generators exist so that the demo works without private household data.
Every output produced from them is labelled ``synthetic`` on all surfaces. They
are deterministic (seeded by date) so runs are reproducible.

Load: daily shape with morning/evening peaks, weekend variation, and a heating
component driven by a *synthetic* seasonal temperature curve for southern
Finland. Scaled so that a full non-leap year sums to ``annual_kwh``.

Solar: clear-sky irradiance from solar geometry (Haurwitz model) projected on a
tilted plane, multiplied by a constant clearness factor. This is NOT a yield
estimate for a real site; replace with archived irradiance (Open-Meteo) for
historical replay (roadmap item, see docs/data_sources.md).
"""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from .models import Consumption, Location, Solar

HEL = ZoneInfo("Europe/Helsinki")
SYNTHETIC_CLEARNESS = 0.55
PV_SYSTEM_LOSSES = 0.86

# Relative hourly appliance load (local time), mean ~1.0
_DAY_SHAPE = np.array(
    [
        0.55,
        0.5,
        0.48,
        0.47,
        0.48,
        0.55,
        0.85,
        1.25,
        1.2,
        0.95,
        0.85,
        0.85,
        0.9,
        0.85,
        0.85,
        0.95,
        1.15,
        1.55,
        1.75,
        1.7,
        1.55,
        1.35,
        1.0,
        0.72,
    ]
)


def synthetic_temperature_c(local_dt: datetime) -> float:
    """Smooth synthetic temperature for southern Finland (not observed weather)."""
    doy = local_dt.timetuple().tm_yday
    seasonal = 5.5 - 11.5 * math.cos(2 * math.pi * (doy - 20) / 365.25)
    diurnal = 2.5 * math.cos(2 * math.pi * (local_dt.hour - 15) / 24)
    return seasonal + diurnal


def _noise(local_dt: datetime) -> float:
    h = hashlib.sha256(local_dt.strftime("%Y%m%d%H").encode()).digest()
    return (h[0] / 255.0 - 0.5) * 0.2  # +-10 %, deterministic


def _raw_load_kw(local_dt: datetime, heating: str) -> tuple[float, float]:
    h = local_dt.hour + local_dt.minute / 60
    hi = int(h) % 24
    frac = h - int(h)
    shape = _DAY_SHAPE[hi] * (1 - frac) + _DAY_SHAPE[(hi + 1) % 24] * frac
    if local_dt.weekday() >= 5:
        shape = 0.85 * shape + 0.15 * 1.1
    appliances = shape * (1 + _noise(local_dt))
    heat = 0.0
    if heating != "none":
        hdd = max(0.0, 17.0 - synthetic_temperature_c(local_dt))
        heat = hdd * (1.0 if heating == "electric" else 0.4)
    return appliances, heat


_SCALE_CACHE: dict[tuple, tuple[float, float]] = {}


def _scales(c: Consumption) -> tuple[float, float]:
    """Scale factors so a reference year totals annual_kwh (appliance share fixed by heating type)."""
    key = (c.annual_kwh, c.heating)
    if key not in _SCALE_CACHE:
        start = datetime(2025, 1, 1, tzinfo=HEL)
        a_sum = h_sum = 0.0
        for i in range(365 * 24):
            a, h = _raw_load_kw(start + timedelta(hours=i), c.heating)
            a_sum += a
            h_sum += h
        heat_share = {"none": 0.0, "electric": 0.6, "heat_pump": 0.4}[c.heating]
        a_scale = c.annual_kwh * (1 - heat_share) / a_sum
        h_scale = c.annual_kwh * heat_share / h_sum if h_sum > 0 else 0.0
        _SCALE_CACHE[key] = (a_scale, h_scale)
    return _SCALE_CACHE[key]


def disturbance(day: np.ndarray, hour: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Day-to-day variation around the smooth profiles: factors for use and for sun, both averaging one.

    Use: hourly lognormal noise that fades over a few hours (sd 0.30, 0.7 per hour). Sun: a cloudiness per day and a
    little noise per hour. The same date always gets the same factors, so a replay can be repeated. Research E1's setup.
    """
    use, sun = np.empty(len(day)), np.empty(len(day))
    for d in np.unique(day):
        rng = np.random.default_rng([20261222, int(d)])
        e = rng.normal(size=24)
        z = np.empty(24)
        z[0] = e[0]
        for k in range(1, 24):
            z[k] = 0.7 * z[k - 1] + math.sqrt(1 - 0.49) * e[k]
        cloud = rng.beta(2, 1.3) / (2 / 3.3) * np.clip(1 + 0.15 * rng.normal(size=24), 0, None)
        w = day == d
        use[w], sun[w] = np.exp(0.30 * z - 0.045)[hour[w]], cloud[hour[w]]
    return use, sun


_PROFILE_CACHE: dict[tuple, np.ndarray] = {}
_CACHE_MAX = 4000


def _cached(key: tuple, build) -> np.ndarray:
    """Deterministic profiles are memoised (full-year replays rebuild the same day for every option)."""
    hit = _PROFILE_CACHE.get(key)
    if hit is None:
        if len(_PROFILE_CACHE) >= _CACHE_MAX:
            _PROFILE_CACHE.clear()
        hit = _PROFILE_CACHE[key] = build()
    return hit.copy()


def load_profile_kw(starts_utc: list[datetime], dt_h: float, c: Consumption) -> np.ndarray:
    key = (
        "load",
        starts_utc[0].isoformat() if starts_utc else "",
        len(starts_utc),
        dt_h,
        c.model_dump_json(),
    )
    return _cached(key, lambda: _load_profile_kw(starts_utc, dt_h, c))


def _load_profile_kw(starts_utc: list[datetime], dt_h: float, c: Consumption) -> np.ndarray:
    a_scale, h_scale = _scales(c)
    out = np.empty(len(starts_utc))
    for i, s in enumerate(starts_utc):
        mid = (s + timedelta(hours=dt_h / 2)).astimezone(HEL)
        a, h = _raw_load_kw(mid, c.heating)
        if c.routine_shift_h:  # only habits move; heating follows the weather
            a, _ = _raw_load_kw(mid - timedelta(hours=c.routine_shift_h), "none")
        out[i] = a * a_scale + h * h_scale
    return out


def _sun_position(ts_utc: datetime, lat: float, lon: float) -> tuple[float, float]:
    """Return (elevation_rad, azimuth_rad from north, clockwise). NOAA-style approximation."""
    doy = ts_utc.timetuple().tm_yday
    hour = ts_utc.hour + ts_utc.minute / 60 + ts_utc.second / 3600
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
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
    tst = hour * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    phi = math.radians(lat)
    cos_zen = math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cos_zen)))
    elev = math.pi / 2 - zen
    az = math.atan2(math.sin(ha), math.cos(ha) * math.sin(phi) - math.tan(decl) * math.cos(phi)) + math.pi
    return elev, az % (2 * math.pi)


def solar_profile_kw(starts_utc: list[datetime], dt_h: float, solar: Solar, loc: Location) -> np.ndarray:
    key = (
        "pv",
        starts_utc[0].isoformat() if starts_utc else "",
        len(starts_utc),
        dt_h,
        solar.model_dump_json(),
        loc.model_dump_json(),
    )
    return _cached(key, lambda: _solar_profile_kw(starts_utc, dt_h, solar, loc))


def _solar_profile_kw(starts_utc: list[datetime], dt_h: float, solar: Solar, loc: Location) -> np.ndarray:
    out = np.zeros(len(starts_utc))
    if solar.capacity_kwp <= 0:
        return out
    tilt = math.radians(solar.tilt_deg)
    paz = math.radians(solar.azimuth_deg)
    sub = 4
    for i, s in enumerate(starts_utc):
        acc = 0.0
        for k in range(sub):
            ts = s + timedelta(hours=dt_h * (k + 0.5) / sub)
            elev, az = _sun_position(ts.astimezone(UTC), loc.latitude, loc.longitude)
            if elev <= 0:
                continue
            cz = math.sin(elev)
            ghi = 1098 * cz * math.exp(-0.057 / cz)  # Haurwitz clear-sky W/m2
            dni = ghi * 0.8 / max(cz, 0.05)
            dhi = ghi * 0.2
            cos_inc = math.cos(math.pi / 2 - elev) * math.cos(tilt) + math.sin(math.pi / 2 - elev) * math.sin(
                tilt
            ) * math.cos(az - paz)
            poa = max(0.0, dni * cos_inc) * min(1.0, cz * 3) + dhi * (1 + math.cos(tilt)) / 2
            acc += poa
        out[i] = solar.capacity_kwp * (acc / sub) / 1000.0 * SYNTHETIC_CLEARNESS * PV_SYSTEM_LOSSES
    return np.minimum(out, solar.capacity_kwp)
