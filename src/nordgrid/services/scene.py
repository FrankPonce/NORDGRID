"""Scene contract (TDD §06, master §11): serialisable manifests shared by the 3D UI and headless agents.

Agents submit structured operations only (never code). Asset edits create a new
scenario revision and invalidate the run; the client must rerun explicitly.
"""

from __future__ import annotations

import json

from pydantic import ValidationError

from ..data.store import iso, utcnow
from ..domain.models import HouseholdProfile
from . import home
from .common import NordgridError, can_see, envelope, get_store, new_id, owner

SCENE_SCHEMA_VERSION = "scene-1.0"
ASSET_LAYOUT = {
    "house": {"type": "house", "parameter_ref": "consumption", "layout": {"x": 0, "y": 0, "z": 0}},
    "solar": {"type": "solar_array", "parameter_ref": "solar", "layout": {"x": 0, "y": 2.6, "z": 0.4}},
    "battery": {"type": "battery", "parameter_ref": "battery", "layout": {"x": 2.6, "y": 0, "z": 1.2}},
    "grid": {"type": "grid_connection", "parameter_ref": "grid", "layout": {"x": -4.5, "y": 0, "z": 2.5}},
    "tariff": {"type": "meter", "parameter_ref": "tariff", "layout": {"x": -1.8, "y": 0, "z": 2.0}},
}
METRICS = ("power_flow", "price", "soc", "cost")


def _assets(p: HouseholdProfile) -> list[dict]:
    out = []
    for aid, a in ASSET_LAYOUT.items():
        if aid == "battery" and p.battery is None:
            continue
        if aid == "solar" and p.solar.capacity_kwp <= 0:
            continue
        out.append({"id": aid, **a})
    return out


def _load(scene_id: str) -> dict:
    with get_store().connect() as c:
        r = c.execute("SELECT manifest_json, owner FROM scenes WHERE scene_id=?", (scene_id,)).fetchone()
    if not r or not can_see(r["owner"]):
        raise NordgridError("NOT_FOUND", f"Scene {scene_id} not found")
    return json.loads(r["manifest_json"])


def _save(m: dict) -> None:
    with get_store().connect() as c:
        c.execute(
            "INSERT INTO scenes (scene_id, manifest_json, updated_at, owner) VALUES (?,?,?,?) ON CONFLICT(scene_id) "
            "DO UPDATE SET manifest_json=excluded.manifest_json, updated_at=excluded.updated_at",
            (m["scene_id"], json.dumps(m), iso(utcnow()), owner()),
        )


def _scenario(m: dict) -> HouseholdProfile:
    with get_store().connect() as c:
        r = c.execute(
            "SELECT profile_json FROM scenarios WHERE scenario_id=? AND revision=?",
            (m["scenario_id"], m["revision"]),
        ).fetchone()
    return HouseholdProfile.model_validate_json(r["profile_json"])


def _wrap(m: dict, warnings: list[str] | None = None) -> dict:
    return envelope(
        {"scene": m},
        warnings=warnings,
        data_status="synthetic" if _scenario(m).synthetic else "user_supplied",
    )


def create(profile: dict | None = None, day: str | None = None, run: bool = False) -> dict:
    p = home._validate(profile or {})
    sid, scn = new_id("scene"), new_id("scn")
    with get_store().connect() as c:
        c.execute("INSERT INTO scenarios VALUES (?,?,?,?)", (scn, 1, p.model_dump_json(), iso(utcnow())))
    m = {
        "schema_version": SCENE_SCHEMA_VERSION,
        "scene_id": sid,
        "scenario_id": scn,
        "revision": 1,
        "run_id": None,
        "result_status": "not_run",
        "mode": "simulate",
        "day_local": day,
        "interval_index": 0,
        "metric": "power_flow",
        "assets": _assets(p),
        "highlights": [],
        "data_refs": {},
        "asset_licences": [
            {"asset": "procedural-low-poly-house", "licence": "own work (code-generated geometry)"}
        ],
    }
    _save(m)
    if run:
        return run_scene(sid)
    return _wrap(m)


def get(scene_id: str) -> dict:
    return _wrap(_load(scene_id))


def configure_asset(scene_id: str, asset_id: str, parameters: dict, expected_revision: int) -> dict:
    m = _load(scene_id)
    if expected_revision != m["revision"]:
        raise NordgridError(
            "CONFLICT",
            f"Scene is at revision {m['revision']}, not {expected_revision}",
            {"current_revision": m["revision"]},
            "Fetch the scene, then retry with its revision.",
        )
    if asset_id not in ASSET_LAYOUT:
        raise NordgridError("INVALID_INPUT", f"Unknown asset {asset_id!r}", {"assets": list(ASSET_LAYOUT)})
    p = _scenario(m)
    ref = ASSET_LAYOUT[asset_id]["parameter_ref"]
    cur = getattr(p, ref)
    if parameters is None and ref == "battery":
        new_val = None  # remove battery
    else:
        merged = {**(cur.model_dump() if cur is not None else {}), **(parameters or {})}
        new_val = merged
    try:
        p2 = HouseholdProfile.model_validate({**p.model_dump(), ref: new_val})
    except ValidationError as e:
        raise NordgridError(
            "INVALID_INPUT",
            f"Invalid parameters for {asset_id}",
            {"errors": json.loads(e.json(include_url=False))},
        ) from e
    m["revision"] += 1
    with get_store().connect() as c:
        c.execute(
            "INSERT INTO scenarios VALUES (?,?,?,?)",
            (m["scenario_id"], m["revision"], p2.model_dump_json(), iso(utcnow())),
        )
    m["run_id"], m["result_status"], m["interval_index"] = None, "stale_needs_rerun", 0
    m["assets"] = _assets(p2)
    _save(m)
    return _wrap(m, ["Scenario changed; previous results invalidated. Call scene.run to re-optimise."])


def run_scene(scene_id: str, day: str | None = None, horizon_hours: int = 24) -> dict:
    m = _load(scene_id)
    d = day or m.get("day_local")
    if not d:
        raise NordgridError("INVALID_INPUT", "No day given for this scene")
    res = home.optimise(_scenario(m), d, horizon_hours, scenario=(m["scenario_id"], m["revision"]))
    m.update(
        run_id=res["payload"]["run_id"],
        result_status="current",
        day_local=d,
        interval_index=0,
        data_refs={"run": f"/v1/runs/{res['payload']['run_id']}"},
    )
    _save(m)
    res["payload"]["scene"] = m
    return res


def set_time(scene_id: str, interval_index: int) -> dict:
    m = _load(scene_id)
    if not m["run_id"]:
        raise NordgridError("CONFLICT", "Scene has no current result", hint="Call scene.run first.")
    n = len(home.get_run(m["run_id"])["intervals"])
    if not 0 <= interval_index < n:
        raise NordgridError("INVALID_INPUT", f"interval_index must be within 0..{n - 1}")
    m["interval_index"] = interval_index
    _save(m)
    iv = home.get_run(m["run_id"])["intervals"][interval_index]
    out = _wrap(m)
    out["payload"]["interval"] = iv  # same immutable values the renderer shows; no re-solve
    return out
