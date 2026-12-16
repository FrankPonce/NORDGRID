"""REST /v1 adapter (thin). All logic lives in nordgrid.services."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from ..data.store import ROOT
from ..services import home, market, scene
from ..services.common import NordgridError

app = FastAPI(title="NORDGRID API", version=__version__,
              description="Agent-native household energy simulation. Same services as the MCP server and the web UI. "
                          "Advisory only: no device control.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["*"])


@app.exception_handler(NordgridError)
async def _err(_: Request, e: NordgridError):
    return JSONResponse(e.as_envelope(), status_code=e.http_status[e.code])


# --- bounded anonymous compute (PR-07): token bucket per client ------------------
_BUCKETS: dict[str, tuple[float, float]] = {}
_LOCK = threading.Lock()
RATE = float(os.environ.get("NORDGRID_COMPUTE_PER_MIN", "30"))


def _limit(req: Request, cost: float = 1.0) -> None:
    key = req.client.host if req.client else "anon"
    now = time.monotonic()
    with _LOCK:
        tokens, last = _BUCKETS.get(key, (RATE, now))
        tokens = min(RATE, tokens + (now - last) * RATE / 60)
        if tokens < cost:
            raise NordgridError("RATE_LIMIT", "Compute quota exceeded", {"per_minute": RATE}, "Retry in a minute.")
        _BUCKETS[key] = (tokens - cost, now)


class OptimiseReq(BaseModel):
    profile: dict = Field(default_factory=dict, description="HouseholdProfile; empty = synthetic demo house")
    day: str = Field(..., description="Local Europe/Helsinki date YYYY-MM-DD")
    horizon_hours: int = 24
    objective: str = "min_cost"
    reserve_kwh: float | None = None
    dry_run: bool = True


class BacktestReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    start_day: str
    end_day: str


class InvestReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    options: list[dict]
    lifetime_years: int = 12
    discount_rate: float = 0.04
    annual_savings_degradation: float = 0.02
    price_escalation: float = 0.0


class SceneCreateReq(BaseModel):
    profile: dict = Field(default_factory=dict)
    day: str | None = None
    run: bool = False


class SceneAssetReq(BaseModel):
    parameters: dict | None
    expected_revision: int


@app.get("/v1/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "price_freshness": market.price_freshness()}


@app.get("/v1/market/prices")
def prices(start: str, end: str, zone: str = "FI", as_of: str | None = None) -> dict:
    return market.get_prices(start, end, zone, as_of)


@app.get("/v1/market/forecast")
def forecast(day: str | None = None, model: str | None = None) -> dict:
    return market.get_forecast(day, model)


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
    return home.optimise(req.profile, req.day, req.horizon_hours, req.reserve_kwh, req.objective, req.dry_run)


@app.post("/v1/home/backtest")
def backtest(req: BacktestReq, request: Request) -> dict:
    _limit(request, 5)
    return home.backtest(req.profile, req.start_day, req.end_day)


@app.post("/v1/home/investments")
def investments(req: InvestReq, request: Request) -> dict:
    _limit(request, 10)
    return home.compare_investments(req.profile, req.options, req.lifetime_years, req.discount_rate,
                                    req.annual_savings_degradation, req.price_escalation)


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
    return scene.create(req.profile, req.day, req.run)


@app.get("/v1/scenes/{scene_id}")
def scene_get(scene_id: str) -> dict:
    return scene.get(scene_id)


@app.patch("/v1/scenes/{scene_id}/assets/{asset_id}")
def scene_asset(scene_id: str, asset_id: str, req: SceneAssetReq) -> dict:
    return scene.configure_asset(scene_id, asset_id, req.parameters, req.expected_revision)


@app.post("/v1/scenes/{scene_id}/run")
def scene_run(scene_id: str, request: Request, day: str | None = None, horizon_hours: int = 24) -> dict:
    _limit(request)
    return scene.run_scene(scene_id, day, horizon_hours)


@app.post("/v1/scenes/{scene_id}/time")
def scene_time(scene_id: str, interval_index: int = Body(..., embed=True)) -> dict:
    return scene.set_time(scene_id, interval_index)


# --- static web build (single-container deployment) --------------------------------
_DIST = Path(os.environ.get("NORDGRID_WEB_DIST", ROOT / "apps" / "web" / "dist"))
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Any:
        f = _DIST / path
        return FileResponse(f if path and f.is_file() else _DIST / "index.html")


def main() -> None:
    import uvicorn

    uvicorn.run("nordgrid.api.app:app", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
