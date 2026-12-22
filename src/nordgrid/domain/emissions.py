"""CO2 of the modelled Finnish day, on the same direct-combustion basis as Fingrid's published estimate.

Fingrid publishes the emission factor of Finnish production and consumption, not the factor of each source. The
factors below are what its estimates imply: recovered by non-negative least squares on 2025 hourly data and checked
on 2026 (research/emission_factors.py, research/results/emission_factors.json). They are averages, not marginal.
"""

from __future__ import annotations

import numpy as np

FACTORS = {
    "nuclear": 0.0,
    "hydro": 0.0,
    "wind": 0.0,
    "chp_district_heat": 265.1,
    "chp_industry": 111.1,
    "reserve_small": 326.6,
    "other": 2.7,
    # never seen in the fit period, so these two cannot be recovered: direct emissions of coal condensing
    # (IPCC AR5 WG3 Annex III, median) and, assumed equal, of oil-fired peaking plant. Demand response burns nothing.
    "condensing": 760.0,
    "peaking": 760.0,
    "demand_response": 0.0,
}
IMPORT_FACTORS = {"SE1": 15.1, "SE3": 11.3, "EE": 427.6, "NO4": 7.8}
METHOD = [
    "CO2 is direct combustion only, on Fingrid's basis: production + imports - exports at the production average.",
    "Factors per source are recovered from Fingrid's published estimates (2025, checked on 2026); the reserve "
    "condensing and peaking blocks use an assumed 760 g/kWh. Average, not marginal, emissions.",
    "On 26 sampled days of 2026 the model's own level was 38 g/kWh against a measured 24: it imports too much "
    "Estonian power and sometimes starts reserve plant that stayed off. Scenarios therefore show the measured level "
    "plus the model's change, never the model's level alone.",
    "Import factors are held at their 2025 averages; neighbours' plants do not respond in this model.",
]


def day_emissions(r) -> dict:
    """Tonnes for the day and gCO2 per kWh consumed, for a fi_market.DayResult."""
    gen = {k: float(np.sum(v)) for k, v in r.generation_mw.items() if k != "demand_response"}  # MWh
    prod_mwh = sum(gen.values())
    prod_t = sum(mwh * FACTORS[k] for k, mwh in gen.items()) / 1000
    imp = {z: float(np.sum(np.maximum(v, 0))) for z, v in r.imports_mw.items()}
    exp_mwh = sum(float(np.sum(np.maximum(-v, 0))) for v in r.imports_mw.values())
    imp_t = sum(mwh * IMPORT_FACTORS[z] for z, mwh in imp.items()) / 1000
    exp_t = exp_mwh * prod_t / prod_mwh if prod_mwh else 0.0
    used = prod_mwh + sum(imp.values()) - exp_mwh
    total = prod_t + imp_t - exp_t
    return {
        "co2_t": round(total, 0),
        "co2_production_t": round(prod_t, 0),
        "co2_import_t": round(imp_t, 0),
        "co2_g_per_kwh": round(1000 * total / used, 1) if used else None,
    }
