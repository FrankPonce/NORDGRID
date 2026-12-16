"""Tariff conversion and cost ledger (PR-01/PR-08, TDD §03 cost ledger).

Conventions
-----------
* Wholesale spot prices: EUR/MWh (as published).
* Retail components: c/kWh excl. VAT.
* Internal optimisation prices: EUR/kWh.
* VAT is applied to energy (spot or fixed), retail margin, distribution and
  electricity tax. VAT on negative spot prices follows ``Tariff`` rules: we
  apply VAT to the signed energy component (documented assumption, ADR-0005).
* Export compensation for a private seller: spot - export margin, no VAT, no tax.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .models import Tariff

C_PER_EUR = 100.0
KWH_PER_MWH = 1000.0


def energy_component_eur_per_kwh(tariff: Tariff, spot_eur_mwh: np.ndarray) -> np.ndarray:
    if tariff.kind == "fixed":
        return np.full_like(spot_eur_mwh, tariff.fixed_energy_c_per_kwh / C_PER_EUR, dtype=float)
    return spot_eur_mwh / KWH_PER_MWH + tariff.retail_margin_c_per_kwh / C_PER_EUR


def buy_price_eur_per_kwh(tariff: Tariff, spot_eur_mwh: np.ndarray) -> np.ndarray:
    """All-in marginal import price incl. VAT, EUR/kWh."""
    spot_eur_mwh = np.asarray(spot_eur_mwh, dtype=float)
    pre_vat = (
        energy_component_eur_per_kwh(tariff, spot_eur_mwh)
        + tariff.distribution_c_per_kwh / C_PER_EUR
        + tariff.electricity_tax_c_per_kwh / C_PER_EUR
    )
    return pre_vat * (1.0 + tariff.vat_rate)


def sell_price_eur_per_kwh(tariff: Tariff, spot_eur_mwh: np.ndarray) -> np.ndarray:
    """Export compensation, EUR/kWh. May be negative when spot is negative."""
    spot_eur_mwh = np.asarray(spot_eur_mwh, dtype=float)
    return spot_eur_mwh / KWH_PER_MWH - tariff.export_margin_c_per_kwh / C_PER_EUR


@dataclass
class CostLedger:
    """Itemised cost of a schedule over a horizon. Positive = cost to household."""

    energy_eur: float = 0.0
    distribution_eur: float = 0.0
    electricity_tax_eur: float = 0.0
    vat_eur: float = 0.0
    export_revenue_eur: float = 0.0
    demand_charge_eur: float = 0.0
    wear_eur: float = 0.0
    terminal_adjustment_eur: float = 0.0
    fixed_charges_eur: float = 0.0  # informational; identical across alternatives
    import_kwh: float = 0.0
    export_kwh: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def total_eur(self) -> float:
        """Comparable total; excludes fixed charges common to all alternatives."""
        return (
            self.energy_eur
            + self.distribution_eur
            + self.electricity_tax_eur
            + self.vat_eur
            - self.export_revenue_eur
            + self.demand_charge_eur
            + self.wear_eur
            + self.terminal_adjustment_eur
        )

    def as_dict(self) -> dict:
        d = {k: round(v, 6) if isinstance(v, float) else v for k, v in self.__dict__.items()}
        d["total_eur"] = round(self.total_eur, 6)
        return d


def build_ledger(
    tariff: Tariff,
    spot_eur_mwh: np.ndarray,
    dt_h: float,
    import_kw: np.ndarray,
    export_kw: np.ndarray,
    discharge_kw: np.ndarray,
    wear_eur_per_kwh: float,
    terminal_shortfall_kwh: float,
    terminal_value_eur_per_kwh: float,
) -> CostLedger:
    imp_kwh = np.asarray(import_kw) * dt_h
    exp_kwh = np.asarray(export_kw) * dt_h
    energy = float(np.sum(imp_kwh * energy_component_eur_per_kwh(tariff, np.asarray(spot_eur_mwh, float))))
    dist = float(np.sum(imp_kwh)) * tariff.distribution_c_per_kwh / C_PER_EUR
    tax = float(np.sum(imp_kwh)) * tariff.electricity_tax_c_per_kwh / C_PER_EUR
    vat = (energy + dist + tax) * tariff.vat_rate
    exp_rev = float(np.sum(exp_kwh * sell_price_eur_per_kwh(tariff, spot_eur_mwh)))
    led = CostLedger(
        energy_eur=energy,
        distribution_eur=dist,
        electricity_tax_eur=tax,
        vat_eur=vat,
        export_revenue_eur=exp_rev,
        demand_charge_eur=float(np.max(import_kw, initial=0.0)) * tariff.demand_charge_eur_per_kw,
        wear_eur=float(np.sum(np.asarray(discharge_kw) * dt_h)) * wear_eur_per_kwh,
        terminal_adjustment_eur=terminal_shortfall_kwh * terminal_value_eur_per_kwh,
        import_kwh=float(np.sum(imp_kwh)),
        export_kwh=float(np.sum(exp_kwh)),
    )
    if tariff.monthly_fixed_eur:
        led.notes.append("Monthly fixed charges are identical across alternatives and excluded from totals.")
    return led
