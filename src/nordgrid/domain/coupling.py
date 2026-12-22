"""How an hourly price change from the market model reaches quarter-hourly household prices.

This is an APPROXIMATION, not coupled market clearing. The market model solves Finland hour by hour; homes pay
quarter-hourly prices. Nobody has cleared the market for the changed day at quarter-hour resolution, so where inside an
hour the change falls is unknown. The services use `flat`: every quarter-hour of an hour moves by that hour's change.

The other shapes exist only to measure how much that choice matters (research/coupling_sensitivity.py). All of them
keep each hour's mean change exactly, so they differ from `flat` only in how the change is spread inside the hour.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np

METHOD = "hourly-change-flat-1"  # part of every downstream simulation id: change it when `flat` changes
SHAPES = ("flat", "ramp", "stretch", "front", "back")


def hour_of(starts_utc: list[datetime]) -> list[datetime]:
    return [t.replace(minute=0, second=0, microsecond=0) for t in starts_utc]


def spread(spot: np.ndarray, hours: list, change: dict, shape: str = "flat") -> np.ndarray:
    """The price change per interval. hours[i] is the hour of interval i; change maps an hour to EUR/MWh."""
    if shape not in SHAPES:
        raise ValueError(f"shape must be one of {SHAPES}")
    per = np.array([change[h] for h in hours], float)
    if shape == "flat":
        return per
    keys = list(dict.fromkeys(hours))
    groups = [np.array([i for i, h in enumerate(hours) if h == k]) for k in keys]
    if shape == "ramp":  # the change moves smoothly from one hour to the next instead of in steps
        mid = [g.mean() for g in groups]
        out = np.interp(np.arange(len(hours)), mid, [change[k] for k in keys])
    elif shape == "stretch":  # differences inside the hour grow or shrink with the price level (at most doubled)
        out = per.copy()
        for g, k in zip(groups, keys, strict=True):
            m = spot[g].mean()
            gain = np.clip((m + change[k]) / m, 0.0, 2.0) if abs(m) > 1.0 else 1.0
            out[g] = change[k] + (gain - 1.0) * (spot[g] - m)
    else:  # stress tests: three quarters of the change falls in one half of the hour
        out = per.copy()
        for g, k in zip(groups, keys, strict=True):
            if len(g) > 1:
                early = np.arange(len(g)) < len(g) / 2
                out[g] = change[k] * np.where(early == (shape == "front"), 1.5, 0.5)
    for g, k in zip(groups, keys, strict=True):
        out[g] += change[k] - out[g].mean()  # exact hourly mean, whatever the shape
    return out
