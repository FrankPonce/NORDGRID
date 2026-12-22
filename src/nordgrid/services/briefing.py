"""Daily market briefing (PR-10, roadmap T15, master §02 "Daily briefings").

Structured facts first (each with value, unit, status and source); prose second, rendered deterministically from
those facts. `check_text` verifies that every number in a text appears among the facts, which is the guard any
optional language-model phrasing must pass ("may verbalise verified facts but must not invent values").
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ..data.store import iso, utcnow
from ..domain.fi_market import hourly
from ..eval.engine import B01, delivery_targets
from .common import NordgridError, envelope, get_store, source_refs

BRU = ZoneInfo("Europe/Brussels")
HEL = ZoneInfo("Europe/Helsinki")


def _fact(
    facts: dict, fid: str, label: str, value, unit: str, status: str, source: str, digits: int = 1
) -> None:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return
    if isinstance(value, float):
        value = round(value, digits)
    facts[fid] = {"id": fid, "label": label, "value": value, "unit": unit, "status": status, "source": source}


def _quarter_prices(store, zone: str, day: date, as_of: datetime):
    start, end = delivery_targets(day)[0][0], delivery_targets(day)[-1][1]
    rows = store.observations("da_price", zone, start, end, as_of=as_of)
    return (
        [
            (
                datetime.fromisoformat(r["interval_start_utc"].replace("Z", "+00:00")),
                datetime.fromisoformat(r["interval_end_utc"].replace("Z", "+00:00")),
                r["value"],
            )
            for r in rows
        ],
        start,
        end,
    )


def _local(t: datetime) -> str:
    return t.astimezone(HEL).strftime("%H:%M")


def build(day: str | None = None, as_of: str | None = None) -> dict:
    store = get_store()
    now = datetime.fromisoformat(as_of.replace("Z", "+00:00")) if as_of else utcnow()
    d = date.fromisoformat(day) if day else (now.astimezone(BRU).date() + timedelta(days=1))
    facts: dict = {}
    notes: list[str] = []
    q, start, end = _quarter_prices(store, "FI", d, now)
    expected = len(delivery_targets(d))
    published = (
        len(q) > 0 and sum((e - s).total_seconds() for s, e, _ in q) >= (end - start).total_seconds() - 1
    )
    src_prices = "Energy-Charts (FI day-ahead, SDAC)"

    if published:
        vals = np.array([v for _, _, v in q])
        imin, imax = int(np.argmin(vals)), int(np.argmax(vals))
        _fact(
            facts,
            "price_mean",
            "Average day-ahead price",
            float(vals.mean()),
            "EUR/MWh",
            "published",
            src_prices,
        )
        _fact(facts, "price_min", "Lowest price", float(vals[imin]), "EUR/MWh", "published", src_prices)
        facts["price_min_time"] = {
            "id": "price_min_time",
            "label": "Lowest price at",
            "value": _local(q[imin][0]),
            "unit": "Helsinki time",
            "status": "published",
            "source": src_prices,
        }
        _fact(facts, "price_max", "Highest price", float(vals[imax]), "EUR/MWh", "published", src_prices)
        facts["price_max_time"] = {
            "id": "price_max_time",
            "label": "Highest price at",
            "value": _local(q[imax][0]),
            "unit": "Helsinki time",
            "status": "published",
            "source": src_prices,
        }
        _fact(
            facts,
            "negative_intervals",
            "Intervals with negative prices",
            int(np.sum(vals < 0)),
            "count",
            "published",
            src_prices,
        )
        prev, _, _ = _quarter_prices(store, "FI", d - timedelta(days=1), now)
        if prev:
            _fact(
                facts,
                "price_change_vs_prev_day",
                "Change in average vs previous day",
                float(vals.mean() - np.mean([v for _, _, v in prev])),
                "EUR/MWh",
                "published",
                src_prices,
            )
        # battery implication: cheapest and dearest 2-hour windows (8 quarter-hours, or 2 hours before 15-min MTU)
        k = max(1, int(round(2 * 3600 / (q[0][1] - q[0][0]).total_seconds())))
        if len(vals) > k:
            roll = np.convolve(vals, np.ones(k) / k, mode="valid")
            lo, hi = int(np.argmin(roll)), int(np.argmax(roll))
            _fact(
                facts,
                "cheapest_2h_mean",
                "Cheapest 2-hour window average",
                float(roll[lo]),
                "EUR/MWh",
                "published",
                src_prices,
            )
            facts["cheapest_2h_start"] = {
                "id": "cheapest_2h_start",
                "label": "Cheapest 2-hour window starts",
                "value": _local(q[lo][0]),
                "unit": "Helsinki time",
                "status": "published",
                "source": src_prices,
            }
            _fact(
                facts,
                "dearest_2h_mean",
                "Most expensive 2-hour window average",
                float(roll[hi]),
                "EUR/MWh",
                "published",
                src_prices,
            )
            facts["dearest_2h_start"] = {
                "id": "dearest_2h_start",
                "label": "Most expensive 2-hour window starts",
                "value": _local(q[hi][0]),
                "unit": "Helsinki time",
                "status": "published",
                "source": src_prices,
            }
            _fact(
                facts,
                "two_hour_spread",
                "Spread between those windows",
                float(roll[hi] - roll[lo]),
                "EUR/MWh",
                "published",
                src_prices,
            )
        # neighbours and decoupling
        fi_h = hourly(store, "da_price", "FI", start, end, None, now)
        for z in (z for z in ("SE1", "SE3", "EE") if z not in store.withheld_prices):
            zh = hourly(store, "da_price", z, start, end, None, now)
            if not np.isnan(zh).all():
                _fact(
                    facts,
                    f"spread_fi_{z.lower()}",
                    f"Average FI minus {z} price",
                    float(np.nanmean(fi_h - zh)),
                    "EUR/MWh",
                    "published",
                    src_prices,
                )
                if z == "SE1":
                    _fact(
                        facts,
                        "decoupled_hours_se1",
                        "Hours where FI differed from SE1 by more than 1 EUR/MWh",
                        int(np.nansum(np.abs(fi_h - zh) > 1)),
                        "hours",
                        "published",
                        src_prices,
                    )
    else:
        notes.append(
            f"Day-ahead prices for {d.isoformat()} are not yet published (expected ~13:00 CET on the day before)."
        )
        # committed forecast for the day, if any (prospective first)
        with store.connect() as c:
            rows = c.execute(
                "SELECT track, value FROM predictions WHERE benchmark=? AND model='fundamental_v2' AND "
                "target_start_utc >= ? AND target_start_utc < ? ORDER BY track DESC",
                (B01, iso(start), iso(end)),
            ).fetchall()
        prosp = [r["value"] for r in rows if r["track"] == "prospective"]
        if prosp:
            _fact(
                facts,
                "forecast_mean",
                "fundamental_v2 forecast average",
                float(np.mean(prosp)),
                "EUR/MWh",
                "predicted",
                "NORDGRID fundamental_v2 (prospective)",
            )
            _fact(
                facts,
                "forecast_max",
                "fundamental_v2 forecast maximum",
                float(np.max(prosp)),
                "EUR/MWh",
                "predicted",
                "NORDGRID fundamental_v2 (prospective)",
            )
        else:
            notes.append("No live forecast was committed for this day.")
            from ..domain.fi_market import CALIBRATED_EXANTE_V2, forecast_day

            try:  # indicative only: computed now from information published so far; never stored or scored
                r = forecast_day(store, d, now, CALIBRATED_EXANTE_V2)
            except Exception:  # noqa: BLE001
                r = None
            if r is not None:
                _fact(
                    facts,
                    "indicative_mean",
                    "fundamental_v2 indicative average",
                    float(np.mean(r[1])),
                    "EUR/MWh",
                    "predicted",
                    "NORDGRID fundamental_v2 (indicative, not committed)",
                )
                _fact(
                    facts,
                    "indicative_max",
                    "fundamental_v2 indicative maximum",
                    float(np.max(r[1])),
                    "EUR/MWh",
                    "predicted",
                    "NORDGRID fundamental_v2 (indicative, not committed)",
                )

    # drivers from Fingrid day-ahead forecasts (published 12:00 EET the day before)
    for metric, fid, label in (
        ("consumption_forecast_da_mw", "demand", "Forecast demand"),
        ("wind_forecast_da_mw", "wind", "Forecast wind output"),
        ("solar_forecast_da_mw", "solar", "Forecast solar output"),
    ):
        cur = hourly(store, metric, "FI", start, end, "fingrid", now)
        if np.isnan(cur).all():
            continue
        _fact(
            facts,
            f"{fid}_mean",
            f"{label}, average",
            float(np.nanmean(cur)),
            "MW",
            "forecast",
            "Fingrid day-ahead forecast",
            0,
        )
        _fact(
            facts,
            f"{fid}_max",
            f"{label}, maximum",
            float(np.nanmax(cur)),
            "MW",
            "forecast",
            "Fingrid day-ahead forecast",
            0,
        )
        prev = hourly(store, metric, "FI", start - timedelta(days=1), end - timedelta(days=1), "fingrid", now)
        if not np.isnan(prev).all():
            _fact(
                facts,
                f"{fid}_change",
                f"{label}, change in average vs previous day",
                float(np.nanmean(cur) - np.nanmean(prev)),
                "MW",
                "forecast",
                "Fingrid day-ahead forecast",
                0,
            )
    nuc = hourly(store, "nuclear_generation_mw", "FI", now - timedelta(days=30), now, "fingrid", now)
    if not np.isnan(nuc).all():
        last = nuc[~np.isnan(nuc)][-1]
        _fact(
            facts,
            "nuclear_latest",
            "Nuclear output, latest measured hour",
            float(last),
            "MW",
            "observed",
            "Fingrid",
            0,
        )
        _fact(
            facts,
            "nuclear_30d_max",
            "Nuclear output, 30-day maximum",
            float(np.nanmax(nuc)),
            "MW",
            "observed",
            "Fingrid",
            0,
        )

    # forecast review: how each B01 model did on this day (needs published prices)
    if published:
        with store.connect() as c:
            rev = c.execute(
                "SELECT p.model, p.track, AVG(s.abs_error) mae FROM predictions p JOIN scores s ON s.prediction_id=p.id "
                "WHERE p.benchmark=? AND p.target_start_utc >= ? AND p.target_start_utc < ? GROUP BY p.model, p.track",
                (B01, iso(start), iso(end)),
            ).fetchall()
        for r in rev:
            _fact(
                facts,
                f"mae_{r['model']}_{r['track']}",
                f"{r['model']} error ({r['track']})",
                float(r["mae"]),
                "EUR/MWh",
                "observed",
                "NORDGRID evaluation engine",
            )
        if rev and not any(r["track"] == "prospective" for r in rev):
            notes.append(
                "Forecast errors shown are from the backtest track; no live forecast was issued for this day."
            )

    text = render(d, facts, notes)
    problems = check_text(text, facts, notes)
    if problems:  # the deterministic renderer must always pass its own check
        raise NordgridError("UNAVAILABLE", "Briefing text failed the fact check", {"problems": problems})
    srcs = source_refs(store, [*store.price_sources, "fingrid"])
    return envelope(
        {
            "delivery_day": d.isoformat(),
            "prices_published": published,
            "expected_intervals": expected,
            "facts": list(facts.values()),
            "notes": notes,
            "text_markdown": text,
            "fact_check": "passed",
        },
        as_of=iso(now),
        units={"price": "EUR/MWh", "power": "MW"},
        sources=srcs,
        assumptions=[
            "Facts are computed from archived data; the text is rendered from those facts only.",
            "Day-ahead prices are SDAC results (published); demand/wind/solar are Fingrid forecasts.",
        ],
        data_status="published" if published else "predicted",
    )


def _v(facts: dict, fid: str, fmt: str = "{:.1f}") -> str | None:
    f = facts.get(fid)
    if f is None:
        return None
    return f["value"] if isinstance(f["value"], str) else fmt.format(f["value"])


def render(d: date, facts: dict, notes: list[str]) -> str:
    L = [f"# Finnish power market — {d.strftime('%a %d %b %Y')}", ""]
    if "price_mean" in facts:
        s = (
            f"Day-ahead prices average **{_v(facts, 'price_mean')} EUR/MWh**, from {_v(facts, 'price_min')} at "
            f"{_v(facts, 'price_min_time')} to {_v(facts, 'price_max')} at {_v(facts, 'price_max_time')} (Helsinki time)."
        )
        if "price_change_vs_prev_day" in facts:
            ch = facts["price_change_vs_prev_day"]["value"]
            s += f" That is {abs(ch):.1f} EUR/MWh {'higher' if ch >= 0 else 'lower'} than the previous day."
        L += [s, ""]
        if facts.get("negative_intervals", {}).get("value"):
            L += [f"{_v(facts, 'negative_intervals', '{}')} intervals clear below zero.", ""]
    elif "forecast_mean" in facts:
        L += [
            f"Prices are not published yet. NORDGRID's committed fundamental forecast averages **{_v(facts, 'forecast_mean')} "
            f"EUR/MWh**, peaking at {_v(facts, 'forecast_max')} (a forecast, not a market result).",
            "",
        ]
    elif "indicative_mean" in facts:
        L += [
            f"Prices are not published yet. NORDGRID's fundamental model indicates an average of about "
            f"**{_v(facts, 'indicative_mean')} EUR/MWh**, peaking at {_v(facts, 'indicative_max')}. This is an indicative run, "
            "not a committed or scored forecast.",
            "",
        ]
    drv = []
    for fid, name in (("demand", "Demand"), ("wind", "Wind output"), ("solar", "Solar output")):
        if f"{fid}_mean" in facts:
            t = f"{name} is forecast to average {_v(facts, f'{fid}_mean', '{:.0f}')} MW (peak {_v(facts, f'{fid}_max', '{:.0f}')} MW)"
            if f"{fid}_change" in facts:
                ch = facts[f"{fid}_change"]["value"]
                t += f", {abs(ch):.0f} MW {'more' if ch >= 0 else 'less'} than the day before"
            drv.append(t + ".")
    if "nuclear_latest" in facts:
        drv.append(
            f"Nuclear produced {_v(facts, 'nuclear_latest', '{:.0f}')} MW in the latest measured hour, against a 30-day "
            f"maximum of {_v(facts, 'nuclear_30d_max', '{:.0f}')} MW."
        )
    if drv:
        L += ["## Drivers", "", *[f"- {x}" for x in drv], ""]
    nb = []
    for z in ("SE1", "SE3", "EE"):
        if f"spread_fi_{z.lower()}" in facts:
            sp = facts[f"spread_fi_{z.lower()}"]["value"]
            nb.append(f"Finland averaged {abs(sp):.1f} EUR/MWh {'above' if sp >= 0 else 'below'} {z}.")
    if "decoupled_hours_se1" in facts:
        nb.append(
            f"Finland separated from SE1 in {_v(facts, 'decoupled_hours_se1', '{}')} hours, a sign of constrained transfer."
        )
    if nb:
        L += ["## Neighbours", "", *[f"- {x}" for x in nb], ""]
    if "cheapest_2h_mean" in facts:
        L += [
            "## For battery owners",
            "",
            f"The cheapest 2-hour window starts at {_v(facts, 'cheapest_2h_start')} ({_v(facts, 'cheapest_2h_mean')} EUR/MWh) and the most "
            f"expensive at {_v(facts, 'dearest_2h_start')} ({_v(facts, 'dearest_2h_mean')} EUR/MWh): a spread of "
            f"{_v(facts, 'two_hour_spread')} EUR/MWh before losses, wear and network charges.",
            "",
        ]
    rev = [f for k, f in facts.items() if k.startswith("mae_")]
    if rev:
        L += [
            "## How the forecasts did",
            "",
            *[
                f"- {f['label']}: {f['value']:.1f} EUR/MWh average error"
                for f in sorted(rev, key=lambda f: f["value"])
            ],
            "",
        ]
    if notes:
        L += ["## Notes", "", *[f"- {n}" for n in notes], ""]
    L += ["_Generated from archived data; every number above is checked against the structured facts._"]
    return "\n".join(L)


_NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?")
_ALLOWED_FREE = {
    "2",
    "30",
    "1",
    "0",
}  # numbers that are part of fixed phrasing ("2-hour", "30-day", "1 EUR/MWh")


def check_text(text: str, facts: dict, notes: list[str] | tuple = ()) -> list[str]:
    """Every number in `text` must match a fact value at the precision shown (or be fixed phrasing / a date / a time).

    `notes` are fixed system messages (e.g. "expected ~13:00 CET"); their numbers are allowed verbatim.
    """
    body = text.split("\n", 1)[1] if "\n" in text else text  # the title holds the date
    allowed: set[str] = set(_ALLOWED_FREE)
    for n in notes:
        allowed.update(_NUM.findall(n))
    for f in facts.values():
        v = f["value"]
        if isinstance(v, str):
            allowed.update(_NUM.findall(v))
            continue
        for fmt in ("{:.0f}", "{:.1f}", "{:.2f}", "{}"):
            allowed.add(fmt.format(abs(v)))
            allowed.add(fmt.format(v))
    problems = []
    for m in _NUM.finditer(body):
        tok = m.group(0)
        if tok not in allowed:
            problems.append(f"number {tok!r} not backed by any fact")
    return problems


__all__ = ["build", "check_text", "render"]
