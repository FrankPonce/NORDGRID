"""Independent physical-constraint checker (TDD §03, research E1 "reject any infeasible policy").

Deliberately written without reusing solver code: it re-derives every physical rule
from the problem definition and the schedule arrays alone.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .problem import Problem, Schedule

TOL_KW = 1e-5
TOL_KWH = 1e-5


@dataclass
class Violation:
    rule: str
    interval: int | None
    detail: str

    def as_dict(self) -> dict:
        return {"rule": self.rule, "interval": self.interval, "detail": self.detail}


def check_schedule(p: Problem, s: Schedule) -> list[Violation]:
    v: list[Violation] = []
    n, dt = p.n, p.dt_h

    def each(rule: str, mask: np.ndarray, fmt) -> None:
        for t in np.nonzero(mask)[0][:50]:
            v.append(Violation(rule, int(t), fmt(int(t))))

    for name in ("import_kw", "export_kw", "charge_kw", "discharge_kw", "pv_used_kw"):
        arr = getattr(s, name)
        if arr.shape != (n,):
            v.append(Violation("shape", None, f"{name} has shape {arr.shape}, expected ({n},)"))
            return v
        each(f"nonnegative_{name}", arr < -TOL_KW, lambda t, a=arr, nm=name: f"{nm}={a[t]:.6f}")
    if s.soc_kwh.shape != (n + 1,):
        v.append(Violation("shape", None, f"soc_kwh has shape {s.soc_kwh.shape}, expected ({n + 1},)"))
        return v

    bal = s.import_kw + s.pv_used_kw + s.discharge_kw - p.load_kw - s.charge_kw - s.export_kw
    each("energy_balance", np.abs(bal) > 1e-4, lambda t: f"residual {bal[t]:.6f} kW")
    each(
        "solar_available",
        s.pv_used_kw > p.pv_kw + TOL_KW,
        lambda t: f"pv_used {s.pv_used_kw[t]:.4f} > {p.pv_kw[t]:.4f}",
    )
    each("import_limit", s.import_kw > p.grid.import_limit_kw + TOL_KW, lambda t: f"{s.import_kw[t]:.4f} kW")
    each("export_limit", s.export_kw > p.grid.export_limit_kw + TOL_KW, lambda t: f"{s.export_kw[t]:.4f} kW")
    each(
        "simultaneous_import_export",
        (s.import_kw > TOL_KW) & (s.export_kw > TOL_KW),
        lambda t: f"import {s.import_kw[t]:.4f}, export {s.export_kw[t]:.4f}",
    )

    if not p.has_battery:
        each(
            "no_battery_flow",
            (s.charge_kw > TOL_KW) | (s.discharge_kw > TOL_KW),
            lambda t: "battery flow without battery",
        )
        return v

    b = p.battery
    each("charge_power", s.charge_kw > b.max_charge_kw + TOL_KW, lambda t: f"{s.charge_kw[t]:.4f} kW")
    each(
        "discharge_power",
        s.discharge_kw > b.max_discharge_kw + TOL_KW,
        lambda t: f"{s.discharge_kw[t]:.4f} kW",
    )
    each(
        "simultaneous_charge_discharge",
        (s.charge_kw > TOL_KW) & (s.discharge_kw > TOL_KW),
        lambda t: f"charge {s.charge_kw[t]:.4f}, discharge {s.discharge_kw[t]:.4f}",
    )
    if abs(s.soc_kwh[0] - p.start_energy) > TOL_KWH:
        v.append(Violation("initial_soc", 0, f"{s.soc_kwh[0]:.6f} != {p.start_energy:.6f}"))
    expected_next = s.soc_kwh[:-1] + b.eta_charge * s.charge_kw * dt - s.discharge_kw * dt / b.eta_discharge
    each("soc_dynamics", np.abs(s.soc_kwh[1:] - expected_next) > 1e-4, lambda t: f"E[{t + 1}] mismatch")
    each("soc_max", s.soc_kwh > b.capacity_kwh + TOL_KWH, lambda t: f"{s.soc_kwh[t]:.4f} kWh")
    each("soc_reserve", s.soc_kwh < b.reserve_kwh - TOL_KWH, lambda t: f"{s.soc_kwh[t]:.4f} kWh")
    if not b.allow_grid_charging:
        each(
            "grid_charging_forbidden",
            s.charge_kw > s.pv_used_kw + TOL_KW,
            lambda t: "charge exceeds solar used",
        )
    if not b.allow_export_from_battery:
        each(
            "battery_export_forbidden",
            s.export_kw > s.pv_used_kw + TOL_KW,
            lambda t: "export exceeds solar used",
        )
    return v
