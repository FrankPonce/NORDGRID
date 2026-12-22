"""Optimisation problem and schedule containers shared by the solver, heuristics and checker."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

import numpy as np

from .flex import Job, default_kw
from .models import Battery, GridConnection, Tariff
from .tariff import buy_price_eur_per_kwh, sell_price_eur_per_kwh


@dataclass
class Problem:
    """A single-horizon household dispatch problem on a uniform interval grid."""

    starts_utc: list[datetime]
    dt_h: float
    load_kw: np.ndarray
    pv_kw: np.ndarray
    spot_eur_mwh: np.ndarray
    battery: Battery | None
    grid: GridConnection
    tariff: Tariff
    e0_kwh: float | None = None  # overrides battery.e0 (rolling backtests carry SOC)
    flex: list[Job] = field(default_factory=list)  # movable loads; load_kw excludes them
    co2_g_per_kwh: np.ndarray | None = None  # intensity of grid electricity, needed by the carbon objectives
    objective: str = "min_cost"  # min_cost | min_carbon | balanced
    carbon_eur_per_kg: float = 0.0  # balanced only: weight on emissions, a preference and not a tariff

    def __post_init__(self) -> None:
        n = len(self.starts_utc)
        for name in ("load_kw", "pv_kw", "spot_eur_mwh"):
            arr = np.asarray(getattr(self, name), dtype=float)
            if arr.shape != (n,):
                raise ValueError(f"{name} must have length {n}, got {arr.shape}")
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"{name} contains missing or non-finite values")
            setattr(self, name, arr)
        if np.any(self.load_kw < 0) or np.any(self.pv_kw < 0):
            raise ValueError("load_kw and pv_kw must be non-negative")
        if self.dt_h <= 0:
            raise ValueError("dt_h must be positive")

    def without_planning(self) -> Problem:
        """The same house with its movable loads run at their usual times, as fixed load."""
        if not self.flex:
            return self
        return replace(self, load_kw=self.load_kw + default_kw(self.flex, self.n), flex=[])

    @property
    def n(self) -> int:
        return len(self.starts_utc)

    @property
    def buy(self) -> np.ndarray:
        return buy_price_eur_per_kwh(self.tariff, self.spot_eur_mwh)

    @property
    def sell(self) -> np.ndarray:
        return sell_price_eur_per_kwh(self.tariff, self.spot_eur_mwh)

    @property
    def has_battery(self) -> bool:
        return self.battery is not None and self.battery.capacity_kwh > 0

    @property
    def start_energy(self) -> float:
        if not self.has_battery:
            return 0.0
        return self.battery.e0 if self.e0_kwh is None else self.e0_kwh

    @property
    def terminal_value_eur_per_kwh(self) -> float:
        """Shortfall below the initial stored energy is charged at the horizon mean buy price.

        This terminal rule is identical for every policy (TDD §03, research E1). Never negative: on a day whose mean
        price is below zero, ending short must not earn money (it would make the problem unbounded).
        """
        return max(0.0, float(np.mean(self.buy)))


@dataclass
class Schedule:
    policy: str
    import_kw: np.ndarray
    export_kw: np.ndarray
    charge_kw: np.ndarray
    discharge_kw: np.ndarray
    pv_used_kw: np.ndarray
    soc_kwh: np.ndarray  # length n+1: energy at the start of each interval and at horizon end
    solver_status: str = "simulated"
    mip_gap: float | None = None
    solve_seconds: float | None = None
    binding: list[dict] = field(default_factory=list)
    flex_kw: list[np.ndarray] = field(default_factory=list)  # one array per Problem.flex job

    @property
    def terminal_shortfall_kwh(self) -> float:
        return max(0.0, float(self.soc_kwh[0] - self.soc_kwh[-1]))
