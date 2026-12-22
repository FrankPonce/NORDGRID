"""One market scenario carried into the home, community and appliance models, with ids that can be reproduced.

Two kinds of id, never mixed:

* `mkt_…` names a MARKET scenario: the day, the changed inputs, a hash of the exact data the model read, the model
  settings, and the solver with its version. A data revision or a new solver gives a new id.
* `sim_…` names one HOUSEHOLD, COMMUNITY or APPLIANCE simulation: its own inputs, the exact prices, load and solar it
  used, the optimiser version, and the market scenario it was run under, if any.

Both are hashes: the same calculation has the same id on every server. The coupling runs one way, market to homes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import date
from functools import lru_cache
from importlib.metadata import version

import numpy as np

from .. import SOLVER_VERSION, __version__
from ..data.store import iso
from ..domain import coupling
from ..domain.fi_market import BORDERS, CALIBRATED_V2, REQUIRED
from .common import NordgridError

FIELDS = {"wind_scale": 1.0, "demand_scale": 1.0, "nuclear_outage_mw": 0.0}
MARKET_MODEL = "fi-dispatch-v2"
ASSUMPTIONS = [
    "Approximation, not a cleared market: the market model is hourly, so its price change for an hour is added equally to "
    "the published price of each quarter-hour in it.",
    "One way only: these homes do not change the market price, and neighbouring countries' prices stay as published.",
    "Household consumption does not react to the changed price; only batteries and movable loads are planned again.",
]


def _hash(*parts) -> str:
    h = hashlib.sha256()
    for p in parts:
        if isinstance(p, np.ndarray):  # rounding keeps the id stable where only floating-point noise differs
            p = (np.nan_to_num(np.round(p.astype("<f8"), 6), nan=-1e99) + 0.0).tobytes()
        elif not isinstance(p, bytes):
            p = json.dumps(p, sort_keys=True, default=str).encode()
        h.update(len(p).to_bytes(8, "little") + p)
    return h.hexdigest()


@lru_cache(maxsize=1)
def _highs() -> str:
    return f"HiGHS {version('highspy')}"


def market_identity(d: date, prepared: dict, params: dict, caps: dict) -> dict:
    """The id of a market scenario and everything that went into it."""
    data = [np.asarray(prepared[k], float) for k in (*REQUIRED, "price_FI")]
    for b in BORDERS:
        fwd, back, basis = prepared["_caps"][b]
        data += [np.asarray(fwd, float), np.asarray(back, float), basis]
        data.append(np.asarray(prepared.get(f"prior_flows_{b}", []), float))
    basis = {
        "day": d.isoformat(),
        "inputs": {
            **{k: round(float(params.get(k, v)), 6) for k, v in FIELDS.items()},
            "capacity_scale": {b: round(float(caps[b]), 6) for b in sorted(caps)},
        },
        "dataset": _hash([iso(h) for h in prepared["hours"]], *data)[:16],
        "model": MARKET_MODEL,
        "model_settings": _hash(CALIBRATED_V2)[:16],
        "solver": f"{_highs()}, one thread, hourly linear programme",
    }
    return {"scenario_id": f"mkt_{_hash(basis)[:12]}", "basis": basis}


def simulation_id(kind: str, inputs: object, problems: list, market_id: str | None) -> dict:
    """The id of one household, community or appliance run. `inputs` is hashed, never returned: it can be private."""
    data = [a for p in problems for a in (p.spot_eur_mwh, p.load_kw, p.pv_kw)]
    basis = {
        "kind": kind,
        "inputs": _hash(inputs)[:16],
        "dataset": _hash([iso(t) for t in problems[0].starts_utc], *data)[:16],
        "solver": f"{SOLVER_VERSION}, {_highs()}",
        "nordgrid": __version__,
        "market_scenario_id": market_id,
        "coupling": coupling.METHOD if market_id else None,
    }
    return {"simulation_id": f"sim_{_hash(basis)[:12]}", "simulation_basis": basis}


def price_change(d: date, scenario: dict) -> dict:
    """Solve the market scenario and return its hourly price change. Refuses when the model runs short of power."""
    from . import market_scene

    if not isinstance(scenario, dict) or set(scenario) - {*FIELDS, "capacity_scale", "label"}:
        raise NordgridError(
            "INVALID_INPUT", f"market_scenario fields are {[*FIELDS, 'capacity_scale', 'label']}"
        )
    params = {k: v for k, v in scenario.items() if k != "label" and v is not None}
    base, alt, caps = market_scene._solve_scenario(d, **params)
    ident = market_scene.identify(d, params, caps)
    short = float(np.sum(alt.unserved_mw) + np.sum(base.unserved_mw))
    if short > 0.05:
        raise NordgridError(
            "INFEASIBLE",
            "The market model runs short of power in this scenario, so its price is only a ceiling. No household or "
            "community result is calculated from it.",
            {"scenario_id": ident["scenario_id"], "unserved_mwh": round(short, 1)},
            "Choose a milder scenario or another day.",
        )
    # rounded to cents like every published market result, so the same scenario gives the same bill on every route
    a, b = (np.round(np.asarray(x, float), 2) for x in (base.price_model, alt.price_model))
    return {
        **ident,
        "label": str(scenario.get("label") or "")[:60] or None,
        "change": {iso(h): float(v) for h, v in zip(base.hours_utc, b - a, strict=True)},
        "mean_change_eur_mwh": round(float(np.mean(b - a)), 2),
    }


def apply(prob, change: dict, shape: str = "flat"):
    """The same household problem on published prices plus the model's change."""
    hours = [iso(t) for t in coupling.hour_of(prob.starts_utc)]
    missing = sorted({h for h in hours if h not in change})
    if missing:
        raise NordgridError(
            "UNAVAILABLE", "The market model does not cover this whole day", {"missing": missing}
        )
    return replace(prob, spot_eur_mwh=prob.spot_eur_mwh + coupling.spread(prob.spot_eur_mwh, hours, change, shape))


def describe(m: dict, baseline: dict) -> dict:
    """The block every downstream result carries when it was run under a market scenario."""
    return {
        "scenario_id": m["scenario_id"],
        "basis": m["basis"],
        "label": m["label"],
        "mean_change_eur_mwh": m["mean_change_eur_mwh"],
        "coupling": {"method": coupling.METHOD, "direction": "market to homes, no feedback", "status": "approximation"},
        "baseline": baseline,
    }
