"""E6: do a home battery (grid-balancing income included) and solar panels pay back, and how much does the year matter?

uv run python research/e6_balancing.py       # needs the local price and Fingrid archive; about 2 minutes

The payback method of the site (services/home.py), run on the calendar years 2024 and 2025 and on the last 365 days.
Battery prices are those of two packages on sale in September 2026 (docs/data_sources.md); solar prices are typical quotes.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HOMES = {
    "6,000 kWh, no solar": {},
    "6,000 kWh, 6 kWp solar": {"solar": {"capacity_kwp": 6}},
    "18,000 kWh with heat pump, 8 kWp solar": {
        "consumption": {"annual_kwh": 18000, "heating": "heat_pump"},
        "solar": {"capacity_kwp": 8},
    },
}
BATTERIES = [
    {"label": f"{k} kWh, {w} kW", "capex_eur": c, "battery": {"capacity_kwh": k, "max_charge_kw": w, "max_discharge_kw": w}}
    for k, w, c in ((11.5, 10, 6700), (15.4, 10, 8200))
]
SOLAR = [
    {"label": f"{k} kWp", "capex_eur": c, "solar_kwp_added": k, "upkeep_eur_per_year": 60} for k, c in ((4, 5500), (6, 7000), (10, 10500))
]
PERIODS = {"2024": "2024-12-31T22:00:00Z", "2025": "2025-12-31T22:00:00Z", "last 365 days": None}


def run(job: tuple[str, str]) -> dict:
    from nordgrid.data.store import iso, parse_iso
    from nordgrid.services import home

    period, name = job
    store, end = home.get_store(), PERIODS[period]
    if end:  # the replay takes the last 365 whole days before the end of the archive: pretend it ends here
        from datetime import timedelta

        whole = store.coverage
        until = iso(parse_iso(end) + timedelta(days=1))
        store.coverage = lambda m, z: {**whole(m, z), **({"last_interval_end_utc": until} if m == "da_price" else {})}
    p = home.compare_investments(HOMES[name], BATTERIES)["payload"]
    assert not end or p["method"]["sample_period"][1] == f"{period}-12-31"
    assert end or p["method"]["sample_period"][1] > "2026-01-01"  # no override left over from another job
    bare = {**HOMES[name], "solar": {"capacity_kwp": 0}}
    sun = home.compare_investments(bare, SOLAR, lifetime_years=25, annual_savings_degradation=0.005)["payload"]
    keep = ("annual_savings_eur", "simple_payback_years", "npv_eur")
    return {
        "solar_on_the_same_home_without_panels": {
            o["label"]: {"price_eur": o["capex_eur"], **o["solar"], **{k: o["by_policy"]["no_battery"][k] for k in keep}}
            for o in sun["options"]
        },
        "period": period,
        "days": [*p["method"]["sample_period"], p["method"]["days"]],
        "home": name,
        "reserve_eur_per_kw_year_to_household": p["balancing"]["paid_eur_per_kw_year"],
        "batteries": {
            o["label"]: {
                "price_eur": o["capex_eur"],
                **{
                    k: o["by_policy"]["optimised"][k]
                    for k in ("annual_savings_eur", "bill_savings_eur", "balancing_income_eur", "simple_payback_years", "payback_years_if_balancing_paid_as_in_2025", "npv_eur")
                },
            }
            for o in p["options"]
        },
    }


def main() -> None:
    with ProcessPoolExecutor(3, max_tasks_per_child=1) as pool:
        rows = list(pool.map(run, [(p, h) for p in PERIODS for h in HOMES]))
    out = Path(__file__).parent / "results" / "e6_balancing.json"
    out.write_text(json.dumps({"method": "year_without_hindsight_v2", "lifetime_years": {"battery": 15, "solar": 25}, "rows": rows}, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        for b, v in r["batteries"].items():
            print(r["period"], "|", r["home"], "|", b, "|", v)
        for b, v in r["solar_on_the_same_home_without_panels"].items():
            print(r["period"], "|", r["home"], "|", b, "|", v)


if __name__ == "__main__":
    sys.exit(main())
