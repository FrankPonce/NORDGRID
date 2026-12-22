"""REST /v1 adapter (thin). All logic lives in nordgrid.services."""

from __future__ import annotations

import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, Header, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from ..data.store import ROOT
from ..services import (
    alerts,
    auth,
    briefing,
    community,
    everyday,
    home,
    jobs,
    lab,
    market,
    market_scene,
    profiles,
    scene,
    shares,
)
from ..services.common import NordgridError, choose_demo, current_principal


async def bind_principal(request: Request, authorization: str | None = Header(None)) -> None:
    """Resolve the caller once per request; services read it from a context variable (async so it propagates)."""
    client = request.client.host if request.client else "unknown"
    choose_demo(request.query_params.get("data") == "demo")
    current_principal.set(auth.principal_from_bearer(authorization, client))


@asynccontextmanager
async def _lifespan(_: FastAPI):
    jobs.recover_interrupted()
    yield


app = FastAPI(
    title="NORDGRID API",
    version=__version__,
    dependencies=[Depends(bind_principal)],
    lifespan=_lifespan,
    description="Agent-native household energy simulation. Same services as the MCP server and the web UI. "
    "Advisory only: no device control. Anonymous callers get public read and rate-limited "
    "synthetic compute; private profiles and writes need a Bearer token with scopes.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


# What anyone may read, and for how long a shared cache may keep it. The price sources ask for at least 15 minutes.
SHARED_CACHE = {"/v1/health": 300, "/v1/market/scene": 900, "/v1/market/briefing": 900, "/v1/market/prices": 900,
                "/v1/market/drivers": 900, "/v1/grid/forecast": 900, "/v1/lab": 3600}


@app.middleware("http")
async def _shared_cache(request: Request, call_next):
    r = await call_next(request)
    keep = SHARED_CACHE.get(request.url.path)
    if (
        keep
        and os.environ.get("NORDGRID_LIVE_DATA") == "1"
        and request.method == "GET"
        and r.status_code == 200
        and "authorization" not in request.headers
    ):
        r.headers["Cache-Control"] = f"public, max-age=60, s-maxage={keep}, stale-while-revalidate={keep}"
    return r


@app.exception_handler(NordgridError)
async def _err(_: Request, e: NordgridError):
    return JSONResponse(e.as_envelope(), status_code=e.http_status[e.code])


# --- bounded anonymous compute (PR-07): token bucket per client ------------------
_BUCKETS: dict[str, tuple[float, float]] = {}
_LOCK = threading.Lock()
RATE = float(os.environ.get("NORDGRID_COMPUTE_PER_MIN", "90"))


def _limit(req: Request, cost: float = 1.0) -> None:
    p = current_principal.get() or auth.LOCAL
    p.require("compute")
    key = p.tenant  # anonymous callers are keyed by client address, token holders by tenant
    rate = RATE * (4 if p.authenticated else 1)
    now = time.monotonic()
    with _LOCK:
        tokens, last = _BUCKETS.get(key, (rate, now))
        tokens = min(rate, tokens + (now - last) * rate / 60)
        if tokens < cost:
            raise NordgridError(
                "RATE_LIMIT", "Compute quota exceeded", {"per_minute": rate}, "Retry in a minute."
            )
        _BUCKETS[key] = (tokens - cost, now)


class OptimiseReq(BaseModel):
    profile: dict = Field(default_factory=dict, description="HouseholdProfile; empty = synthetic demo house")
    profile_id: str | None = Field(None, description="Stored private profile (needs private:read)")
    day: str = Field(..., description="Local Europe/Helsinki date YYYY-MM-DD")
    horizon_hours: int = 24
    objective: str = Field("min_cost", description="min_cost | min_carbon | balanced")
    carbon_eur_per_kg: float = Field(0.1, description="balanced only: weight on emissions")
    price_basis: str = Field("published", description="published | forecast (stored price forecast)")
    reserve_kwh: float | None = None
    dry_run: bool = True
    market_scenario: dict | None = Field(None, description="Run under a changed market: {wind_scale, demand_scale, nuclear_outage_mw, capacity_scale}. Omit for published prices")


class BacktestReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    profile_id: str | None = Field(None, description="Stored private profile (needs private:read)")
    start_day: str
    end_day: str


class InvestReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    profile_id: str | None = Field(None, description="Stored private profile (needs private:read)")
    options: list[dict]
    lifetime_years: int = 15
    discount_rate: float = 0.04
    annual_savings_degradation: float = 0.02
    price_escalation: float = 0.0
    balancing_share: float = Field(
        0.75, ge=0, le=1, description="Household's part of grid-balancing (FCR-D) income after the aggregator; 0 leaves it out"
    )


class SceneCreateReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    day: str | None = None
    run: bool = False
    market_scenario: dict | None = Field(None, description="Run under a changed market: {wind_scale, demand_scale, nuclear_outage_mw, capacity_scale}. Omit for published prices")


class SceneAssetReq(BaseModel):
    parameters: dict | None
    expected_revision: int


@app.get("/v1/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "price_freshness": market.price_freshness(),
        "synthetic_prices": market.prices_are_synthetic(),
        "data": market.data_in_use(),
    }


@app.get("/v1/market/prices")
def prices(request: Request, start: str, end: str, zone: str = "FI", as_of: str | None = None) -> dict:
    """Published day-ahead prices. A server on third-party price services passes on at most two days per request."""
    _limit(request, 5)
    return market.get_prices(start, end, zone, as_of)


@app.get("/v1/market/forecast")
def forecast(day: str | None = None, model: str | None = None) -> dict:
    return market.get_forecast(day, model)


@app.get("/v1/market/briefing")
def market_briefing(day: str | None = None) -> dict:
    """Daily market briefing: structured facts plus fact-checked text for a CET delivery day (default: tomorrow)."""
    return briefing.build(day)


class SimulateReq(BaseModel):
    day: str | None = Field(None, description="Helsinki date YYYY-MM-DD (default yesterday)")
    wind_scale: float = 1.0
    demand_scale: float = 1.0
    nuclear_outage_mw: float = 0.0
    capacity_scale: dict = Field(default_factory=dict, description="per border: se1, se3, ee (0..1.5)")


@app.get("/v1/market/scene")
def market_scene_get(day: str | None = None) -> dict:
    return market_scene.get_scene(day)


@app.post("/v1/market/simulate")
def market_simulate(req: SimulateReq, request: Request) -> dict:
    _limit(request)
    return market_scene.simulate(
        req.day, req.wind_scale, req.demand_scale, req.nuclear_outage_mw, req.capacity_scale
    )


class HouseholdImpactReq(SimulateReq):
    profile: dict = Field(default_factory=dict)


@app.post("/v1/market/household-impact")
def market_household_impact(req: HouseholdImpactReq, request: Request) -> dict:
    """A market scenario carried through to one household's cost for that day."""
    _limit(request)
    return market_scene.household_impact(
        req.profile,
        req.day,
        wind_scale=req.wind_scale,
        demand_scale=req.demand_scale,
        nuclear_outage_mw=req.nuclear_outage_mw,
        capacity_scale=req.capacity_scale,
    )


class ScenarioIn(BaseModel):
    label: str | None = None
    wind_scale: float = 1.0
    demand_scale: float = 1.0
    nuclear_outage_mw: float = 0.0
    capacity_scale: dict = Field(default_factory=dict)


class CompareScenariosReq(BaseModel):
    day: str | None = None
    scenarios: list[ScenarioIn] = Field(..., min_length=1, max_length=market_scene.MAX_COMPARE)
    profile: dict = Field(default_factory=dict)


@app.post("/v1/market/compare")
def market_compare(req: CompareScenariosReq, request: Request) -> dict:
    """Up to four scenarios beside the measured day: price, generation, trade, CO2 and a household's cost."""
    _limit(request, len(req.scenarios))
    return market_scene.compare(req.day, [s.model_dump(exclude_none=True) for s in req.scenarios], req.profile)


@app.get("/v1/market/drivers")
def market_drivers(request: Request, day: str | None = None, reference_day: str | None = None) -> dict:
    """What moved the modelled price against a reference day (default a week earlier)."""
    _limit(request, 2)
    return market_scene.get_drivers(day, reference_day)


class PlanDayReq(BaseModel):
    day: str
    loads: list[dict] | None = Field(None, description="FlexLoad list; omit for typical appliances")
    tariff: dict | None = None
    market_scenario: dict | None = Field(None, description="Run under a changed market: {wind_scale, demand_scale, nuclear_outage_mw, capacity_scale}. Omit for published prices")


@app.get("/v1/everyday/presets")
def everyday_presets() -> dict:
    return everyday.presets()


@app.post("/v1/everyday/plan")
def everyday_plan(req: PlanDayReq, request: Request) -> dict:
    """When to run appliances or charge a car on one day, without solar or a battery."""
    _limit(request)
    return everyday.plan_day(req.day, req.loads, req.tariff, req.market_scenario)


class ContractsReq(BaseModel):
    annual_kwh: float = 2000
    heating: str = "none"
    loads: list[dict] | None = None
    fixed_c_per_kwh: float | None = Field(None, description="Offer to compare with, c/kWh incl. VAT")
    tariff: dict | None = None


@app.post("/v1/everyday/contracts")
def everyday_contracts(req: ContractsReq, request: Request) -> dict:
    """Spot against a fixed price, replayed over the last 12 months."""
    _limit(request, 3)
    return everyday.compare_contracts(req.annual_kwh, req.heating, req.loads, req.fixed_c_per_kwh, req.tariff)


class CommunityReq(BaseModel):
    day: str
    members: list[dict] = Field(..., description="[{preset?, label?, profile?}], 2 to 6 homes")
    shared_battery: dict | None = None
    shared_solar_kwp: float = 0.0
    shared_chargers: int = Field(0, description="Cars charged at common chargers every night, 0 to 6")
    series: bool = Field(False, description="Add each home's power per interval, alone and together")
    market_scenario: dict | None = Field(None, description="Run under a changed market: {wind_scale, demand_scale, nuclear_outage_mw, capacity_scale}. Omit for published prices")


@app.get("/v1/community/presets")
def community_presets() -> dict:
    return community.presets()


@app.post("/v1/community/simulate")
def community_simulate(req: CommunityReq, request: Request) -> dict:
    """The same homes alone and together, and four ways to split the gain."""
    _limit(request, 5)
    return community.simulate(req.day, req.members, req.shared_battery, req.shared_solar_kwp, req.shared_chargers, req.series, req.market_scenario)


class AlertReq(BaseModel):
    rule: dict = Field(..., description="{kind, limit_c_per_kwh?, window_hours?, label?, tariff?}")
    channel: str = Field("inbox", description="inbox | ntfy | email")
    target: str | None = Field(None, description="ntfy topic or email address")
    consent: bool = False
    confirmation_token: str | None = None


@app.get("/v1/alerts")
def alerts_list() -> dict:
    return alerts.list_mine()


@app.post("/v1/alerts/preview")
def alerts_preview(req: AlertReq) -> dict:
    return alerts.preview(req.rule, req.channel, req.target)


@app.post("/v1/alerts")
def alerts_create(req: AlertReq, idempotency_key: str | None = Header(None)) -> dict:
    return alerts.create(
        req.rule, req.confirmation_token, idempotency_key, req.consent, req.channel, req.target
    )


@app.delete("/v1/alerts/{alert_id}")
def alerts_delete(alert_id: str) -> dict:
    return alerts.delete(alert_id)


@app.get("/v1/lab")
def research_lab() -> dict:
    """Every benchmark, model, experiment and known limit of this project in one document."""
    return lab.overview()


@app.get("/v1/grid/forecast")
def grid_forecast(request: Request, task: str = "demand", day: str | None = None) -> dict:
    """Day-ahead forecast (T18) from the data as it existed at the origin; carries the locked-test record."""
    _limit(request)
    from ..services import forecast as grid_fc

    return grid_fc.get_forecast(task, day)


@app.get("/v1/benchmarks")
def benchmarks() -> dict:
    return market.get_benchmarks()


@app.post("/v1/home/validate")
def validate(profile: dict = Body(default_factory=dict)) -> dict:
    return home.validate_profile(profile)


@app.post("/v1/home/consumption/csv")
async def csv_upload(request: Request) -> dict:
    return home.import_consumption_csv((await request.body()).decode("utf-8", errors="strict"))


@app.post("/v1/home/optimise")
def optimise(req: OptimiseReq, request: Request) -> dict:
    _limit(request)
    return home.optimise(
        profiles.resolve(req.profile, req.profile_id),
        req.day,
        req.horizon_hours,
        req.reserve_kwh,
        req.objective,
        req.dry_run,
        carbon_eur_per_kg=req.carbon_eur_per_kg,
        price_basis=req.price_basis,
        market_scenario=req.market_scenario,
    )


class FrontierReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    profile_id: str | None = None
    day: str


@app.post("/v1/home/cost-carbon")
def cost_carbon(req: FrontierReq, request: Request) -> dict:
    """Cost against CO2 for one day: from the cheapest schedule to the lowest-emission one."""
    _limit(request, 3)
    return home.cost_carbon_frontier(profiles.resolve(req.profile, req.profile_id), req.day)


@app.post("/v1/home/backtest")
def backtest(req: BacktestReq, request: Request) -> dict:
    _limit(request, 5)
    return home.backtest(profiles.resolve(req.profile, req.profile_id), req.start_day, req.end_day)


@app.post("/v1/home/investments")
def investments(req: InvestReq, request: Request) -> dict:
    _limit(request, 10)
    return home.compare_investments(
        profiles.resolve(req.profile, req.profile_id),
        req.options,
        req.lifetime_years,
        req.discount_rate,
        req.annual_savings_degradation,
        req.price_escalation,
        req.balancing_share,
    )


@app.post("/v1/jobs/investments", status_code=202)
def investment_job(req: InvestReq, request: Request) -> dict:
    """The same comparison as /v1/home/investments, as a background job; poll /v1/jobs/{job_id}."""
    _limit(request, 10)
    body = req.model_dump()
    body["profile"] = profiles.resolve(req.profile, req.profile_id)
    if not isinstance(body["profile"], dict):
        body["profile"] = body["profile"].model_dump()
    return jobs.submit_investment((current_principal.get() or auth.LOCAL).tenant, body)


@app.get("/v1/jobs/{job_id}")
def job_get(job_id: str) -> dict:
    return jobs.get(job_id, (current_principal.get() or auth.LOCAL).tenant)


@app.post("/v1/jobs/{job_id}/cancel")
def job_cancel(job_id: str) -> dict:
    return jobs.cancel(job_id, (current_principal.get() or auth.LOCAL).tenant)


class ProfileWrite(BaseModel):
    profile: dict
    profile_id: str | None = None
    confirmation_token: str | None = None


@app.post("/v1/profiles/preview")
def profile_preview(req: ProfileWrite) -> dict:
    return profiles.preview(req.profile, req.profile_id)


@app.post("/v1/profiles")
def profile_commit(req: ProfileWrite, idempotency_key: str | None = Header(None)) -> dict:
    return profiles.commit(req.profile, req.confirmation_token, idempotency_key, req.profile_id)


@app.get("/v1/profiles/{profile_id}")
def profile_get(profile_id: str) -> dict:
    return profiles.get(profile_id)


@app.get("/v1/runs/{run_id}")
def run(run_id: str) -> dict:
    from ..services.common import envelope

    return envelope(home.get_run(run_id))


@app.get("/v1/runs/{run_id}/explain")
def explain(run_id: str, interval_index: int | None = Query(None)) -> dict:
    return home.explain_schedule(run_id, interval_index)


@app.post("/v1/scenes")
def scene_create(req: SceneCreateReq, request: Request) -> dict:
    if req.run:
        _limit(request)
    return scene.create(req.profile, req.day, req.run, req.market_scenario)


@app.get("/v1/scenes/{scene_id}")
def scene_get(scene_id: str) -> dict:
    return scene.get(scene_id)


@app.patch("/v1/scenes/{scene_id}/assets/{asset_id}")
def scene_asset(scene_id: str, asset_id: str, req: SceneAssetReq) -> dict:
    return scene.configure_asset(scene_id, asset_id, req.parameters, req.expected_revision)


@app.post("/v1/scenes/{scene_id}/run")
def scene_run(
    scene_id: str,
    request: Request,
    day: str | None = None,
    horizon_hours: int = 24,
    market_scenario: dict | None = Body(None, embed=True),
) -> dict:
    _limit(request)
    return scene.run_scene(scene_id, day, horizon_hours, market_scenario)


@app.post("/v1/scenes/{scene_id}/time")
def scene_time(scene_id: str, interval_index: int = Body(..., embed=True)) -> dict:
    return scene.set_time(scene_id, interval_index)


class HighlightReq(BaseModel):
    asset_ids: list[str] = Field(default_factory=list, description="Assets to mark (max 5)")
    metric: str | None = Field(None, description="power_flow | price | soc | cost")
    note: str | None = Field(None, description="Plain text, max 140 characters")


class CompareReq(BaseModel):
    scene_a: str
    scene_b: str


class ShareReq(BaseModel):
    expires_hours: int = Field(shares.DEFAULT_HOURS, description="1..168")
    include_details: bool = Field(
        False, description="Publish household detail (consent); synthetic houses are full anyway"
    )
    confirmation_token: str | None = None


@app.post("/v1/scenes/{scene_id}/highlight")
def scene_highlight(scene_id: str, req: HighlightReq) -> dict:
    return scene.highlight(scene_id, req.asset_ids, req.metric, req.note)


@app.post("/v1/scenes/compare")
def scene_compare(req: CompareReq) -> dict:
    return scene.compare(req.scene_a, req.scene_b)


@app.post("/v1/scenes/{scene_id}/share/preview")
def scene_share_preview(scene_id: str, req: ShareReq) -> dict:
    return shares.preview(scene_id, req.expires_hours, req.include_details)


@app.post("/v1/scenes/{scene_id}/share")
def scene_share(scene_id: str, req: ShareReq, idempotency_key: str | None = Header(None)) -> dict:
    return shares.create(
        scene_id, req.confirmation_token, idempotency_key, req.expires_hours, req.include_details
    )


@app.get("/v1/shares")
def shares_list() -> dict:
    return shares.list_mine()


@app.post("/v1/shares/{share_id}/revoke")
def share_revoke(share_id: str) -> dict:
    return shares.revoke(share_id)


@app.get("/v1/shared/{token}")
def shared_get(token: str, request: Request) -> dict:
    """Public, no account needed. Unknown, expired and revoked links all answer NOT_FOUND."""
    _limit(request, 0.5)
    return shares.resolve(token)


# --- static web build (single-container deployment) --------------------------------
_DIST = Path(os.environ.get("NORDGRID_WEB_DIST", ROOT / "apps" / "web" / "dist"))
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Any:
        root = _DIST.resolve()
        f = (root / path).resolve()
        # an encoded "../" must never reach files outside the web build (.env sits two folders up)
        if path and f.is_relative_to(root) and f.is_file() and f.name != "index.html":
            return FileResponse(f)
        if path and f.is_relative_to(root) and f != root and (f / "index.html").is_file():  # the slides, /deck
            return FileResponse(f / "index.html", headers={"Cache-Control": "no-cache"})
        # always revalidate the page: a cached copy keeps pointing at the previous build
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


def _file_logging() -> dict:
    """Log to a rotating file, not stdout. A stdout pipe that stops being drained (e.g. by a process supervisor on
    Windows) blocks every write and freezes the event loop; per-request access lines make that likely."""
    log_dir = Path(os.environ.get("NORDGRID_LOG_DIR", ROOT / "data" / "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": str(log_dir / "api.log"),
        "maxBytes": 5_000_000,
        "backupCount": 3,
        "encoding": "utf-8",
        "formatter": "plain",
    }
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
        "handlers": {"file": handler},
        "loggers": {
            "uvicorn": {"handlers": ["file"], "level": "INFO"},
            "uvicorn.access": {"handlers": ["file"], "level": "INFO", "propagate": False},
            "nordgrid": {"handlers": ["file"], "level": "INFO"},
        },
    }


def main() -> None:
    import uvicorn

    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    print(f"NORDGRID API on http://{host}:{port} (logs: data/logs/api.log)", flush=True)
    uvicorn.run(
        "nordgrid.api.app:app",
        host=host,
        port=port,
        log_config=_file_logging(),
        access_log=os.environ.get("NORDGRID_ACCESS_LOG", "1") == "1",
        timeout_keep_alive=5,
    )


if __name__ == "__main__":
    main()
