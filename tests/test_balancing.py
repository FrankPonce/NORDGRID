"""Grid-balancing income in the battery comparison: counted by default, split out, and optional."""

from datetime import date, timedelta

import pytest

from nordgrid.data.store import parse_iso
from nordgrid.devtools.fixtures import seed_reserve
from nordgrid.services import home
from nordgrid.services.common import NordgridError

OPTION = [{"label": "10", "capex_eur": 5000, "battery": {"capacity_kwh": 10, "max_charge_kw": 5, "max_discharge_kw": 5}}]


@pytest.fixture
def reserve_store(store):
    seed_reserve(store, date(2026, 2, 20), date(2026, 4, 3))
    seed_reserve(store, date(2026, 10, 12), date(2026, 10, 28))
    return store


def test_income_is_counted_by_default_and_split_out(reserve_store):
    r = home.compare_investments({}, OPTION, step_h=1.0)
    p = r["payload"]
    assert p["balancing"]["counted"] and p["balancing"]["household_share"] == 0.75
    for row in p["options"][0]["by_policy"].values():
        assert row["annual_savings_eur"] == pytest.approx(row["bill_savings_eur"] + row["balancing_income_eur"], abs=0.02)
        assert row["balancing_income_eur"] > 0
    row = p["options"][0]["by_policy"]["optimised"]
    # never more than the whole power offered both ways in every hour at the average price
    assert row["balancing_income_eur"] < 5 * p["balancing"]["paid_eur_per_kw_year"] * 1.3
    assert any("fallen" in w for w in r["warnings"])


def test_a_share_of_zero_leaves_it_out(reserve_store):
    p = home.compare_investments({}, OPTION, step_h=1.0, balancing_share=0)["payload"]
    row = p["options"][0]["by_policy"]["optimised"]
    assert not p["balancing"]["counted"] and row["balancing_income_eur"] == 0
    assert row["annual_savings_eur"] == row["bill_savings_eur"]
    with pytest.raises(NordgridError):
        home.compare_investments({}, OPTION, balancing_share=1.5)


def test_expected_prices_come_from_earlier_days_only(reserve_store):
    y = home._year(home._validate({}), 1.0)
    m, covered = home._balancing(y, 1.0)
    assert covered == 1.0
    k = 24 * 20 + 5
    t = y["starts"][k]
    a, b = t - timedelta(days=7), t
    past = [
        r["value"]
        for r in reserve_store.observations("fcr_d_up_eur_mw", "FI", a, b)
        if parse_iso(r["interval_start_utc"]).hour == t.hour
    ]
    assert len(past) == 7
    assert m.up_seen[k] == pytest.approx(sum(past) / 7 * home.BALANCING_AVAILABILITY / 1000)


def test_the_2025_figure_scales_only_the_balancing_part(reserve_store):
    p = home.compare_investments({}, OPTION, step_h=1.0)["payload"]
    row = p["options"][0]["by_policy"]["optimised"]
    level = home.BALANCING_2025 * 0.75 * home.BALANCING_AVAILABILITY / p["balancing"]["paid_eur_per_kw_year"]
    annual = row["bill_savings_eur"] + level * row["balancing_income_eur"]
    same = home._finance(5000, annual, 15, 0.04, 0.02, 0.0)["simple_payback_years"]
    assert row["payback_years_if_balancing_paid_as_in_2025"] == pytest.approx(same, abs=0.02)


def test_solar_alone_is_compared_with_a_house_without_panels(store):
    option = {"label": "6 kWp", "capex_eur": 7000, "solar_kwp_added": 6}
    bare = {"solar": {"capacity_kwp": 0}}
    a, b = (
        home.compare_investments(bare, [o], step_h=1.0)["payload"]["options"][0]
        for o in (option, {**option, "upkeep_eur_per_year": 60})
    )
    x, y = a["by_policy"]["no_battery"], b["by_policy"]["no_battery"]
    assert x["annual_savings_eur"] > 0 and x["balancing_income_eur"] == 0
    assert x["annual_savings_eur"] - y["annual_savings_eur"] == pytest.approx(60, abs=0.02)
    assert a["solar"]["produced_kwh_per_year"] > 0 and 0 < a["solar"]["used_at_home"] < 1
