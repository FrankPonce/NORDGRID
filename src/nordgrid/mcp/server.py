"""MCP adapter (stdio; Streamable HTTP via --http). Thin wrapper over nordgrid.services.

The stdio transport serves the local user, so calls run as the trusted local principal (all scopes, own tenant).
Remote Streamable HTTP must not be exposed beyond localhost until OAuth-compatible auth is added.

Tool names use underscores (market_get_prices) rather than the dotted names of the
spec catalogue (market.get_prices) for compatibility with MCP clients that reject
dots; see ADR-0006. Errors are returned as the same typed envelope as REST.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..services import (
    alerts,
    auth,
    briefing,
    community,
    everyday,
    forecast,
    home,
    jobs,
    lab,
    market,
    market_scene,
    profiles,
    scene,
    shares,
)
from ..services.common import NordgridError

server = MCPServer(
    name="nordgrid",
    instructions=(
        "NORDGRID household energy simulator for Finland. Advisory only; no device control. Typical flow: "
        "market_get_prices -> home_optimise (or scene_create with run=true) -> home_explain_schedule. "
        "All savings are simulated. Check 'warnings', 'data_status' and 'freshness' in every response."
    ),
)


# one sentence for every tool that can follow a market scenario home
SCENARIO = (
    "market_scenario {wind_scale, demand_scale, nuclear_outage_mw, capacity_scale} runs it under a changed market: "
    "published prices plus the market model's hourly change (an approximation, one way, not coupled clearing); the result "
    "carries both ids and the unchanged baseline."
)


def _call(fn, *a, **kw) -> dict[str, Any]:
    try:
        return fn(*a, **kw)
    except NordgridError as e:
        return e.as_envelope()


@server.tool(
    name="market_get_prices",
    description="Published FI day-ahead prices (EUR/MWh) for [start,end) ISO 8601 "
    "timestamps with offset; optional as_of for point-in-time view.",
)
def market_get_prices(start: str, end: str, zone: str = "FI", as_of: str | None = None) -> dict:
    return _call(market.get_prices, start, end, zone, as_of)


@server.tool(
    name="market_get_forecast",
    description="Committed (append-only) day-ahead price forecasts for a CET "
    "delivery day, labelled 'predicted' and separate from published prices.",
)
def market_get_forecast(day: str | None = None, model: str | None = None) -> dict:
    return _call(market.get_forecast, day, model)


@server.tool(
    name="market_get_briefing",
    description="Daily Finnish market briefing for a CET delivery day (default "
    "tomorrow): structured facts (value, unit, status, source) and text whose every number is fact-checked.",
)
def market_get_briefing(day: str | None = None) -> dict:
    return _call(briefing.build, day)


@server.tool(
    name="market_get_scene",
    description="Finland and neighbours for a Helsinki day: hourly published prices, "
    "measured interconnector flows (+ = import), Finnish generation mix and demand, and the model reconstruction.",
)
def market_get_scene(day: str | None = None) -> dict:
    return _call(market_scene.get_scene, day)


@server.tool(
    name="market_simulate",
    description="What-if on a past day with the Finland dispatch model: wind_scale "
    "(0-2), demand_scale (0.8-1.2), nuclear_outage_mw (0-4500), capacity_scale per border {se1,se3,ee} (0-1.5). "
    "Returns base vs scenario prices, imports, unserved energy. Neighbour prices are held fixed.",
)
def market_simulate(
    day: str | None = None,
    wind_scale: float = 1.0,
    demand_scale: float = 1.0,
    nuclear_outage_mw: float = 0.0,
    capacity_scale: dict | None = None,
) -> dict:
    return _call(market_scene.simulate, day, wind_scale, demand_scale, nuclear_outage_mw, capacity_scale)


@server.tool(
    name="market_household_impact",
    description="Carry a market scenario through to a household: re-runs the Finland model, applies its hourly price "
    "change to the published prices and re-optimises the battery. Same scenario inputs as market_simulate plus a "
    "household profile. Returns the day's cost with and without a battery, before and after.",
)
def market_household_impact(
    profile: dict | None = None,
    day: str | None = None,
    wind_scale: float = 1.0,
    demand_scale: float = 1.0,
    nuclear_outage_mw: float = 0.0,
    capacity_scale: dict | None = None,
) -> dict:
    return _call(
        market_scene.household_impact,
        profile or {},
        day,
        wind_scale=wind_scale,
        demand_scale=demand_scale,
        nuclear_outage_mw=nuclear_outage_mw,
        capacity_scale=capacity_scale,
    )


@server.tool(
    name="market_compare",
    description="Up to 4 market scenarios beside the measured day: mean and maximum price, generation by source, imports "
    "per border, unserved energy, CO2 and one household's cost. Each scenario: {label?, wind_scale?, demand_scale?, "
    "nuclear_outage_mw?, capacity_scale?}. Bounds as in market_simulate.",
)
def market_compare(scenarios: list[dict], day: str | None = None, profile: dict | None = None) -> dict:
    return _call(market_scene.compare, day, scenarios, profile or {})


@server.tool(
    name="market_get_drivers",
    description="What moved the Finnish price against a reference day (default a week earlier): sets one input at a time "
    "back and re-solves the market model. Model attribution, not proof of cause.",
)
def market_get_drivers(day: str | None = None, reference_day: str | None = None) -> dict:
    return _call(market_scene.get_drivers, day, reference_day)


@server.tool(
    name="everyday_plan_day",
    description="For a home without solar or battery: the cheapest, usual and dearest time to run each appliance or charge "
    "a car on a day, in euros. loads: FlexLoad objects {id, label, kind: appliance|ev, energy_kwh, duration_h, power_kw, "
    "earliest_hour, latest_hour, usual_hour}; omit for typical ones. " + SCENARIO,
)
def everyday_plan_day(
    day: str, loads: list[dict] | None = None, tariff: dict | None = None, market_scenario: dict | None = None
) -> dict:
    return _call(everyday.plan_day, day, loads, tariff, market_scenario)


@server.tool(
    name="everyday_compare_contracts",
    description="Spot or fixed price? Replays the last 12 months for this yearly use. Returns the fixed price (c/kWh incl. "
    "VAT) at which both cost the same, with and without moving loads, and the cost of a given fixed offer.",
)
def everyday_compare_contracts(
    annual_kwh: float = 2000,
    heating: str = "none",
    fixed_c_per_kwh: float | None = None,
    loads: list[dict] | None = None,
) -> dict:
    return _call(everyday.compare_contracts, annual_kwh, heating, loads, fixed_c_per_kwh)


@server.tool(
    name="community_simulate",
    description="2-6 homes alone and behind one shared connection with identical equipment: costs, joint schedule and four "
    "ways to split the gain (equal, consumption, contribution, marginal/Shapley), with the worst-off home. members: "
    "[{preset: flat|student|family|solar|battery|car|block, label?, profile?}]. shared_chargers: cars charged at common "
    "chargers. series: add per-home power per interval (large). Not a legal settlement. " + SCENARIO,
)
def community_simulate(
    day: str,
    members: list[dict],
    shared_battery: dict | None = None,
    shared_solar_kwp: float = 0.0,
    shared_chargers: int = 0,
    series: bool = False,
    market_scenario: dict | None = None,
) -> dict:
    return _call(
        community.simulate, day, members, shared_battery, shared_solar_kwp, shared_chargers, series, market_scenario
    )


@server.tool(
    name="alerts_preview",
    description="Check an alert rule without creating anything: consent text, how many of the last 30 days would have "
    "fired, an example message and a confirmation token. rule: {kind: price_below|price_above|cheapest_window, "
    "limit_c_per_kwh?, window_hours?, label?}. channel: inbox | ntfy | email (target = topic or address).",
)
def alerts_preview(rule: dict, channel: str = "inbox", target: str | None = None) -> dict:
    return _call(alerts.preview, rule, channel, target)


@server.tool(
    name="alerts_create",
    description="Create the alert previewed by alerts_preview (same rule, channel and target). Set consent=true only after "
    "the owner has read and accepted the consent text. Needs confirmation_token and idempotency_key.",
)
def alerts_create(
    rule: dict,
    confirmation_token: str,
    idempotency_key: str,
    consent: bool,
    channel: str = "inbox",
    target: str | None = None,
) -> dict:
    return _call(alerts.create, rule, confirmation_token, idempotency_key, consent, channel, target)


@server.tool(name="alerts_delete", description="Stop an alert you own and erase its delivery address.")
def alerts_delete(alert_id: str) -> dict:
    return _call(alerts.delete, alert_id)


@server.tool(name="alerts_list", description="Your alerts and their latest messages.")
def alerts_list() -> dict:
    return _call(alerts.list_mine)


@server.tool(
    name="lab_get_overview",
    description="Research lab: models, experiments with their protocols, results and failures, and known limits.",
)
def lab_get_overview() -> dict:
    return _call(lab.overview)


@server.tool(
    name="eval_get_benchmarks",
    description="Continuous evaluation leaderboard (prospective and backtest "
    "tracks reported separately) and prediction hash-chain status.",
)
def eval_get_benchmarks() -> dict:
    return _call(market.get_benchmarks)


@server.tool(
    name="home_validate_profile",
    description="Validate a HouseholdProfile (units in field names). Empty object = synthetic demo house.",
)
def home_validate_profile(profile: dict | None = None) -> dict:
    return _call(home.validate_profile, profile or {})


@server.tool(
    name="home_optimise",
    description="Advisory battery schedule for a local day (YYYY-MM-DD) on published "
    "prices; compares no battery, rule-based and MILP-optimised policies. Returns run_id, cost_eur, "
    "baseline_cost_eur, savings_eur and per-interval schedule. objective: min_cost | min_carbon | balanced. "
    "price_basis='forecast' plans on the stored price forecast before prices are published. profile.flexible_loads adds "
    "appliances and cars. " + SCENARIO,
)
def home_optimise(
    day: str,
    profile: dict | None = None,
    horizon_hours: int = 24,
    reserve_kwh: float | None = None,
    objective: str = "min_cost",
    dry_run: bool = True,
    carbon_eur_per_kg: float = 0.1,
    price_basis: str = "published",
    market_scenario: dict | None = None,
) -> dict:
    return _call(
        home.optimise,
        profile or {},
        day,
        horizon_hours,
        reserve_kwh,
        objective,
        dry_run,
        carbon_eur_per_kg=carbon_eur_per_kg,
        price_basis=price_basis,
        market_scenario=market_scenario,
    )


@server.tool(
    name="home_cost_carbon",
    description="Cost against CO2 for one household day: nine schedules from cheapest to lowest-emission, on Fingrid's "
    "average carbon intensity. The home needs a battery or a movable load.",
)
def home_cost_carbon(day: str, profile: dict | None = None) -> dict:
    return _call(home.cost_carbon_frontier, profile or {}, day)


@server.tool(name="home_get_profile", description="A saved private household profile by profile_id.")
def home_get_profile(profile_id: str) -> dict:
    return _call(profiles.get, profile_id)


@server.tool(
    name="home_backtest",
    description="Historical replay (<=31 days) of all policies with SOC carried across days.",
)
def home_backtest(start_day: str, end_day: str, profile: dict | None = None) -> dict:
    return _call(home.backtest, profile or {}, start_day, end_day)


@server.tool(
    name="home_compare_investments",
    description="Compare up to 4 battery/solar options over the last 365 days, planned without hindsight (by_policy.optimised; by_policy.perfect is the upper bound): annual simulated "
    "savings, NPV, simple payback (null if it never pays back), break-even capex and sensitivity. Each "
    "option: {label, capex_eur, battery:{capacity_kwh,...}|null, solar_kwp_added, own_use_w, upkeep_eur_per_year}. Solar alone: use battery null, lifetime_years 25, and read by_policy.no_battery; to value a first solar roof set the profile's solar.capacity_kwp to 0. "
    " Savings include grid-balancing income (FCR-D), of which the household keeps "
    "balancing_share after its aggregator (default 0.75; 0 leaves it out); bill_savings_eur and balancing_income_eur give the split.",
)
def home_compare_investments(
    options: list[dict],
    profile: dict | None = None,
    lifetime_years: int = 15,
    discount_rate: float = 0.04,
    balancing_share: float = home.BALANCING_SHARE,
) -> dict:
    return _call(
        home.compare_investments,
        profile or {},
        options,
        lifetime_years,
        discount_rate,
        balancing_share=balancing_share,
    )


@server.tool(
    name="home_compare_investments_full_year",
    description="The same comparison as home_compare_investments, "
    "as a background job. Returns job_id; poll jobs_get.",
)
def home_compare_investments_full_year(
    options: list[dict],
    profile: dict | None = None,
    lifetime_years: int = 15,
    discount_rate: float = 0.04,
    balancing_share: float = home.BALANCING_SHARE,
) -> dict:
    return _call(
        jobs.submit_investment,
        auth.LOCAL.tenant,
        {
            "profile": profile or {},
            "options": options,
            "lifetime_years": lifetime_years,
            "discount_rate": discount_rate,
            "balancing_share": balancing_share,
        },
    )


@server.tool(name="jobs_get", description="Status, progress (0..1) and, when done, the result of a job.")
def jobs_get(job_id: str) -> dict:
    return _call(jobs.get, job_id, auth.LOCAL.tenant)


@server.tool(name="jobs_cancel", description="Cancel a queued or running job you own.")
def jobs_cancel(job_id: str) -> dict:
    return _call(jobs.cancel, job_id, auth.LOCAL.tenant)


@server.tool(
    name="home_explain_schedule",
    description="Deterministic reasons, binding constraints and values for a run (all intervals or one).",
)
def home_explain_schedule(run_id: str, interval_index: int | None = None) -> dict:
    return _call(home.explain_schedule, run_id, interval_index)


@server.tool(
    name="scene_create",
    description="Create an isolated household scenario + scene manifest (no WebGL "
    "needed). run=true also optimises for 'day'.",
)
def scene_create(profile: dict | None = None, day: str | None = None, run: bool = False) -> dict:
    return _call(scene.create, profile or {}, day, run)


@server.tool(
    name="scene_configure_asset",
    description="Update one asset (house|solar|battery|grid|tariff) with "
    "partial parameters; requires expected_revision; invalidates results until scene_run. parameters=null "
    "removes the battery.",
)
def scene_configure_asset(
    scene_id: str, asset_id: str, parameters: dict | None, expected_revision: int
) -> dict:
    return _call(scene.configure_asset, scene_id, asset_id, parameters, expected_revision)


@server.tool(name="scene_run", description="Re-optimise a scene's current scenario revision. " + SCENARIO)
def scene_run(
    scene_id: str, day: str | None = None, horizon_hours: int = 24, market_scenario: dict | None = None
) -> dict:
    return _call(scene.run_scene, scene_id, day, horizon_hours, market_scenario)


@server.tool(
    name="scene_set_time",
    description="Select an interval of the current result (no re-solve); returns "
    "the exact values shown by the renderer.",
)
def scene_set_time(scene_id: str, interval_index: int) -> dict:
    return _call(scene.set_time, scene_id, interval_index)


@server.tool(name="scene_get", description="Get a scene manifest.")
def scene_get(scene_id: str) -> dict:
    return _call(scene.get, scene_id)


@server.tool(
    name="grid_get_forecast",
    description="Day-ahead forecast for a Helsinki delivery day (default tomorrow). task='demand' (FI consumption "
    "MW, with Fingrid's own forecast alongside) or 'solar' (small-scale solar surplus kWh per site). Returns p10/p50/p90 "
    "per hour from data available at 12:00 Helsinki the day before, plus the model's locked-test record.",
)
def grid_get_forecast(task: str = "demand", day: str | None = None) -> dict:
    return _call(forecast.get_forecast, task, day)


@server.tool(
    name="scene_highlight",
    description="Mark up to 5 assets and/or a metric (power_flow|price|soc|cost) with an optional plain-text note "
    "(<=140 chars). Presentation only: the scenario revision and results are unchanged.",
)
def scene_highlight(
    scene_id: str, asset_ids: list[str] | None = None, metric: str | None = None, note: str | None = None
) -> dict:
    return _call(scene.highlight, scene_id, asset_ids or [], metric, note)


@server.tool(
    name="scene_compare",
    description="Compare two scenes with current results: cost, savings, peak import, import and battery "
    "throughput (b minus a), changed parameters, and per-interval cost deltas when both cover the same day.",
)
def scene_compare(scene_a: str, scene_b: str) -> dict:
    return _call(scene.compare, scene_a, scene_b)


@server.tool(
    name="scene_share_preview",
    description="Show exactly what a share link would publish (redacted by default: no consumption, schedule, "
    "location or euro amounts; prices only if their licence allows) and get a confirmation token. Creates nothing.",
)
def scene_share_preview(scene_id: str, expires_hours: int = 24, include_details: bool = False) -> dict:
    return _call(shares.preview, scene_id, expires_hours, include_details)


@server.tool(
    name="scene_share",
    description="Create the share link previewed by scene_share_preview (same parameters + confirmation_token + "
    "idempotency_key). Expires after expires_hours (1..168); revoke with scene_share_revoke.",
)
def scene_share(
    scene_id: str,
    confirmation_token: str,
    idempotency_key: str,
    expires_hours: int = 24,
    include_details: bool = False,
) -> dict:
    return _call(shares.create, scene_id, confirmation_token, idempotency_key, expires_hours, include_details)


@server.tool(name="scene_share_revoke", description="Revoke one of your share links immediately.")
def scene_share_revoke(share_id: str) -> dict:
    return _call(shares.revoke, share_id)


@server.tool(name="scene_shares_list", description="List your share links with expiry and revocation status.")
def scene_shares_list() -> dict:
    return _call(shares.list_mine)


@server.resource("nordgrid://methodology", name="methodology", mime_type="text/markdown")
def methodology() -> str:
    from ..data.store import ROOT

    return (ROOT / "docs" / "methodology.md").read_text(encoding="utf-8")


@server.resource("nordgrid://model-cards", name="model-cards", mime_type="text/markdown")
def model_cards() -> str:
    from ..data.store import ROOT

    return "\n\n---\n\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "docs" / "model_cards").glob("*.md")))


@server.prompt(name="compare_batteries", description="Find out whether a home battery pays for itself.")
def compare_batteries(annual_kwh: int = 6000, solar_kwp: float = 6) -> str:
    return (
        f"For a Finnish home using {annual_kwh} kWh a year with {solar_kwp} kWp of solar, call home_compare_investments "
        "with 5, 10 and 15 kWh batteries. Ask me for the prices I was quoted; do not invent them. Report yearly saving, "
        "the part of it that is grid-balancing income (a market that has fallen steeply), payback and NPV for each, say plainly if none pays back, and state that savings are simulated."
    )


@server.prompt(name="cheap_hours_alert", description="Set up an alert for cheap electricity, with my consent.")
def cheap_hours_alert(limit_c_per_kwh: float = 8) -> str:
    return (
        f"Call alerts_preview with kind price_below and limit_c_per_kwh {limit_c_per_kwh}. Show me the consent text, the "
        "example and how often it would have fired. Create the alert only after I agree, with consent=true, the "
        "confirmation token and a new idempotency key."
    )


@server.prompt(name="explain_price", description="Explain a day's electricity price in Finland.")
def explain_price(day: str) -> str:
    return (
        f"Use market_get_drivers and market_get_scene for {day}. Explain in plain words what moved the price, say which "
        "numbers are measured and which are modelled, and mention the interaction term."
    )


@server.resource("nordgrid://profile-schema", name="profile-schema", mime_type="application/json")
def profile_schema() -> str:
    from ..domain.models import HouseholdProfile

    return json.dumps(HouseholdProfile.model_json_schema(), indent=1)


def main() -> None:
    ap = argparse.ArgumentParser(prog="nordgrid-mcp")
    ap.add_argument(
        "--http", action="store_true", help="Streamable HTTP instead of stdio (local use; no auth yet)"
    )
    a = ap.parse_args()
    server.run("streamable-http" if a.http else "stdio")


if __name__ == "__main__":
    main()
