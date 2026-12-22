"""Deterministic SYNTHETIC price fixtures (source 'synthetic'). Never real market data. Used by tests and e2e."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..data.store import Store, iso

BRU = ZoneInfo("Europe/Brussels")


def fixture_price(t: datetime) -> float:
    """Daily cycle plus a weekly wave, with a negative dip 12-14 UTC."""
    h = t.hour + t.minute / 60
    p = 60 + 45 * math.sin(2 * math.pi * (h - 9) / 24) + 10 * math.sin(2 * math.pi * t.toordinal() / 7)
    if 12 <= h < 14:
        p = -15.0
    return round(p, 2)


def seed_prices(store: Store, start: date, end: date, step_min: int = 15) -> None:
    t = datetime.combine(start, time(0), BRU).astimezone(UTC)
    stop = datetime.combine(end, time(0), BRU).astimezone(UTC)
    rows = []
    while t < stop:
        e = t + timedelta(minutes=step_min)
        day = t.astimezone(BRU).date()
        pub = datetime.combine(day - timedelta(days=1), time(13), BRU).astimezone(UTC)
        rows.append(
            {
                "source_id": "synthetic",
                "metric": "da_price",
                "zone": "FI",
                "interval_start_utc": iso(t),
                "interval_end_utc": iso(e),
                "value": fixture_price(t),
                "unit": "EUR/MWh",
                "published_at": iso(pub),
                "published_at_basis": "auction_rule",
                "ingested_at": iso(pub),
                "payload_sha256": None,
            }
        )
        t = e
    store.upsert_observations(rows)


def seed_reserve(store: Store, start: date, end: date) -> None:
    """SYNTHETIC hourly FCR-D prices, EUR/MW: dearest at night, as in Finland when little water power runs."""
    import math

    from ..data.sources import fingrid_published

    t, stop = (datetime.combine(d, time(0), BRU).astimezone(UTC) for d in (start, end))
    rows = []
    while t < stop:
        e = t + timedelta(hours=1)
        for metric, level in (("fcr_d_up_eur_mw", 4.0), ("fcr_d_down_eur_mw", 3.0)):
            pub, basis = fingrid_published(metric, t, e)
            rows.append(
                {
                    "source_id": "synthetic",
                    "metric": metric,
                    "zone": "FI",
                    "interval_start_utc": iso(t),
                    "interval_end_utc": iso(e),
                    "value": round(level * (1 + 0.6 * math.cos(2 * math.pi * (t.hour - 1) / 24)), 2),
                    "unit": "EUR/MW",
                    "published_at": iso(pub),
                    "published_at_basis": basis,
                    "ingested_at": iso(pub),
                    "payload_sha256": None,
                }
            )
        t = e
    store.upsert_observations(rows)


def seed_fi_day(store: Store, day: date) -> None:
    """SYNTHETIC Fingrid series for the 31 days before `day` plus neighbour prices (the FI fixture with offsets),
    so the Finland market model can run on `day`. Relabels FI fixture prices as energy_charts, as the model reads them."""
    import numpy as np

    from ..domain.fi_market import FI_SERIES, NEIGHBOURS

    start = datetime.combine(day - timedelta(days=31), time(0), ZoneInfo("Europe/Helsinki")).astimezone(UTC)
    hours = [start + timedelta(hours=k) for k in range(33 * 24)]
    base = {
        "consumption_mw": 9000,
        "wind_generation_mw": 2000,
        "nuclear_generation_mw": 4000,
        "hydro_generation_mw": 1500,
        "chp_district_heat_mw": 800,
        "chp_industry_mw": 600,
        "reserve_small_mw": 100,
        "flow_fi_se1_mw": -800,
        "flow_fi_se3_mw": 200,
        "flow_fi_ee_mw": 300,
        "flow_fi_no_mw": 0,
    }
    base["production_mw"] = sum(
        base[k]
        for k in (
            "wind_generation_mw",
            "nuclear_generation_mw",
            "hydro_generation_mw",
            "chp_district_heat_mw",
            "chp_industry_mw",
            "reserve_small_mw",
        )
    )
    # Three cold days early in the month when every border ran full. The model reads border capacity from the 95th percentile of
    # the past 30 days of flow, so without them the cables would look full every day and no scenario would have room to import.
    cold = {"flow_fi_se1_mw": -900, "flow_fi_se3_mw": -1400, "flow_fi_ee_mw": -1100}
    cold["consumption_mw"] = -sum(cold.values())
    rows = []
    for m in FI_SERIES:
        if m not in base:
            continue
        for k, h in enumerate(hours):
            wobble = 400 * np.sin(k / 24 * 2 * np.pi) if m in ("consumption_mw", "flow_fi_se1_mw") else 0.0
            if 48 <= k < 120:
                wobble += cold.get(m, 0)
            rows.append(
                {
                    "source_id": "fingrid",
                    "metric": m,
                    "zone": "FI",
                    "interval_start_utc": iso(h),
                    "interval_end_utc": iso(h + timedelta(hours=1)),
                    "value": base[m] + wobble,
                    "unit": "MW",
                    "published_at": iso(h),
                    "published_at_basis": "test",
                    "ingested_at": iso(h),
                }
            )
    for h in hours:  # SYNTHETIC carbon intensity, highest in the evening
        rows.append(
            {
                "source_id": "fingrid",
                "metric": "co2_consumed_g_per_kwh",
                "zone": "FI",
                "interval_start_utc": iso(h),
                "interval_end_utc": iso(h + timedelta(hours=1)),
                "value": 40.0 + 20 * math.sin(2 * math.pi * (h.hour - 12) / 24),
                "unit": "gCO2/kWh",
                "published_at": iso(h),
                "published_at_basis": "test",
                "ingested_at": iso(h),
            }
        )
    store.upsert_observations(rows)
    with store.connect() as c:
        c.execute("UPDATE observations SET source_id='energy_charts' WHERE metric='da_price' AND zone='FI'")
        if not c.execute(
            "SELECT 1 FROM observations WHERE metric='da_price' AND zone='SE1' LIMIT 1"
        ).fetchone():
            for z, off in zip(NEIGHBOURS, (-10, 0, 15, -20), strict=True):
                c.execute(
                    "INSERT INTO observations SELECT 'energy_charts', metric, ?, interval_start_utc, interval_end_utc, "
                    "value + ?, unit, published_at, published_at_basis, ingested_at, revision, payload_sha256 "
                    "FROM observations WHERE metric='da_price' AND zone='FI'",
                    (z, off),
                )


def seed_forecast_inputs(store: Store, start: date, end: date) -> None:
    """SYNTHETIC T18 inputs on [start, end) stamped with the same publication rules as real ingestion:
    consumption +1 h, Fingrid day-ahead forecasts 12:00 Helsinki D-1, small-scale surplus +12 d, weather
    previous_day2 issued 48 h before validity."""
    hel = ZoneInfo("Europe/Helsinki")
    t = datetime.combine(start, time(0), UTC)
    stop = datetime.combine(end, time(0), UTC)
    rows, wx = [], []
    k = 0
    while t < stop:
        e = t + timedelta(hours=1)
        h = t.hour + 2
        load = (
            9000 + 1500 * math.sin(2 * math.pi * (h - 6) / 24) + 800 * math.cos(2 * math.pi * k / (24 * 365))
        )
        sun = max(0.0, math.sin(2 * math.pi * (h - 6) / 24))
        da_pub = datetime.combine(t.astimezone(hel).date() - timedelta(days=1), time(12), hel).astimezone(UTC)
        for metric, value, unit, pub, basis in (
            ("consumption_mw", load, "MW", e + timedelta(hours=1), "delay_rule"),
            ("consumption_forecast_da_mw", load * 1.01, "MW", da_pub, "publication_rule"),
            ("solar_forecast_da_mw", 300 * sun, "MW", da_pub, "publication_rule"),
            (
                "smallscale_solar_surplus_kwh",
                900 * sun,
                "kWh",
                e + timedelta(days=12),
                "delay_rule_corrected",
            ),
            (
                "smallscale_solar_sites",
                1000 + k / 24,
                "count",
                e + timedelta(days=12),
                "delay_rule_corrected",
            ),
        ):
            rows.append(
                {
                    "source_id": "fingrid",
                    "metric": metric,
                    "zone": "FI",
                    "interval_start_utc": iso(t),
                    "interval_end_utc": iso(e),
                    "value": value,
                    "unit": unit,
                    "published_at": iso(pub),
                    "published_at_basis": basis,
                    "ingested_at": iso(pub),
                }
            )
        for point in ("helsinki", "turku", "tampere", "jyvaskyla", "kuopio", "vaasa", "oulu", "rovaniemi"):
            for var, v, u in (
                ("temperature_2m", 5 - 3 * sun, "degC"),
                ("shortwave_radiation", 400 * sun, "W/m2"),
                ("cloud_cover", 50.0, "%"),
            ):
                wx.append(
                    (
                        "open_meteo",
                        "previous_day2",
                        point,
                        var,
                        iso(t - timedelta(hours=48)),
                        "previous_runs_day2_rule",
                        iso(t),
                        v,
                        u,
                        iso(t - timedelta(hours=48)),
                        None,
                    )
                )  # noqa: E501
        t, k = e, k + 1
    store.upsert_observations(rows)
    with store.connect() as c:
        c.executemany("INSERT OR IGNORE INTO forecast_vintages VALUES (?,?,?,?,?,?,?,?,?,?,?)", wx)
