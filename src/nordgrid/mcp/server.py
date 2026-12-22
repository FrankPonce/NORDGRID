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

from ..services import auth, briefing, forecast, home, jobs, market, market_scene, scene, shares
from ..services.common import NordgridError

server = MCPServer(
    name="nordgrid",
    instructions=(
        "NORDGRID household energy simulator for Finland. Advisory only; no device control. Typical flow: "
        "market_get_prices -> home_optimise (or scene_create with run=true) -> home_explain_schedule. "
        "All savings are simulated. Check 'warnings', 'data_status' and 'freshness' in every response."
    ),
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
    description="Committed (immutable) day-ahead price forecasts for a CET "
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
    "baseline_cost_eur, savings_eur and per-interval schedule.",
)
def home_optimise(
    day: str,
    profile: dict | None = None,
    horizon_hours: int = 24,
    reserve_kwh: float | None = None,
    objective: str = "min_cost",
    dry_run: bool = True,
) -> dict:
    return _call(home.optimise, profile or {}, day, horizon_hours, reserve_kwh, objective, dry_run)


@server.tool(
    name="home_backtest",
    description="Historical replay (<=31 days) of all policies with SOC carried across days.",
)
def home_backtest(start_day: str, end_day: str, profile: dict | None = None) -> dict:
    return _call(home.backtest, profile or {}, start_day, end_day)


@server.tool(
    name="home_compare_investments",
    description="Compare up to 4 battery/solar options: annual simulated "
    "savings, NPV, simple payback (null if it never pays back), break-even capex and sensitivity. Each "
    "option: {label, capex_eur, battery:{capacity_kwh,...}|null, solar_kwp_added}.",
)
def home_compare_investments(
    options: list[dict], profile: dict | None = None, lifetime_years: int = 12, discount_rate: float = 0.04
) -> dict:
    return _call(home.compare_investments, profile or {}, options, lifetime_years, discount_rate)


@server.tool(
    name="home_compare_investments_full_year",
    description="Start a full-year replay (last 365 complete "
    "days, battery charge carried overnight) as a background job. Returns job_id; poll jobs_get.",
)
def home_compare_investments_full_year(
    options: list[dict], profile: dict | None = None, lifetime_years: int = 12, discount_rate: float = 0.04
) -> dict:
    return _call(
        jobs.submit_investment,
        auth.LOCAL.tenant,
        {
            "profile": profile or {},
            "options": options,
            "lifetime_years": lifetime_years,
            "discount_rate": discount_rate,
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


@server.tool(name="scene_run", description="Re-optimise a scene's current scenario revision.")
def scene_run(scene_id: str, day: str | None = None, horizon_hours: int = 24) -> dict:
    return _call(scene.run_scene, scene_id, day, horizon_hours)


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
