"""T18 models: baselines, ridge, LightGBM (point = L1 objective, plus 10/90 % quantiles).

LightGBM is an optional extra (`uv sync --extra forecast`), needed to train. Baselines, ridge and predicting from a
saved model need only numpy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


def matrix(rows: list[dict], cols: list[str]) -> np.ndarray:
    return np.array([[r.get(c, math.nan) for c in cols] for r in rows], dtype=float)


# ---------------------------------------------------------------- baselines
def naive(rows: list[dict], task: str) -> np.ndarray:
    """Demand: same hour a week earlier. Solar: mean per-site surplus at that hour 14-20 days earlier."""
    key = "lag_d7" if task == "demand" else "clim14_20"
    return np.array([r[key] for r in rows], dtype=float)


# ---------------------------------------------------------------- ridge (closed form, one-hot hour)
@dataclass
class Ridge:
    cols: list[str]
    alpha: float = 1.0
    mu: np.ndarray | None = None
    sd: np.ndarray | None = None
    w: np.ndarray | None = None
    fill: np.ndarray | None = None

    def _x(self, rows: list[dict]) -> np.ndarray:
        x = matrix(rows, self.cols)
        x = np.where(np.isnan(x), self.fill, x)
        hours = np.zeros((len(rows), 24))
        hours[np.arange(len(rows)), [int(r["hour"]) for r in rows]] = 1
        return np.hstack([(x - self.mu) / self.sd, hours])

    def fit(self, rows: list[dict], y: np.ndarray) -> Ridge:
        ok = ~np.isnan(y)
        x = matrix([r for r, k in zip(rows, ok, strict=True) if k], self.cols)
        self.fill = np.nanmedian(x, axis=0)
        x = np.where(np.isnan(x), self.fill, x)
        self.mu, self.sd = x.mean(0), x.std(0) + 1e-9
        xs = self._x([r for r, k in zip(rows, ok, strict=True) if k])
        a = xs.T @ xs + self.alpha * np.eye(xs.shape[1])
        self.w = np.linalg.solve(a, xs.T @ y[ok])
        return self

    def predict(self, rows: list[dict]) -> np.ndarray:
        return self._x(rows) @ self.w


# ---------------------------------------------------------------- saved LightGBM trees, numpy only
class TreeModel:
    """Predicts from a LightGBM text file without the library (servers that only run a trained model).

    Covers what our models use: numerical splits, one output, no linear leaves. Anything else is refused.
    """

    def __init__(self, text: str):
        self.trees = []
        for block in text.split("\nTree=")[1:]:
            t = dict(line.split("=", 1) for line in block.split("end of trees")[0].splitlines() if "=" in line)
            if t["num_cat"] != "0" or t.get("is_linear", "0") != "0":
                raise ValueError("categorical splits and linear leaves are not supported")
            leaf = np.array(t["leaf_value"].split(), dtype=float)
            if t["num_leaves"] == "1":
                self.trees.append((None, None, None, None, None, leaf))
                continue
            kind = np.array(t["decision_type"].split(), dtype=int)
            if (~np.isin(kind & 12, (0, 8))).any():
                raise ValueError("zero-as-missing splits are not supported")
            self.trees.append((
                np.array(t["split_feature"].split(), dtype=int),
                np.array(t["threshold"].split(), dtype=float),
                kind,
                np.array(t["left_child"].split(), dtype=int),
                np.array(t["right_child"].split(), dtype=int),
                leaf,
            ))
        if not self.trees:
            raise ValueError("no trees in model file")

    def predict(self, x: np.ndarray) -> np.ndarray:
        out = np.zeros(len(x))
        for feat, thr, kind, left, right, leaf in self.trees:
            if feat is None:
                out += leaf[0]
                continue
            node = np.zeros(len(x), dtype=int)  # >= 0: split, < 0: leaf ~node
            while (live := np.flatnonzero(node >= 0)).size:
                n = node[live]
                v = x[live, feat[n]]
                missing = np.isnan(v)
                goes_left = np.where(missing, 0.0, v) <= thr[n]  # no missing handling learned: NaN counts as 0
                goes_left = np.where(missing & (kind[n] & 8 > 0), kind[n] & 2 > 0, goes_left)
                node[live] = np.where(goes_left, left[n], right[n])
            out += leaf[~node]
        return out


# ---------------------------------------------------------------- LightGBM (native API: no scikit-learn needed)
@dataclass
class GBM:
    cols: list[str]
    params: dict = field(default_factory=dict)
    seed: int = 0
    models: dict = field(default_factory=dict)
    best_iter: dict = field(default_factory=dict)
    base: str | None = None  # residual mode: learn y - row[base], predict row[base] + model

    def _offset(self, rows) -> np.ndarray:
        return np.array([r[self.base] for r in rows], dtype=float) if self.base else np.zeros(len(rows))

    def _base(self, objective: str, alpha: float | None = None) -> dict:
        p = {
            "objective": objective,
            "learning_rate": 0.05,
            "num_leaves": 31,
            "min_data_in_leaf": 30,
            "bagging_fraction": 0.9,
            "bagging_freq": 1,
            "feature_fraction": 0.9,
            "seed": self.seed,
            "deterministic": True,
            "num_threads": 1,
            "verbose": -1,
        }
        if alpha is not None:
            p["alpha"] = alpha
        extra = dict(self.params)
        if "min_child_samples" in extra:
            extra["min_data_in_leaf"] = extra.pop("min_child_samples")
        extra.pop("n_estimators", None)
        return {**p, **extra}

    def fit(self, rows, y, val_rows=None, val_y=None, n_estimators: dict | None = None) -> GBM:
        import lightgbm as lgb

        y = y - self._offset(rows)
        if val_y is not None:
            val_y = val_y - self._offset(val_rows)
        ok = ~np.isnan(y)
        train = lgb.Dataset(matrix(rows, self.cols)[ok], y[ok], free_raw_data=False)
        rounds = int(self.params.get("n_estimators", 3000))
        for name, (obj, a) in {
            "p50": ("l1", None),
            "q10": ("quantile", 0.1),
            "q90": ("quantile", 0.9),
        }.items():
            params = self._base(obj, a)
            if n_estimators:
                self.models[name] = lgb.train(params, train, num_boost_round=n_estimators[name])
            elif val_rows is not None:
                vok = ~np.isnan(val_y)
                val = lgb.Dataset(matrix(val_rows, self.cols)[vok], val_y[vok], reference=train)
                m = lgb.train(
                    params,
                    train,
                    num_boost_round=rounds,
                    valid_sets=[val],
                    callbacks=[lgb.early_stopping(100, verbose=False)],
                )
                self.best_iter[name] = int(m.best_iteration or rounds)
                self.models[name] = m
            else:
                self.models[name] = lgb.train(params, train, num_boost_round=rounds)
        return self

    def save(self, path) -> None:
        """One LightGBM text file per quantile + a JSON card (columns, params, iterations)."""
        import json
        from pathlib import Path

        p = Path(path)
        p.mkdir(parents=True, exist_ok=True)
        for k, m in self.models.items():
            m.save_model(str(p / f"{k}.txt"), num_iteration=self.best_iter.get(k) or None)
        (p / "card.json").write_text(
            json.dumps({"cols": self.cols, "params": self.params, "seed": self.seed, "base": self.base}),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path) -> GBM:
        import json
        from pathlib import Path

        try:
            import lightgbm as lgb
        except (ImportError, OSError):  # not installed, or its OpenMP system library is missing
            lgb = None

        p = Path(path)
        card = json.loads((p / "card.json").read_text(encoding="utf-8"))
        if (
            "base" not in card
        ):  # cards written before 2026-12-17 did not record residual mode: refuse to guess
            raise ValueError(f"{p}/card.json has no 'base' field; re-save the model or add it explicitly")
        g = cls(card["cols"], card["params"], card["seed"], base=card["base"])
        files = {k: p / f"{k}.txt" for k in ("p50", "q10", "q90")}
        g.models = {
            k: lgb.Booster(model_file=str(f)) if lgb else TreeModel(f.read_text(encoding="utf-8"))
            for k, f in files.items()
        }
        return g

    def predict(self, rows) -> dict[str, np.ndarray]:
        x = matrix(rows, self.cols)
        out = {}
        for k, m in self.models.items():
            it = self.best_iter.get(k)
            out[k] = (m.predict(x, num_iteration=it) if it else m.predict(x)) + self._offset(rows)
        lo, hi = np.minimum(out["q10"], out["q90"]), np.maximum(out["q10"], out["q90"])  # no crossing
        return {"p50": out["p50"], "q10": lo, "q90": hi}


# ---------------------------------------------------------------- metrics
def pinball(y: np.ndarray, q: np.ndarray, tau: float) -> float:
    d = y - q
    return float(np.nanmean(np.maximum(tau * d, (tau - 1) * d)))


def metrics(
    y: np.ndarray, p: np.ndarray, q10: np.ndarray | None = None, q90: np.ndarray | None = None
) -> dict:
    ok = ~np.isnan(y) & ~np.isnan(p)
    e = p[ok] - y[ok]
    out = {
        "n": int(ok.sum()),
        "mae": float(np.mean(np.abs(e))),
        "rmse": float(np.sqrt(np.mean(e**2))),
        "bias": float(np.mean(e)),
    }
    if q10 is not None and q90 is not None:
        yy, lo, hi = y[ok], q10[ok], q90[ok]
        out |= {
            "pinball_q10": pinball(yy, lo, 0.1),
            "pinball_q90": pinball(yy, hi, 0.9),
            "coverage_80": float(np.mean((yy >= lo) & (yy <= hi))),
            "mean_width_80": float(np.mean(hi - lo)),
        }
    return out


def block_ci(diff: np.ndarray, block: int = 7, n: int = 4000, seed: int = 0) -> list[float]:
    """95 % CI of the mean of a per-day difference series, moving 7-day blocks (paired bootstrap)."""
    diff = diff[~np.isnan(diff)]
    nb = len(diff) // block
    if nb < 2:
        return [math.nan, math.nan]
    b = diff[: nb * block].reshape(nb, block).mean(1)
    rng = np.random.default_rng(seed)
    means = b[rng.integers(0, nb, (n, nb))].mean(1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]
