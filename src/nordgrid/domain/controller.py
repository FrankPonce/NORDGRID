"""A year of battery control without hindsight, fast enough to answer while someone waits.

The battery decides every interval from what a real controller has at that moment:

* prices published so far (the next day's arrive at 14:00 Finnish time); beyond them, the last known day repeated,
* expected use: the mean of the same time of day over the previous seven days; expected sun: an average day,
* its own meter: the use and sun of the present interval.

At midnight and at 14:00 it computes what energy in the battery will be worth at each later moment (dynamic programming
over the charge level). Every interval it takes the action that is best for the present meter reading and that value.
`replay_perfect` runs the same method knowing the whole year, which no battery can do: it is the upper bound.
Results are set-points; `policies.simulate` turns them into a physical schedule that the checker verifies.
"""

from __future__ import annotations

import numpy as np

from .problem import Problem

LEVELS = 41
PUBLISH_HOUR = 14
AHEAD_H = 24  # hours of repeated prices beyond the published ones


class _Battery:
    def __init__(self, p: Problem):
        b = p.battery
        self.b, self.dt, self.grid = b, p.dt_h, p.grid
        self.e = np.linspace(b.reserve_kwh, b.capacity_kwh, LEVELS)
        step = self.e[1] - self.e[0]
        self.delta = np.arange(-(LEVELS - 1), LEVELS) * step  # change in stored energy
        self.index = np.arange(LEVELS)[None, :] - np.arange(LEVELS)[:, None] + LEVELS - 1  # [from, to]

    def power(self, delta):
        """AC power for a change in stored energy, + charge / - discharge, kW."""
        return np.where(delta > 0, delta / self.b.eta_charge, delta * self.b.eta_discharge) / self.dt

    def cost(self, power, net, buy, sell):
        """EUR for one interval; infinite where the action is not allowed. `net` is use minus sun, kW."""
        b, dt = self.b, self.dt
        grid = net + power
        c = np.where(grid > 0, grid * buy, np.maximum(grid, -self.grid.export_limit_kw) * sell) * dt
        c = c + np.maximum(-power, 0) * dt * b.wear_eur_per_kwh
        bad = (power > b.max_charge_kw + 1e-9) | (power < -b.max_discharge_kw - 1e-9)
        bad = bad | ((power > 1e-9) & (grid > self.grid.import_limit_kw))
        if not b.allow_grid_charging:
            bad = bad | ((power > 1e-9) & (grid > 1e-9))
        if not b.allow_export_from_battery:
            bad = bad | ((power < -1e-9) & (power < -np.maximum(net, 0) - 1e-9))
        return np.where(bad, np.inf, c)

    def values(self, net, buy, sell) -> np.ndarray:
        """Cost still to come [interval, level] when the battery is run optimally from there; last row is zero."""
        n = len(net)
        c = self.cost(self.power(self.delta)[None, :], net[:, None], buy[:, None], sell[:, None])
        if not self.b.allow_export_from_battery:  # let a discharge step end exactly at zero import
            need = np.maximum(net, 0)[:, None]
            pw = self.power(self.delta)[None, :]
            part = (pw < -need - 1e-9) & (pw > -need - (self.e[1] - self.e[0]) * self.b.eta_discharge / self.dt)
            full = np.maximum(need, 0) * self.dt * self.b.wear_eur_per_kwh  # the rest of the step is lost: conservative
            c = np.where(part & (pw >= -self.b.max_discharge_kw - 1e-9), full, c)
        v = np.zeros((n + 1, LEVELS))
        for t in range(n - 1, -1, -1):
            v[t] = (c[t][self.index] + v[t + 1]).min(axis=1)
        return v

    def act(self, energy, net, buy, sell, after) -> tuple[float, float]:
        """Best set-point now, given the value of energy afterwards; returns (power kW, energy after)."""
        b, dt = self.b, self.dt
        lo = -min(b.max_discharge_kw, max(0.0, energy - b.reserve_kwh) * b.eta_discharge / dt)
        hi = min(b.max_charge_kw, max(0.0, b.capacity_kwh - energy) / (b.eta_charge * dt))
        hi = min(hi, max(0.0, self.grid.import_limit_kw - net))
        if not b.allow_grid_charging:
            hi = min(hi, max(0.0, -net))
        if not b.allow_export_from_battery:
            lo = max(lo, -max(net, 0.0))
        cand = np.empty(LEVELS + 2)
        cand[:LEVELS] = self.e - energy
        cand[:LEVELS] *= np.where(cand[:LEVELS] > 0, 1 / b.eta_charge, b.eta_discharge) / dt
        cand[LEVELS:] = 0.0, -net  # rest, or follow the meter to zero import and export
        cand = np.minimum(np.maximum(cand, lo), hi)
        charge, discharge = np.maximum(cand, 0.0), np.maximum(-cand, 0.0)
        grid = cand + net
        stored = energy + (charge * b.eta_charge - discharge / b.eta_discharge) * dt
        money = np.maximum(grid, 0.0) * buy + np.maximum(np.minimum(grid, 0.0), -self.grid.export_limit_kw) * sell
        k = int((money * dt + discharge * (dt * b.wear_eur_per_kwh) + np.interp(stored, self.e, after)).argmin())
        return float(cand[k]), float(min(max(stored[k], b.reserve_kwh), b.capacity_kwh))


def replay(p: Problem, day: np.ndarray, hour: np.ndarray, load_seen: np.ndarray, sun_seen: np.ndarray) -> np.ndarray:
    """Set-points for the whole period. `day` and `hour` are local; `*_seen` are what the controller expects, kW."""
    m, buy, sell = _Battery(p), p.buy, p.sell
    net, expected = p.load_kw - p.pv_kw, load_seen - sun_seen
    per_day = round(24 / p.dt_h)
    out, energy = np.zeros(p.n), p.start_energy
    starts = np.r_[0, np.nonzero(np.diff(day))[0] + 1, p.n]
    for d in range(len(starts) - 1):
        a, b = starts[d], starts[d + 1]
        noon = a + int(np.searchsorted(hour[a:b], PUBLISH_HOUR))
        after = starts[d + 2] if d + 2 < len(starts) and day[min(b, p.n - 1)] == day[a] + 1 else b
        for i, j, known in ((a, noon, b), (noon, b, after)):
            if i >= j:
                continue
            ahead = min(round(AHEAD_H / p.dt_h), known - a)
            tail = np.arange(known - min(per_day, known - a), known)[:ahead]
            idx = np.r_[np.arange(i, known), tail]
            v = m.values(expected[idx], buy[idx], sell[idx])
            for t in range(i, j):
                out[t], energy = m.act(energy, net[t], buy[t], sell[t], v[t - i + 1])
    return out


def replay_perfect(p: Problem) -> np.ndarray:
    m, buy, sell, net = _Battery(p), p.buy, p.sell, p.load_kw - p.pv_kw
    v = m.values(net, buy, sell)
    out, energy = np.zeros(p.n), p.start_energy
    for t in range(p.n):
        out[t], energy = m.act(energy, net[t], buy[t], sell[t], v[t + 1])
    return out
