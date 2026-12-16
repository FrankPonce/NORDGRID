"""Forecast models for benchmark B01 (FI day-ahead price).

Every model receives a point-in-time ``History`` that contains only observations
published at or before the forecast origin. Models never touch the database.

Registered now (honest baselines; no learned model has been trained yet):
    naive_1d   same CET clock time on the latest known delivery day
    naive_7d   same CET clock time one week before the target day
    mean_7d    mean of the same CET clock time over the 7 most recent known days
Planned challengers (not registered until implemented and backtested):
    lightgbm, fundamental, cfc, hybrid
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

BRU = ZoneInfo("Europe/Brussels")


@dataclass
class History:
    starts: list[datetime]
    ends: list[datetime]
    values: list[float]

    def value_at(self, instant: datetime) -> float | None:
        i = bisect.bisect_right(self.starts, instant) - 1
        if i >= 0 and self.starts[i] <= instant < self.ends[i]:
            return self.values[i]
        return None

    @property
    def last_end(self) -> datetime | None:
        return self.ends[-1] if self.ends else None


def _shift_cet_days(t: datetime, days: int) -> datetime:
    """Same wall-clock time in Europe/Brussels ``days`` earlier (DST-aware)."""
    local = t.astimezone(BRU)
    shifted = (local.replace(tzinfo=None) - timedelta(days=days)).replace(tzinfo=BRU)
    return shifted.astimezone(t.tzinfo)


class Model:
    name: str
    version: str
    description: str
    config: dict = {}

    def predict(self, hist: History, targets: list[datetime]) -> list[float | None]:
        raise NotImplementedError


class NaiveLag(Model):
    def __init__(self, name: str, lag_days: int | None, description: str):
        self.name, self.lag_days, self.description = name, lag_days, description
        self.version = "1.0.0"
        self.config = {"lag_days": lag_days, "clock": "Europe/Brussels"}

    def predict(self, hist: History, targets: list[datetime]) -> list[float | None]:
        out: list[float | None] = []
        if not targets:
            return out
        if self.lag_days is None:
            # latest known delivery day: smallest k>=1 such that the shifted target is known
            first = targets[0]
            k = 1
            while k <= 7 and hist.value_at(_shift_cet_days(first, k)) is None:
                k += 1
            lag = k
        else:
            lag = self.lag_days
        for t in targets:
            out.append(hist.value_at(_shift_cet_days(t, lag)))
        return out


class MeanDays(Model):
    def __init__(self, days: int = 7):
        self.name, self.days = f"mean_{days}d", days
        self.version = "1.0.0"
        self.description = f"Mean of the same CET clock time over the {days} most recent known delivery days"
        self.config = {"days": days, "clock": "Europe/Brussels"}

    def predict(self, hist: History, targets: list[datetime]) -> list[float | None]:
        out: list[float | None] = []
        for t in targets:
            vals = []
            k = 1
            while len(vals) < self.days and k <= self.days + 7:
                v = hist.value_at(_shift_cet_days(t, k))
                if v is not None:
                    vals.append(v)
                k += 1
            out.append(float(np.mean(vals)) if len(vals) == self.days else None)
        return out


B01_MODELS: list[Model] = [
    NaiveLag("naive_1d", None, "Same CET clock time on the most recent known delivery day"),
    NaiveLag("naive_7d", 7, "Same CET clock time one week before the target day"),
    MeanDays(7),
]
