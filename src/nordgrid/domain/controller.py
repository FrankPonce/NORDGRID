"""A year of battery control without hindsight, fast enough to answer while someone waits.

The battery decides every interval from what a real controller has at that moment:

* prices published so far (the next day's arrive at 14:00 Finnish time); beyond them, the last known day repeated,
* expected use: the mean of the same time of day over the previous seven days; expected sun: an average day,
* its own meter: the use and sun of the present interval.

At midnight and at 14:00 it computes what energy in the battery will be worth at each later moment (dynamic programming
over the charge level). Every interval it takes the action that is best for the present meter reading and that value.
`replay_perfect` runs the same method knowing the whole year, which no battery can do: it is the upper bound.
With `Balancing` prices the battery also offers what it does not need to Fingrid's disturbance reserves (FCR-D up and down),
and weighs that income against the bill in every decision. An offer keeps the power and 20 minutes of energy the technical
requirements ask for (Nordic FCR requirements, table 10) and is one constant amount for a whole hour. When the battery chooses,
the reserve price of that hour is not yet used: it expects the past week's average for that hour.
Results are set-points; `policies.simulate` turns them into a physical schedule that the checker verifies.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np

from .problem import Problem, Schedule

LEVELS = 41
PUBLISH_HOUR = 14
AHEAD_H = 24  # hours of repeated prices beyond the published ones
ENDURANCE_H = 1 / 3  # FCR-D: energy for 20 minutes at the full offer
OPPOSITE = 0.2  # FCR-D: part of an offer that must also be free in the other direction, to restore the energy


@dataclass
class Balancing:
    """EUR per kW and hour that reach the household, per interval: what is paid, and what the battery expected."""

    up: np.ndarray
    down: np.ndarray
    up_seen: np.ndarray
    down_seen: np.ndarray


def offers(b, power, e0, e1, up_max=np.inf, down_max=np.inf) -> np.ndarray:
    """The three corner points of what may be offered, kW: [corner, (up, down), ...]. `power` is + charge, - discharge."""
    room_up = np.maximum(0.0, b.max_discharge_kw + power)  # stopping to charge counts as well as discharging
    room_down = np.maximum(0.0, b.max_charge_kw - power)
    a = np.minimum(np.maximum(0.0, np.minimum(e0, e1) - b.reserve_kwh) * b.eta_discharge / ENDURANCE_H, up_max)
    d = np.minimum(np.maximum(0.0, b.capacity_kwh - np.maximum(e0, e1)) / b.eta_charge / ENDURANCE_H, down_max)
    a, d = np.maximum(a, 0.0), np.maximum(d, 0.0)

    def other(first, cap, room_same, room_other):  # the most of one product beside `first` of the other
        return np.maximum(0.0, np.minimum(cap, np.minimum(room_other - OPPOSITE * first, (room_same - first) / OPPOSITE)))

    u1 = np.minimum(a, np.minimum(room_up, room_down / OPPOSITE))
    d2 = np.minimum(d, np.minimum(room_down, room_up / OPPOSITE))
    both = 1 - OPPOSITE**2
    u3 = np.minimum(u1, np.maximum(0.0, (room_up - OPPOSITE * room_down) / both))
    return np.stack(
        [
            np.stack([u1, other(u1, d, room_up, room_down)]),
            np.stack([other(d2, a, room_down, room_up), d2]),
            np.stack([u3, other(u3, d, room_up, room_down)]),
        ]
    )


def offered(p: Problem, s: Schedule, m: Balancing) -> tuple[np.ndarray, np.ndarray]:
    """What the schedule leaves free to offer, kW up and down: one amount for every whole hour, within every rule."""
    power, grid = s.charge_kw - s.discharge_kw, s.import_kw - s.export_kw
    c = offers(
        p.battery, power, s.soc_kwh[:-1], s.soc_kwh[1:], p.grid.export_limit_kw + grid, p.grid.import_limit_kw - grid
    )
    best = (c[:, 0] * m.up_seen + c[:, 1] * m.down_seen).argmax(axis=0)
    i = np.arange(p.n)
    hour = np.array([t.replace(minute=0) for t in p.starts_utc])
    first = np.r_[0, np.nonzero(hour[1:] != hour[:-1])[0] + 1]
    size = np.diff(np.r_[first, p.n])
    return tuple(np.repeat(np.minimum.reduceat(c[best, k, i], first), size) for k in (0, 1))


def balancing_income(p: Problem, s: Schedule, m: Balancing) -> np.ndarray:
    """EUR per interval."""
    up, down = offered(p, s, m)
    return (up * m.up + down * m.down) * p.dt_h


class _Batteries:
    """Several batteries on the same connection, tariff and hours, worked out side by side. Arrays start with [battery, ...]."""

    def __init__(self, ps: list[Problem]):
        self.dt, self.grid, bs = ps[0].dt_h, ps[0].grid, [p.battery for p in ps]
        names = ("capacity_kwh", "reserve_kwh", "max_charge_kw", "max_discharge_kw", "eta_charge", "eta_discharge", "wear_eur_per_kwh")
        self.b = SimpleNamespace(**{k: np.array([[float(getattr(b, k))] for b in bs]) for k in names})
        self.from_grid = np.array([[b.allow_grid_charging] for b in bs])
        self.to_grid = np.array([[b.allow_export_from_battery] for b in bs])
        self.e = np.linspace(self.b.reserve_kwh[:, 0], self.b.capacity_kwh[:, 0], LEVELS, axis=1)
        self.step = self.e[:, 1:2] - self.e[:, :1]
        # no battery moves more levels in one interval than its power allows
        most = np.maximum(self.b.max_charge_kw * self.b.eta_charge, self.b.max_discharge_kw / self.b.eta_discharge) * self.dt
        self.reach = min(LEVELS - 1, int(np.ceil((most / self.step).max() + 1e-6)))
        self.delta = np.arange(-self.reach, self.reach + 1) * self.step  # change in stored energy
        b3 = SimpleNamespace(**{k: v[:, :, None] for k, v in vars(self.b).items()})
        to = np.clip(self.e[:, :, None] + self.delta[:, None, :], b3.reserve_kwh, b3.capacity_kwh)
        c = offers(b3, self.power(self.delta)[:, None, :], self.e[:, :, None], to)
        self.corners = np.moveaxis(c, 1, 0) * self.dt  # [up or down, corner, battery, from, change], kWh offered
        self.row = np.arange(len(ps))
        self.at = (self.row * LEVELS)[:, None]

    def power(self, delta):
        """AC power for a change in stored energy, + charge / - discharge, kW."""
        return np.where(delta > 0, delta / self.b.eta_charge, delta * self.b.eta_discharge) / self.dt

    def cost(self, net, buy, sell):
        """EUR for one interval [interval, battery, change]; infinite where not allowed. `net` is use minus sun, kW."""
        b, dt, power = self.b, self.dt, self.power(self.delta)[None]
        net, buy, sell = net.T[:, :, None], buy[:, None, None], sell[:, None, None]
        grid, need = net + power, np.maximum(net, 0)
        c = np.where(grid > 0, grid * buy, np.maximum(grid, -self.grid.export_limit_kw) * sell) * dt
        c = c + np.maximum(-power, 0) * dt * b.wear_eur_per_kwh
        bad = (power > b.max_charge_kw + 1e-9) | (power < -b.max_discharge_kw - 1e-9)
        bad = bad | ((power > 1e-9) & (grid > self.grid.import_limit_kw))
        bad = bad | (~self.from_grid & (power > 1e-9) & (grid > 1e-9))
        bad = bad | (~self.to_grid & (power < -1e-9) & (power < -need - 1e-9))
        c = np.where(bad, np.inf, c)
        # without export, let a discharge step end exactly at zero import; the rest of the step is lost: conservative
        part = ~self.to_grid & (power < -need - 1e-9) & (power > -need - self.step * b.eta_discharge / dt)
        return np.where(part & (power >= -b.max_discharge_kw - 1e-9), need * dt * b.wear_eur_per_kwh, c)

    def values(self, net, buy, sell, up=None, down=None) -> np.ndarray:
        """Cost still to come [interval, battery, level] when run optimally from there; last row is zero."""
        n, r = len(buy), self.reach
        c = self.cost(net, buy, sell)[:, :, None, :]
        if up is not None:  # an hour's prices repeat: work out each pair once
            pairs, which = np.unique(np.stack([up, down]), axis=1, return_inverse=True)
            which = which.ravel()
            income = [(u * self.corners[0] + d * self.corners[1]).max(axis=0) for u, d in pairs.T]
        padded = np.full((n + 1, len(net), LEVELS + 2 * r), np.inf)  # leaving the battery's range costs infinitely much
        v = padded[:, :, r : r + LEVELS]
        v[n] = 0.0
        reachable = np.lib.stride_tricks.sliding_window_view(padded, 2 * r + 1, axis=2)  # [interval, battery, from, change]
        stay = np.empty(reachable.shape[1:])
        for t in range(n - 1, -1, -1):
            np.add(c[t], reachable[t + 1], out=stay)
            if up is not None:
                np.subtract(stay, income[which[t]], out=stay)
            stay.min(axis=2, out=v[t])
        return v

    def act(self, energy, net, buy, sell, after, up=None, down=None) -> tuple[np.ndarray, np.ndarray]:
        """Best set-points now, given the value of energy afterwards; returns (power kW, energy after)."""
        b, dt = self.b, self.dt
        energy, net = energy[:, None], net[:, None]
        lo = -np.minimum(b.max_discharge_kw, np.maximum(0.0, energy - b.reserve_kwh) * b.eta_discharge / dt)
        hi = np.minimum(b.max_charge_kw, np.maximum(0.0, b.capacity_kwh - energy) / (b.eta_charge * dt))
        hi = np.minimum(hi, np.maximum(0.0, self.grid.import_limit_kw - net))
        hi = np.where(self.from_grid, hi, np.minimum(hi, np.maximum(0.0, -net)))
        lo = np.where(self.to_grid, lo, np.maximum(lo, -np.maximum(net, 0.0)))
        cand = np.empty((len(net), LEVELS + 2))
        cand[:, :LEVELS] = self.power(self.e - energy)
        cand[:, LEVELS] = 0.0  # rest
        cand[:, LEVELS + 1 :] = -net  # follow the meter to zero import and export
        cand = np.minimum(np.maximum(cand, lo), hi)
        charge, discharge = np.maximum(cand, 0.0), np.maximum(-cand, 0.0)
        grid = cand + net
        stored = energy + (charge * b.eta_charge - discharge / b.eta_discharge) * dt
        money = np.maximum(grid, 0.0) * buy + np.maximum(np.minimum(grid, 0.0), -self.grid.export_limit_kw) * sell
        where = np.minimum(np.maximum((stored - self.e[:, :1]) / self.step, 0.0), LEVELS - 1.0)
        level = np.minimum(where.astype(np.intp), LEVELS - 2)
        worth, level = after.ravel(), level + self.at
        below = worth[level]
        total = money * dt + discharge * (dt * b.wear_eur_per_kwh) + below + (where + self.at - level) * (worth[level + 1] - below)
        if up is not None:
            c = offers(b, cand, energy, stored, self.grid.export_limit_kw + grid, self.grid.import_limit_kw - grid)
            total -= (up * c[:, 0] + down * c[:, 1]).max(axis=0) * dt
        k = total.argmin(axis=1)
        full = np.minimum(np.maximum(stored[self.row, k], b.reserve_kwh[:, 0]), b.capacity_kwh[:, 0])
        return cand[self.row, k], full


def replay_many(
    ps: list[Problem],
    day: np.ndarray,
    hour: np.ndarray,
    load_seen: list[np.ndarray],
    sun_seen: list[np.ndarray],
    extra: Balancing | None = None,
    tick: Callable[[float], None] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Set-points [battery, interval] for the whole period, first without hindsight, then knowing everything.

    The problems share hours, prices, tariff and connection. `day` and `hour` are local; `*_seen` are what the controller
    expects, kW. All batteries advance together, which is several times faster than one after another.
    """
    n, k, first = ps[0].n, len(ps), ps[0]
    if any(q.n != n or q.dt_h != first.dt_h or q.grid != first.grid or q.tariff != first.tariff for q in ps) or any(
        q.spot_eur_mwh is not first.spot_eur_mwh and not np.array_equal(q.spot_eur_mwh, first.spot_eur_mwh) for q in ps
    ):
        raise ValueError("replay_many needs problems with the same hours, prices, tariff and connection")
    buy, sell = first.buy, first.sell
    net = np.stack([q.load_kw - q.pv_kw for q in ps])
    expected = np.stack([a - b for a, b in zip(load_seen, sun_seen, strict=True)])
    plan, both = _Batteries(ps), _Batteries([*ps, *ps])
    truth = plan.values(net, buy, sell, *((extra.up, extra.down) if extra else ()))
    zero = np.zeros(n)
    seen_up, seen_down = (extra.up_seen, extra.down_seen) if extra else (zero, zero)
    up = np.stack([seen_up, extra.up if extra else zero])[:, None].repeat(k, 1).reshape(2 * k, 1, n)
    down = np.stack([seen_down, extra.down if extra else zero])[:, None].repeat(k, 1).reshape(2 * k, 1, n)
    per_day, net2 = round(24 / first.dt_h), np.concatenate([net, net])
    out, energy = np.zeros((2 * k, n)), np.array([q.start_energy for q in ps] * 2, dtype=float)
    after = np.empty((2 * k, LEVELS))
    starts = np.r_[0, np.nonzero(np.diff(day))[0] + 1, n]
    for d in range(len(starts) - 1):
        if tick and d % 20 == 0:
            tick(d / len(starts))
        a, b = starts[d], starts[d + 1]
        noon = a + int(np.searchsorted(hour[a:b], PUBLISH_HOUR))
        known_next = starts[d + 2] if d + 2 < len(starts) and day[min(b, n - 1)] == day[a] + 1 else b
        for i, j, known in ((a, noon, b), (noon, b, known_next)):
            if i >= j:
                continue
            ahead = min(round(AHEAD_H / first.dt_h), known - a)
            tail = np.arange(known - min(per_day, known - a), known)[:ahead]
            idx = np.r_[np.arange(i, known), tail]
            # reserve prices ahead are not known: today's expectation for the same time of day stands for them
            like = i + (idx - i) % per_day if i + per_day <= n else np.minimum(idx, n - 1)
            v = plan.values(expected[:, idx], buy[idx], sell[idx], *((seen_up[like], seen_down[like]) if extra else ()))
            for t in range(i, j):
                after[:k], after[k:] = v[t - i + 1], truth[t + 1]
                paid = (up[:, :, t], down[:, :, t]) if extra else ()
                out[:, t], energy = both.act(energy, net2[:, t], buy[t], sell[t], after, *paid)
    return out[:k], out[k:]


def replay(
    p: Problem, day: np.ndarray, hour: np.ndarray, load_seen: np.ndarray, sun_seen: np.ndarray, extra: Balancing | None = None
) -> np.ndarray:
    """Set-points of one battery for the whole period, without hindsight."""
    return replay_many([p], day, hour, [load_seen], [sun_seen], extra)[0][0]


def replay_perfect(p: Problem, extra: Balancing | None = None) -> np.ndarray:
    """Set-points of one battery that knows the whole period in advance."""
    zero = np.zeros(p.n)
    return replay_many([p], zero, zero, [zero], [zero], extra)[1][0]
