"""Domain value objects for the household twin.

Units are explicit in field names: kW for power, kWh for energy, EUR for money,
c/kWh for retail tariff components, EUR/MWh for wholesale prices. Never convert
silently; conversion helpers live in :mod:`nordgrid.domain.tariff`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Battery(BaseModel):
    """Stationary battery. All capacities are *usable* energy."""

    capacity_kwh: float = Field(10.0, ge=0, le=200, description="Usable capacity, kWh")
    max_charge_kw: float = Field(5.0, ge=0, le=100, description="Inverter charge limit, kW (AC side)")
    max_discharge_kw: float = Field(5.0, ge=0, le=100, description="Inverter discharge limit, kW (AC side)")
    eta_charge: float = Field(0.95, gt=0, le=1, description="Charge efficiency (AC->stored)")
    eta_discharge: float = Field(0.95, gt=0, le=1, description="Discharge efficiency (stored->AC)")
    reserve_kwh: float = Field(1.0, ge=0, description="Backup reserve that must never be used, kWh")
    initial_soc_kwh: float | None = Field(None, ge=0, description="Initial stored energy; default = reserve")
    wear_eur_per_kwh: float = Field(0.03, ge=0, le=1, description="Degradation cost per discharged kWh (AC)")
    allow_grid_charging: bool = True
    allow_export_from_battery: bool = False

    @model_validator(mode="after")
    def _check(self) -> Battery:
        if self.reserve_kwh > self.capacity_kwh:
            raise ValueError("reserve_kwh must not exceed capacity_kwh")
        if self.initial_soc_kwh is not None and not (
            self.reserve_kwh - 1e-9 <= self.initial_soc_kwh <= self.capacity_kwh + 1e-9
        ):
            raise ValueError("initial_soc_kwh must lie within [reserve_kwh, capacity_kwh]")
        return self

    @property
    def e0(self) -> float:
        return self.reserve_kwh if self.initial_soc_kwh is None else self.initial_soc_kwh

    @property
    def round_trip_efficiency(self) -> float:
        return self.eta_charge * self.eta_discharge


class GridConnection(BaseModel):
    import_limit_kw: float = Field(17.0, gt=0, le=500, description="Main fuse limit, e.g. 3x25 A ~ 17 kW")
    export_limit_kw: float = Field(17.0, ge=0, le=500)


class Solar(BaseModel):
    capacity_kwp: float = Field(0.0, ge=0, le=100)
    tilt_deg: float = Field(35.0, ge=0, le=90)
    azimuth_deg: float = Field(180.0, ge=0, lt=360, description="180 = south")


class Consumption(BaseModel):
    """Synthetic consumption generator settings, or a reference to imported CSV data."""

    annual_kwh: float = Field(6000.0, gt=0, le=200000)
    heating: Literal["none", "electric", "heat_pump"] = "none"
    routine_shift_h: float = Field(
        0.0, ge=-4, le=4, description="Synthetic load only: this home lives this many hours later (+) or earlier"
    )
    source: Literal["synthetic", "csv"] = "synthetic"
    csv_series_id: str | None = None


class Tariff(BaseModel):
    """Finnish retail electricity contract and network tariff.

    Defaults are *illustrative synthetic settings* chosen to be of a plausible
    order of magnitude; they are not a quote from any retailer or DSO.
    """

    id: str = "fi-spot-illustrative"
    kind: Literal["spot", "fixed"] = "spot"
    fixed_energy_c_per_kwh: float | None = Field(None, description="Fixed-price energy, c/kWh excl. VAT")
    retail_margin_c_per_kwh: float = Field(0.50, ge=-10, le=50, description="Spot margin, c/kWh excl. VAT")
    distribution_c_per_kwh: float = Field(5.00, ge=0, le=50, description="DSO transfer fee, c/kWh excl. VAT")
    electricity_tax_c_per_kwh: float = Field(
        2.253, ge=0, le=20, description="FI tax class I incl. security-of-supply fee, c/kWh excl. VAT"
    )
    vat_rate: float = Field(0.255, ge=0, le=0.5)
    export_margin_c_per_kwh: float = Field(0.30, ge=0, le=20, description="Deducted from spot when selling")
    monthly_fixed_eur: float = Field(
        0.0, ge=0, description="Identical across alternatives; excluded from savings"
    )
    demand_charge_eur_per_kw: float = Field(
        0.0, ge=0, description="Charge on the horizon's peak import kW (0 = no power-based tariff)"
    )

    @model_validator(mode="after")
    def _check(self) -> Tariff:
        if self.kind == "fixed" and self.fixed_energy_c_per_kwh is None:
            raise ValueError("fixed tariff requires fixed_energy_c_per_kwh")
        return self


class Location(BaseModel):
    name: str = "Helsinki"
    latitude: float = Field(60.17, ge=54, le=71)
    longitude: float = Field(24.94, ge=4, le=32)
    zone: Literal["FI"] = "FI"
    timezone: Literal["Europe/Helsinki"] = "Europe/Helsinki"


class FlexLoad(BaseModel):
    """Something the household can move in time: an appliance run or a daily car charge."""

    id: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    label: str = Field(max_length=60)
    kind: Literal["appliance", "ev"] = "appliance"
    energy_kwh: float = Field(gt=0, le=100, description="Energy per day this runs, kWh")
    power_kw: float = Field(3.7, gt=0, le=22, description="EV only: maximum charging power, kW")
    duration_h: float = Field(2.0, gt=0, le=12, description="Appliance only: length of one unbroken run, hours")
    earliest_hour: float = Field(0, ge=0, lt=24, description="Local hour the window opens (car: arrival)")
    latest_hour: float = Field(0, ge=0, lt=24, description="Local hour it must be done by; equal = any time")
    usual_hour: float | None = Field(None, ge=0, lt=24, description="When it runs without planning")


class HouseholdProfile(BaseModel):
    """A validated household configuration (PR-01)."""

    profile_id: str = "demo-home"
    label: str = "Synthetic demo house (Helsinki)"
    synthetic: bool = True
    location: Location = Location()
    consumption: Consumption = Consumption()
    solar: Solar = Solar()
    battery: Battery | None = Battery()
    grid: GridConnection = GridConnection()
    tariff: Tariff = Tariff()
    flexible_loads: list[FlexLoad] = Field(default_factory=list, max_length=6)
