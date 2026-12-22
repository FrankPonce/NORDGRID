"""Score a schedule: cost ledger, physical KPIs and constraint check (research E1 metrics)."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .checker import Violation, check_schedule
from .problem import Problem, Schedule
from .tariff import CostLedger, build_ledger


@dataclass
class PolicyResult:
    policy: str
    schedule: Schedule
    ledger: CostLedger
    violations: list[Violation]
    kpis: dict = field(default_factory=dict)

    @property
    def feasible(self) -> bool:
        return not self.violations


def evaluate(p: Problem, s: Schedule) -> PolicyResult:
    from .policies import problem_for

    p = problem_for(p, s.policy)
    wear = p.battery.wear_eur_per_kwh if p.has_battery else 0.0
    ledger = build_ledger(
        p.tariff,
        p.spot_eur_mwh,
        p.dt_h,
        s.import_kw,
        s.export_kw,
        s.discharge_kw,
        wear,
        s.terminal_shortfall_kwh,
        p.terminal_value_eur_per_kwh,
    )
    dt = p.dt_h
    charged = float(np.sum(s.charge_kw) * dt)
    discharged = float(np.sum(s.discharge_kw) * dt)
    stored_delta = float(s.soc_kwh[-1] - s.soc_kwh[0])
    usable = (p.battery.capacity_kwh - p.battery.reserve_kwh) if p.has_battery else 0.0
    pv_total = float(np.sum(p.pv_kw) * dt)
    pv_used = float(np.sum(s.pv_used_kw) * dt)
    kpis = {
        "charged_kwh": charged,
        "discharged_kwh": discharged,
        "throughput_kwh": charged + discharged,
        "battery_losses_kwh": charged - discharged - stored_delta,
        "equivalent_full_cycles": discharged / usable if usable > 0 else 0.0,
        "peak_import_kw": float(np.max(s.import_kw, initial=0.0)),
        "import_kwh": ledger.import_kwh,
        "export_kwh": ledger.export_kwh,
        "load_kwh": float((np.sum(p.load_kw) + sum(float(np.sum(k)) for k in s.flex_kw)) * dt),
        "co2_kg": None if p.co2_g_per_kwh is None else float(np.sum(s.import_kw * p.co2_g_per_kwh) * dt / 1000),
        "pv_available_kwh": pv_total,
        "pv_curtailed_kwh": pv_total - pv_used,
        "self_consumption_ratio": (pv_used - ledger.export_kwh) / pv_used if pv_used > 1e-9 else None,
        "end_soc_kwh": float(s.soc_kwh[-1]),
        "terminal_shortfall_kwh": s.terminal_shortfall_kwh,
    }
    return PolicyResult(s.policy, s, ledger, check_schedule(p, s), kpis)
