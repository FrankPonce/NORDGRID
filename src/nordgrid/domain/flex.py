"""Flexible household loads: appliances and electric cars (PR-11, T17).

A job is something the household wants done every local day inside a window:

* interruptible (`kind="ev"`): any power up to `power_kw`, spread freely over the window, total energy fixed.
* not interruptible (`kind="appliance"`): one unbroken run at constant power for `duration_h`.

A window may cross midnight (arrive 17:00, leave 07:00). Each simulated day is then treated as a typical day: the
hours before departure and after arrival both belong to it. This keeps every day comparable and needs no car
battery level carried between days; it is an assumption, stated with every result.
"""

from __future__ import annotations

from dataclasses import dataclass
from zoneinfo import ZoneInfo

import numpy as np

from .models import FlexLoad

HEL = ZoneInfo("Europe/Helsinki")


@dataclass
class Job:
    """One load on one local day, on the problem's interval grid."""

    load_id: str
    day: int
    allowed: np.ndarray  # bool per interval
    power_kw: float
    energy_kwh: float
    run_steps: int  # 0 = interruptible
    starts: np.ndarray  # feasible start indices (not interruptible)
    default_kw: np.ndarray  # what happens without any planning


def _in_window(hour: np.ndarray, a: float, b: float) -> np.ndarray:
    if a == b:
        return np.ones(len(hour), bool)
    return (hour >= a) & (hour < b) if a < b else (hour >= a) | (hour < b)


def jobs(loads: list[FlexLoad], starts_utc: list, dt_h: float) -> list[Job]:
    """Expand loads to jobs. Raises ValueError when a load cannot be completed inside its window."""
    if not loads:
        return []
    n = len(starts_utc)
    local = [t.astimezone(HEL) for t in starts_utc]
    hour = np.array([t.hour + t.minute / 60 for t in local])
    day = np.array([t.date().toordinal() for t in local])
    out = []
    for f in loads:
        for d in np.unique(day):
            idx = np.nonzero(day == d)[0]
            allowed = np.zeros(n, bool)
            allowed[idx] = _in_window(hour[idx], f.earliest_hour, f.latest_hour)
            # unplanned use starts when the window opens and, if it must, wraps to the start of the same day
            order = idx[allowed[idx]]
            order = np.concatenate([order[hour[order] >= f.earliest_hour], order[hour[order] < f.earliest_hour]])
            default = np.zeros(n)
            if f.kind == "ev":
                if len(order) * dt_h * f.power_kw < f.energy_kwh - 1e-9:
                    raise ValueError(
                        f"{f.label}: {f.energy_kwh} kWh does not fit in its window at {f.power_kw} kW"
                    )
                left = f.energy_kwh
                for t in order:
                    p = min(f.power_kw, left / dt_h)
                    default[t] = p
                    left -= p * dt_h
                    if left <= 1e-9:
                        break
                out.append(Job(f.id, int(d), allowed, f.power_kw, f.energy_kwh, 0, np.array([], int), default))
                continue
            steps = max(1, int(np.ceil(f.duration_h / dt_h - 1e-9)))
            power = f.energy_kwh / (steps * dt_h)
            feasible = np.array(
                [t for t in order if t + steps <= n and np.all(allowed[t : t + steps]) and day[t + steps - 1] == d],
                int,
            )
            if len(feasible) == 0:
                raise ValueError(f"{f.label}: a {f.duration_h} h run does not fit in its window")
            wanted = f.usual_hour if f.usual_hour is not None else f.earliest_hour
            first = min(feasible, key=lambda t, w=wanted: ((hour[t] - w) % 24, t))
            default[first : first + steps] = power
            out.append(Job(f.id, int(d), allowed, power, f.energy_kwh, steps, feasible, default))
    return out


def default_kw(js: list[Job], n: int) -> np.ndarray:
    return sum((j.default_kw for j in js), np.zeros(n))
