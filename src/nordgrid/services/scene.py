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


def create(
    profile: dict | None = None, day: str | None = None, run: bool = False, market_scenario: dict | None = None
) -> dict:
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
        return run_scene(sid, market_scenario=market_scenario)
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


def run_scene(
    scene_id: str, day: str | None = None, horizon_hours: int = 24, market_scenario: dict | None = None
) -> dict:
    """market_scenario applies to this run only: it changes the prices, not the home."""
    m = _load(scene_id)
    d = day or m.get("day_local")
    if not d:
        raise NordgridError("INVALID_INPUT", "No day given for this scene")
    res = home.optimise(_scenario(m), d, horizon_hours, scenario=(m["scenario_id"], m["revision"]), market_scenario=market_scenario)
    m.update(
        run_id=res["payload"]["run_id"],
        result_status="current",
        day_local=d,
        interval_index=0,
        data_refs={"run": f"/v1/runs/{res['payload']['run_id']}"},
    )
    link = res["payload"]["market_scenario"]
    m["market_scenario_id"] = link["scenario_id"] if link else None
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


# ---------------------------------------------------------------- highlight / compare (T15)
MAX_HIGHLIGHTS = 5
MAX_NOTE = 140


def highlight(
    scene_id: str, asset_ids: list[str] | None = None, metric: str | None = None, note: str | None = None
) -> dict:
    """Presentation-only marks on a scene (what to look at). Does not change the scenario revision or the run."""
    m = _load(scene_id)
    have = {a["id"] for a in m["assets"]}
    ids = list(dict.fromkeys(asset_ids or []))
    unknown = [a for a in ids if a not in have]
    if unknown:
        raise NordgridError("INVALID_INPUT", f"Unknown asset(s) {unknown}", {"assets": sorted(have)})
    if len(ids) > MAX_HIGHLIGHTS:
        raise NordgridError("INVALID_INPUT", f"At most {MAX_HIGHLIGHTS} highlighted assets")
    if metric is not None and metric not in METRICS:
        raise NordgridError("INVALID_INPUT", f"metric must be one of {list(METRICS)}")
    if note is not None:
        note = " ".join(str(note).split())  # plain text only; renderers must not interpret it
        if len(note) > MAX_NOTE:
            raise NordgridError("INVALID_INPUT", f"note must be at most {MAX_NOTE} characters")
    m["highlights"] = [{"asset_id": a} for a in ids]
    if metric:
        m["metric"] = metric
    m["highlight_note"] = note or None
    _save(m)
    return _wrap(m)


def _flat(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def _run_stats(run: dict) -> dict:
    iv = run["intervals"]
    dt = run["interval_minutes"] / 60
    return {
        "run_id": run.get("run_id"),
        "day_local": run["day_local"],
        "cost_eur": run["cost_eur"],
        "baseline_cost_eur": run["baseline_cost_eur"],
        "savings_eur": run["savings_eur"],
        "peak_import_kw": round(max(i["import_kw"] for i in iv), 3),
        "import_kwh": round(sum(i["import_kw"] for i in iv) * dt, 3),
        "battery_throughput_kwh": round(sum(i["discharge_kw"] for i in iv) * dt, 3),
    }


def compare(scene_a: str, scene_b: str) -> dict:
    """Side-by-side of two scenes the caller can see, both with a current run: what changed and what it did."""
    ma, mb = _load(scene_a), _load(scene_b)
    for m in (ma, mb):
        if m["result_status"] != "current" or not m["run_id"]:
            raise NordgridError(
                "CONFLICT", f"Scene {m['scene_id']} has no current result", hint="Call scene.run first."
            )
    ra, rb = home.get_run(ma["run_id"]), home.get_run(mb["run_id"])
    pa, pb = _flat(_scenario(ma).model_dump()), _flat(_scenario(mb).model_dump())
    changed = [
        {"parameter": k, "a": pa.get(k), "b": pb.get(k)}
        for k in sorted(set(pa) | set(pb))
        if pa.get(k) != pb.get(k) and not k.startswith(("profile_id", "label"))
    ]
    sa, sb = {**_run_stats(ra), "run_id": ma["run_id"]}, {**_run_stats(rb), "run_id": mb["run_id"]}
    same_prices = ra["day_local"] == rb["day_local"] and len(ra["intervals"]) == len(rb["intervals"])
    delta = {
        k: round(sb[k] - sa[k], 4)
        for k in ("cost_eur", "savings_eur", "peak_import_kw", "import_kwh", "battery_throughput_kwh")
    }
    cost_delta = (
        [
            round(b["cost_eur"] - a["cost_eur"], 5)
            for a, b in zip(ra["intervals"], rb["intervals"], strict=True)
        ]
        if same_prices
        else None
    )
    warnings = (
        []
        if same_prices
        else ["The scenes cover different days, so price conditions differ; per-interval deltas omitted."]
    )
    return envelope(
        {
            "a": {"scene_id": scene_a, **sa},
            "b": {"scene_id": scene_b, **sb},
            "delta_b_minus_a": delta,
            "changed_parameters": changed,
            "interval_cost_delta_eur": cost_delta,
        },
        warnings=warnings,
        units={
            "cost_eur": "EUR",
            "peak_import_kw": "kW",
            "import_kwh": "kWh",
            "battery_throughput_kwh": "kWh",
        },
        data_status="simulated",
    )
