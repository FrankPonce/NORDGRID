"""Community simulator (PR-12, T23-T25): the same homes alone and together, and who gets the gain."""

from __future__ import annotations

from datetime import date

import numpy as np
from pydantic import ValidationError

from ..data.store import iso
from ..domain import community as C
from ..domain import flex
from ..domain.models import Battery, FlexLoad, Solar
from ..domain.optimiser import InfeasibleError
from ..domain.synthetic import solar_profile_kw
from . import home, scenario
from .common import NordgridError, envelope, get_store, source_refs

MIN_MEMBERS, MAX_MEMBERS = 2, 6
MAX_CHARGERS = 6
CAR = {"id": "car", "label": "Electric car", "kind": "ev", "energy_kwh": 9, "power_kw": 3.7, "earliest_hour": 17, "latest_hour": 7}
METHOD_LABELS = {
    "equal": "Equal shares",
    "consumption": "By electricity used",
    "contribution": "By equipment brought",
    "marginal": "By what each home adds (Shapley)",
}
_BAT = {"max_charge_kw": 5, "max_discharge_kw": 5, "reserve_kwh": 0.5}
PRESETS = {
    "flat": ("Rented flat", {"consumption": {"annual_kwh": 2000}, "solar": {"capacity_kwp": 0}, "battery": None}),
    "student": (
        "Student flat, late hours",
        {"consumption": {"annual_kwh": 1300, "routine_shift_h": 2.5}, "solar": {"capacity_kwp": 0}, "battery": None},
    ),
    "family": (
        "Family house, heat pump",
        {"consumption": {"annual_kwh": 9000, "heating": "heat_pump"}, "solar": {"capacity_kwp": 0}, "battery": None},
    ),
    "solar": (
        "House with solar",
        {"consumption": {"annual_kwh": 6000, "routine_shift_h": -1}, "solar": {"capacity_kwp": 6}, "battery": None},
    ),
    "battery": (
        "House with solar and battery",
        {
            "consumption": {"annual_kwh": 7000, "heating": "heat_pump"},
            "solar": {"capacity_kwp": 6},
            "battery": {"capacity_kwh": 10, **_BAT},
        },
    ),
    "car": (
        "House with an electric car",
        {
            "consumption": {"annual_kwh": 6000},
            "solar": {"capacity_kwp": 0},
            "battery": None,
            "flexible_loads": [CAR],
        },
    ),
    "block": (
        "Apartment building, 12 flats",
        {
            # 12 flats of 1,900 kWh plus 5,200 kWh for lifts, lights and laundry; district heating
            "consumption": {"annual_kwh": 28000},
            "solar": {"capacity_kwp": 0},
            "battery": None,
            "grid": {"import_limit_kw": 63, "export_limit_kw": 63},
        },
    ),
}  # fmt: skip


def presets() -> dict:
    return envelope(
        {
            "homes": [{"id": k, "label": v[0], "profile": v[1]} for k, v in PRESETS.items()],
            "methods": METHOD_LABELS,
            "members": [MIN_MEMBERS, MAX_MEMBERS],
            "chargers": [0, MAX_CHARGERS],
            "car": CAR,
        },
        assumptions=[
            "Example homes made up for this project, not real households.",
            "The apartment building takes part as one member and uses one household's daily pattern, scaled up.",
        ],
        data_status="synthetic",
    )


def simulate(
    day: str,
    members: list[dict],
    shared_battery: dict | None = None,
    shared_solar_kwp: float = 0.0,
    shared_chargers: int = 0,
    series: bool = False,
    market_scenario: dict | None = None,
) -> dict:
    """members: [{label?, preset?, profile?}]. Independent and joint schedules with identical total equipment.

    shared_chargers: cars charged at common chargers every night. series: add each home's power through the day, alone
    and together, which is what the village scene draws."""
    try:
        d = date.fromisoformat(day)
        shared = Battery.model_validate(shared_battery) if shared_battery else None
        roof = Solar(capacity_kwp=shared_solar_kwp)
    except ValidationError as e:
        raise NordgridError("INVALID_INPUT", f"Shared equipment is invalid: {e.errors()[0]['msg']}") from e
    except ValueError as e:
        raise NordgridError("INVALID_INPUT", "day must be YYYY-MM-DD (local Europe/Helsinki date)") from e
    if not isinstance(members, list) or not MIN_MEMBERS <= len(members) <= MAX_MEMBERS:
        raise NordgridError("INVALID_INPUT", f"Give {MIN_MEMBERS} to {MAX_MEMBERS} homes")
    if isinstance(shared_chargers, bool) or not isinstance(shared_chargers, int) or not 0 <= shared_chargers <= MAX_CHARGERS:
        raise NordgridError("INVALID_INPUT", f"shared_chargers must be a whole number from 0 to {MAX_CHARGERS}")
    labels, problems, src, tariffs = [], [], set(), set()
    for k, m in enumerate(members):
        if m.get("preset") is not None and m["preset"] not in PRESETS:
            raise NordgridError("INVALID_INPUT", f"Unknown home type; use one of {sorted(PRESETS)}")
        name, prof = PRESETS[m["preset"]] if m.get("preset") else ("Home", {})
        p = home._validate({**prof, **(m.get("profile") or {})})
        tariffs.add(p.tariff.model_dump_json())
        prob, ids = home.build_problem(p, *home._day_bounds(d, 24))
        labels.append(str(m.get("label") or f"{name} {k + 1}")[:60])
        problems.append(prob)
        src |= set(ids)
    if len(tariffs) > 1:
        raise NordgridError("INVALID_INPUT", "All homes must share one tariff: they share one connection")
    real, m = problems, None
    if market_scenario is not None:
        m = scenario.price_change(d, market_scenario)
        problems = [scenario.apply(p, m["change"]) for p in problems]
    p0 = problems[0]
    pv_shared = solar_profile_kw(p0.starts_utc, p0.dt_h, roof, home._validate({}).location)
    n = len(problems)
    parked = [FlexLoad.model_validate({**CAR, "id": f"shared-{k}"}) for k in range(shared_chargers)]
    cars = flex.jobs(parked, p0.starts_utc, p0.dt_h)
    try:
        costs = C.coalition_costs(problems, shared, pv_shared, cars)
        joint = C.solve_group(problems, shared, pv_shared, cars)
        solo = [C.solve_group([p], C.slice_battery(shared, 1 / n), pv_shared / n, C.slice_cars(cars, 1 / n)) for p in problems]
        before = _baseline(real, shared, pv_shared, cars) if m else None
    except InfeasibleError as e:
        raise NordgridError("INFEASIBLE", str(e), e.details, "Reduce the load or the number of homes.") from e
    alone = np.array([costs[(i,)] for i in range(n)])
    # what each home would pay with no solar, battery or cooperation at all: the scale for "how much is saved"
    plain = np.array([home.run_all_policies(C.standalone(p), ("no_battery",))["no_battery"].ledger.total_eur for p in problems])
    total_saving = float(alone.sum() - joint.cost_eur)
    load_kwh = np.array([float(np.sum(p.without_planning().load_kw) * p.dt_h) for p in problems])
    brought = np.array(
        [
            float(np.sum(p.pv_kw) * p.dt_h) + (p.battery.capacity_kwh - p.battery.reserve_kwh if p.has_battery else 0.0)
            for p in problems
        ]
    )
    phi = C.shapley(costs, n)
    methods = {}
    for meth in C.METHODS:
        a = C.allocate(meth, total_saving, load_kwh, brought, phi)
        worst = int(np.argmin(a))
        apart = C.groups_better_apart(a, costs)
        methods[meth] = {
            "label": METHOD_LABELS[meth],
            "saving_eur": [round(float(v), 4) for v in a],
            "cost_eur": [round(float(v), 4) for v in alone - a],
            "worst_off": {"home": worst, "saving_eur": round(float(a[worst]), 4)},
            "gini": None if (g := C.gini(a)) is None else round(g, 3),
            "groups_better_apart": [list(s) for s in apart],
        }
    peak_alone = max(float(np.max(sum(g.import_kw for g in solo))), 0.0)
    load_all = sum(C.base_load(p) for p in problems) + joint.car_kw.sum(0)
    return envelope(
        {
            "day": d.isoformat(),
            **scenario.simulation_id(
                "community", [members, shared_battery, shared_solar_kwp, shared_chargers], problems, m and m["scenario_id"]
            ),
            "market_scenario": m and scenario.describe(m, before),
            "homes": [
                {
                    "label": labels[i],
                    "load_kwh": round(load_kwh[i], 2),
                    "solar_kwh": round(float(np.sum(problems[i].pv_kw) * p0.dt_h), 2),
                    "battery_kwh": problems[i].battery.capacity_kwh if problems[i].has_battery else 0,
                    "cost_plain_eur": round(float(plain[i]), 4),
                    "cost_alone_eur": round(float(alone[i]), 4),
                }
                for i in range(n)
            ],
            "shared": {"battery_kwh": shared.capacity_kwh if shared else 0, "solar_kwp": shared_solar_kwp, "chargers": shared_chargers},
            "cost_alone_eur": round(float(alone.sum()), 4),
            "cost_together_eur": round(joint.cost_eur, 4),
            "saving_eur": round(total_saving, 4),
            "peak_import_kw": {"alone": round(peak_alone, 2), "together": round(float(joint.import_kw.max()), 2)},
            "methods": methods,
            "intervals": [
                {
                    "start_utc": iso(t),
                    "price_eur_mwh": round(float(p0.spot_eur_mwh[i]), 4),
                    "import_kw": round(float(joint.import_kw[i]), 4),
                    "export_kw": round(float(joint.export_kw[i]), 4),
                    "solar_kw": round(float(joint.pv_used_kw[i]), 4),
                    "battery_kw": round(float(joint.discharge_kw[:, i].sum() - joint.charge_kw[:, i].sum()), 4),
                    "load_kw": round(float(load_all[i]), 4),
                }
                for i, t in enumerate(p0.starts_utc)
            ],
            **({"series": _series(problems, joint, solo, shared, pv_shared, cars)} if series else {}),
            "savings_are": "simulated",
        },
        units={"cost": "EUR/day", "power": "kW (+ battery = discharging)", "energy": "kWh"},
        sources=source_refs(get_store(), sorted({*src, "synthetic"})),
        assumptions=[
            "'Alone' gives every home an equal share of the shared equipment to use by itself, so both cases have "
            "the same total equipment and the difference is cooperation only.",
            "Energy passed between homes behind the shared connection carries no transfer fee or tax. Whether that is "
            "allowed depends on the building, the grid company and the contract. This is not a settlement.",
            "Cars charge at the cheapest times inside their window, alone and together alike. Appliances run at their usual "
            "times. Homes are synthetic and share weather and noise.",
            *home.BASE_ASSUMPTIONS[1:4],
            *(scenario.ASSUMPTIONS if m else []),
        ],
        data_status="synthetic_load+scenario_prices" if m else "synthetic_load+published_prices",
    )


def _baseline(problems, shared, pv_shared, cars) -> dict:
    """The same homes and equipment on the same day with nothing changed in the market."""
    n = len(problems)
    solo = [C.solve_group([p], C.slice_battery(shared, 1 / n), pv_shared / n, C.slice_cars(cars, 1 / n)) for p in problems]
    joint = C.solve_group(problems, shared, pv_shared, cars)
    alone = sum(g.cost_eur for g in solo)
    return {
        "cost_alone_eur": round(alone, 4),
        "cost_together_eur": round(joint.cost_eur, 4),
        "saving_eur": round(alone - joint.cost_eur, 4),
        "price_eur_mwh": [round(float(x), 4) for x in problems[0].spot_eur_mwh],
    }


def _series(problems, joint, solo, shared, pv_shared, cars) -> dict:
    """Power per home and interval. net_kw > 0 takes from its connection, < 0 gives. battery_kw > 0 is discharging."""

    def r(x) -> list[float]:
        return [round(float(v), 3) + 0.0 for v in np.broadcast_to(x, (problems[0].n,))]

    def unit(load, car, solar, battery, soc) -> dict:
        return {
            "load_kw": r(load + car), "car_kw": r(car), "solar_kw": r(solar), "battery_kw": r(battery),
            "soc_kwh": r(soc), "net_kw": r(load + car - solar - battery),
        }  # fmt: skip

    def rows(g, ps, pv_common) -> tuple[list[dict], dict]:
        """Split one solved group back into its homes and its common equipment. Unused solar is shared pro rata."""
        available = sum(p.pv_kw for p in ps) + pv_common
        used = np.divide(g.pv_used_kw, available, out=np.zeros_like(available), where=available > 1e-9)
        homes, b, c = [], 0, 0
        for p in ps:
            k = sum(1 for j in p.flex if j.run_steps == 0)
            bat = (g.discharge_kw[b] - g.charge_kw[b], g.soc_kwh[b, 1:]) if p.has_battery else (0.0, 0.0)
            homes.append(unit(C.base_load(p), g.car_kw[c : c + k].sum(0), p.pv_kw * used, *bat))
            b, c = b + p.has_battery, c + k
        bat = (g.discharge_kw[b] - g.charge_kw[b], g.soc_kwh[b, 1:]) if shared is not None and shared.capacity_kwh > 0 else (0.0, 0.0)
        return homes, unit(0.0, g.car_kw[c:].sum(0), pv_common * used, *bat)

    homes, common = rows(joint, problems, pv_shared)
    nets = np.array([h["net_kw"] for h in (*homes, common)])
    given = -np.minimum(nets, 0).sum(0)
    split = [rows(g, [p], pv_shared / len(problems)) for g, p in zip(solo, problems, strict=True)]
    return {
        "together": {
            "homes": homes, "common": common, "import_kw": r(joint.import_kw), "export_kw": r(joint.export_kw),
            "passed_on_kw": r(np.maximum(given - joint.export_kw, 0)),
        },
        "alone": {
            "homes": [
                {**h[0][0], "import_kw": r(g.import_kw), "export_kw": r(g.export_kw)} for h, g in zip(split, solo, strict=True)
            ],
            # everyone's slices of the common equipment, added up
            "common": {k: r(sum(np.array(c[k]) for _, c in split)) for k in split[0][1]},
            "import_kw": r(sum(g.import_kw for g in solo)), "export_kw": r(sum(g.export_kw for g in solo)),
            "passed_on_kw": r(0.0),
        },
    }  # fmt: skip
