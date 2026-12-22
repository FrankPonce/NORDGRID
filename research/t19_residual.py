"""T19 / research E3: do recurrent networks improve the day-ahead demand forecast, and can its ranges be trusted?

Written down before scoring:
* Task: T18 demand (same rows, same point-in-time features, same chronological split; see t18_forecast.py).
* Models learn the error of Fingrid's own forecast (residual on `tso`), as the deployed LightGBM does.
* GRU and CfC (closed-form continuous-time network, Hasani et al. 2022, doi:10.1038/s42256-022-00556-7; own
  implementation of the cell equations) see the same standardised features, one delivery day per sequence, share the
  input encoder and output layer, and have parameter counts matched within 5 %.
* Tuning budget: 2 sizes x 2 learning rates each, one seed, on validation (2026-01..06). Then 3 seeds with the
  chosen setting, refitted on train + validation for the chosen number of epochs, scored once on 2026-07-01..12-14.
* Primary metric: MAE in MW; difference to the deployed LightGBM with a paired 7-day block bootstrap.
* Promotion rule: replace LightGBM only if the 95 % interval of the MAE difference lies below zero.
* The locked test was already read once for T18. That can only favour LightGBM's choice of family, not these models.
* Ranges: conformalised quantile regression (Romano et al. 2019). Offsets for the 10 % and 90 % quantiles come from
  (a) validation only, (b) the previous 56 delivery days whose outcome was known at the origin. Target 80 %.

    uv run --no-sync --extra forecast --with torch python research/t19_residual.py
"""

from __future__ import annotations

import importlib.util
import json
import time
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import torch
from torch import nn

from nordgrid.forecast import features as F
from nordgrid.forecast import models as M

spec = importlib.util.spec_from_file_location("t18", Path(__file__).with_name("t18_forecast.py"))
t18 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t18)

LAST = date(2026, 12, 14)
SEEDS = (0, 1, 2)
GRID = [(h, lr) for h in (24, 48) for lr in (1e-3, 3e-3)]
MAX_EPOCHS, PATIENCE, BATCH = 150, 20, 32
Q = torch.tensor([0.1, 0.5, 0.9])
COLS = F.DEMAND_FEATURES + ["tso"]
torch.set_num_threads(4)


class CfCCell(nn.Module):
    """h' = f1 * (1 - s) + f2 * s with s = sigmoid(a * dt + b): a gate that is explicit in elapsed time."""

    def __init__(self, n_in: int, hidden: int, back: int):
        super().__init__()
        self.back = nn.Sequential(nn.Linear(n_in + hidden, back), nn.SiLU())
        self.f1, self.f2, self.a, self.b = (nn.Linear(back, hidden) for _ in range(4))

    def forward(self, x, h, dt):
        z = self.back(torch.cat([x, h], -1))
        s = torch.sigmoid(self.a(z) * dt + self.b(z))
        return torch.tanh(self.f1(z)) * (1 - s) + torch.tanh(self.f2(z)) * s


class Net(nn.Module):
    def __init__(self, kind: str, n_in: int, hidden: int, back: int = 0):
        super().__init__()
        self.kind, self.hidden = kind, hidden
        self.enc = nn.Sequential(nn.Linear(n_in, 32), nn.SiLU())
        self.cell = nn.GRUCell(32, hidden) if kind == "gru" else CfCCell(32, hidden, back)
        self.out = nn.Linear(hidden, 3)

    def forward(self, x):
        h = x.new_zeros(x.shape[0], self.hidden)
        e, ys = self.enc(x), []
        for t in range(x.shape[1]):
            h = self.cell(e[:, t], h) if self.kind == "gru" else self.cell(e[:, t], h, 1.0)
            ys.append(self.out(h))
        return torch.stack(ys, 1)


def n_params(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters())


def build(kind: str, n_in: int, hidden: int) -> Net:
    if kind == "gru":
        return Net("gru", n_in, hidden)
    target = n_params(Net("gru", n_in, hidden))
    back = min(range(4, 200), key=lambda b: abs(n_params(Net("cfc", n_in, hidden, b)) - target))
    return Net("cfc", n_in, hidden, back)


class Data:
    """Days as padded sequences; scaling and filling fitted on the rows given at construction only."""

    def __init__(self, fit_rows):
        x = M.matrix(fit_rows, COLS)
        self.fill = np.nanmedian(x, 0)
        x = np.where(np.isnan(x), self.fill, x)
        self.mu, self.sd = x.mean(0), x.std(0) + 1e-9
        r = np.array([r["y"] - r["tso"] for r in fit_rows])
        self.ry = float(np.std(r))

    def seq(self, rows):
        days: dict[str, list[int]] = {}
        for i, r in enumerate(rows):
            days.setdefault(r["day"], []).append(i)
        L = max(len(v) for v in days.values())
        x = M.matrix(rows, COLS)
        x = (np.where(np.isnan(x), self.fill, x) - self.mu) / self.sd
        X = np.zeros((len(days), L, x.shape[1] + 2), np.float32)
        Y, W = np.zeros((len(days), L), np.float32), np.zeros((len(days), L), np.float32)
        where = np.zeros((len(rows), 2), int)
        for k, idx in enumerate(days.values()):
            for t, i in enumerate(idx):
                ang = 2 * np.pi * rows[i]["hour"] / 24
                X[k, t] = [*x[i], np.sin(ang), np.cos(ang)]
                Y[k, t] = (rows[i]["y"] - rows[i]["tso"]) / self.ry
                W[k, t] = 1
                where[i] = k, t
        return torch.tensor(X), torch.tensor(Y), torch.tensor(W), where


def loss_fn(p, y, w):
    d = y.unsqueeze(-1) - p
    return (torch.maximum(Q * d, (Q - 1) * d).sum(-1) * w).sum() / w.sum()


def train(kind, hidden, lr, fit_rows, val_rows=None, epochs=None, seed=0):
    torch.manual_seed(seed)
    data = Data(fit_rows)
    X, Y, W, _ = data.seq(fit_rows)
    net = build(kind, X.shape[-1], hidden)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-3)
    best = (np.inf, 0)
    rng = np.random.default_rng(seed)
    if val_rows:
        Xv, Yv, Wv, _ = data.seq(val_rows)
    for ep in range(1, (epochs or MAX_EPOCHS) + 1):
        net.train()
        order = rng.permutation(len(X))
        for a in range(0, len(order), BATCH):
            b = order[a : a + BATCH]
            opt.zero_grad()
            loss_fn(net(X[b]), Y[b], W[b]).backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
        if val_rows:
            net.eval()
            with torch.no_grad():
                mae = float(((net(Xv)[..., 1] - Yv).abs() * Wv).sum() / Wv.sum()) * data.ry
            if mae < best[0]:
                best = (mae, ep)
            elif ep - best[1] >= PATIENCE:
                break
    return net, data, best


def predict(net, data, rows) -> dict:
    X, _, _, where = data.seq(rows)
    net.eval()
    with torch.no_grad():
        p = net(X).numpy()[where[:, 0], where[:, 1]] * data.ry + np.array([[r["tso"]] for r in rows])
    p = np.sort(p, 1)
    return {"q10": p[:, 0], "p50": p[:, 1], "q90": p[:, 2]}


# ---------------------------------------------------------------- calibration
def offsets(y, p, level=0.1) -> tuple[float, float]:
    """How far to push each quantile outwards so that each side misses `level` of the calibration rows."""
    n = len(y)
    q = min(1.0, (1 - level) * (n + 1) / n)
    return float(np.quantile(p["q10"] - y, q)), float(np.quantile(y - p["q90"], q))


def widen(p, lo, hi):
    a, b = p["q10"] - lo, p["q90"] + hi
    return {"p50": p["p50"], "q10": np.minimum(a, b), "q90": np.maximum(a, b)}


def rolling(rows, y, p, days=56):
    """Offsets for each delivery day from the last `days` days whose outcome was known at the origin (D-2 back)."""
    d = np.array([date.fromisoformat(r["day"]).toordinal() for r in rows])
    out = {k: v.copy() for k, v in p.items()}
    for day in np.unique(d):
        past = (d <= day - 2) & (d >= day - 1 - days)
        if past.sum() < 24 * 21:
            out["q10"][d == day] = out["q90"][d == day] = np.nan
            continue
        lo, hi = offsets(y[past], {k: v[past] for k, v in p.items()})
        w = widen({k: v[d == day] for k, v in p.items()}, lo, hi)
        out["q10"][d == day], out["q90"][d == day] = w["q10"], w["q90"]
    return out


def main():
    t0 = time.time()
    rows = t18.usable(t18.build("demand", LAST), "demand")
    tr, va, te = t18.split(rows)
    ytr, yva, yte = t18.y_of(tr), t18.y_of(va), t18.y_of(te)
    res = {"task": "demand", "started": datetime.now(UTC).isoformat(), "models": {}, "test_period": [te[0]["day"], te[-1]["day"]]}
    val_pred, test_pred, seeds = {}, {}, {}

    cfg = json.loads((t18.OUT / "t18_demand_val.json").read_text())
    dep = cfg["deploy"]
    ch = cfg["chosen"][dep]
    g = {"num_leaves": ch["num_leaves"], "min_child_samples": ch["min_child_samples"]}
    val_pred["lightgbm"] = t18.make("demand", dep, g).fit(tr, ytr, n_estimators=ch["best_iter"]).predict(va)
    scale = len(tr + va) / len(tr)
    n_est = {k: max(50, int(v * scale)) for k, v in ch["best_iter"].items()}
    runs = [t18.make("demand", dep, g, s).fit(tr + va, np.r_[ytr, yva], n_estimators=n_est).predict(te) for s in SEEDS]
    test_pred["lightgbm"] = {k: np.mean([r[k] for r in runs], 0) for k in runs[0]}
    seeds["lightgbm"] = [M.metrics(yte, r["p50"])["mae"] for r in runs]
    print("lightgbm", round(time.time() - t0), "s", flush=True)

    for kind in ("gru", "cfc"):
        tried, t1 = [], time.time()
        for h, lr in GRID:
            _, _, (mae, ep) = train(kind, h, lr, tr, va)
            tried.append({"hidden": h, "lr": lr, "val_mae": round(mae, 2), "epoch": ep})
        c = min(tried, key=lambda x: x["val_mae"])
        net, data, _ = train(kind, c["hidden"], c["lr"], tr, epochs=c["epoch"])
        val_pred[kind] = predict(net, data, va)
        fits, t2 = [], time.time()
        for s in SEEDS:
            net, data, _ = train(kind, c["hidden"], c["lr"], tr + va, epochs=c["epoch"], seed=s)
            fits.append(predict(net, data, te))
        test_pred[kind] = {k: np.mean([f[k] for f in fits], 0) for k in fits[0]}
        seeds[kind] = [M.metrics(yte, f["p50"])["mae"] for f in fits]
        t3 = time.time()
        for _ in range(20):
            predict(net, data, te[:24])
        res["models"][kind] = {
            "tuning": tried,
            "chosen": c,
            "parameters": n_params(net),
            "tune_seconds": round(t2 - t1, 1),
            "fit_seconds_per_seed": round((t3 - t2) / len(SEEDS), 1),
            "predict_ms_per_day": round((time.time() - t3) / 20 * 1000, 2),
        }
        print(kind, c, round(time.time() - t1), "s", flush=True)
    test_pred["gru+cfc+lightgbm"] = {k: np.mean([test_pred[m][k] for m in ("lightgbm", "gru", "cfc")], 0) for k in ("p50", "q10", "q90")}
    test_pred["fingrid_tso"] = {"p50": np.array([r["tso"] for r in te])}
    res["test"] = t18.evaluate(te, test_pred, "demand", "lightgbm")
    res["seed_mae"] = {k: [round(x, 1) for x in v] for k, v in seeds.items()}
    res["val_mae"] = {k: round(M.metrics(yva, p["p50"])["mae"], 1) for k, p in val_pred.items()}
    res["promoted"] = [k for k in ("gru", "cfc") if res["test"][k]["ci95_vs_lightgbm"][1] < 0]

    res["calibration"] = {}
    for k in ("lightgbm", "gru", "cfc"):
        lo, hi = offsets(yva, val_pred[k])
        allp = {q: np.r_[val_pred[k][q], test_pred[k][q]] for q in ("p50", "q10", "q90")}
        roll = {q: v[len(va) :] for q, v in rolling(va + te, np.r_[yva, yte], allp).items()}
        res["calibration"][k] = {
            "offsets_mw": [round(lo, 1), round(hi, 1)],
            **{
                n: {m: round(M.metrics(yte, p["p50"], p["q10"], p["q90"])[m], 3) for m in ("coverage_80", "mean_width_80", "pinball_q10", "pinball_q90")}
                for n, p in (("raw", test_pred[k]), ("validation", widen(test_pred[k], lo, hi)), ("rolling_56d", roll))
            },
        }
    res["seconds"] = round(time.time() - t0)
    (t18.OUT / "t19_demand.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("seed_mae", "val_mae", "promoted", "calibration", "seconds")}, indent=1))
    print({k: (round(v["mae"], 1), v.get("ci95_vs_lightgbm")) for k, v in res["test"].items()})


if __name__ == "__main__":
    main()
