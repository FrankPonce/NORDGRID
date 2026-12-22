"""T20: make the solar forecast's 80 % range hold 80 % of the outcomes.

Written down before scoring:
* The T18 solar model and its split are unchanged; only the 10 % and 90 % edges move. Daylight hours only (sun above 0).
* Conformalised quantile regression as in T19: each side is pushed out until it misses 10 % of the calibration hours. The push is
  constant, proportional to the model's own range, or proportional to the height of the sun (sine of elevation).
* The scale is chosen on January-June 2026 alone: offsets from the even weeks are scored on the odd weeks and the reverse; the
  lowest mean pinball loss of the two edges wins.
* The winner takes its offsets from all of January-June and is scored once on July-December 2026. All three are reported.

    uv run --no-sync --extra forecast python research/t20_solar_range.py
"""

from __future__ import annotations

import json
from datetime import date

import numpy as np
import t18_forecast as t18

from nordgrid.forecast import models as M

SCALES = ("constant", "own_range", "sun_height")


def scale(kind: str, rows, p) -> np.ndarray:
    if kind == "constant":
        return np.ones(len(rows))
    if kind == "own_range":
        return np.maximum(p["q90"] - p["q10"], 1e-3)
    return np.sin(np.radians(np.array([max(r["elev"], 0.0) for r in rows])))


def offsets(y, p, s, level=0.1) -> tuple[float, float]:
    q = min(1.0, (1 - level) * (len(y) + 1) / len(y))
    return float(np.quantile((p["q10"] - y) / s, q)), float(np.quantile((y - p["q90"]) / s, q))


def widen(p, s, lo, hi) -> dict:
    a, b = np.clip(p["q10"] - lo * s, 0, None), np.clip(p["q90"] + hi * s, 0, None)
    return {"p50": p["p50"], "q10": np.minimum(a, b), "q90": np.maximum(a, b)}


def score(y, p) -> dict:
    m = M.metrics(y, p["p50"], p["q10"], p["q90"])
    return {k: round(m[k], 4) for k in ("coverage_80", "mean_width_80", "pinball_q10", "pinball_q90")} | {
        "below": round(float(np.mean(y < p["q10"])), 3),
        "above": round(float(np.mean(y > p["q90"])), 3),
    }


def pick(p, mask) -> dict:
    return {k: v[mask] for k, v in p.items()}


def main() -> None:
    rows = t18.usable(t18.build("solar", date(2026, 12, 14)), "solar")
    tr, va, te = t18.split(rows)
    cfg = json.loads((t18.OUT / "t18_solar_val.json").read_text(encoding="utf-8"))
    ch = cfg["chosen"][cfg["deploy"]]
    g = {"num_leaves": ch["num_leaves"], "min_child_samples": ch["min_child_samples"]}
    pv = t18.make("solar", cfg["deploy"], g).fit(tr, t18.y_of(tr), n_estimators=ch["best_iter"]).predict(va)
    fit = tr + va
    n_est = {k: max(50, int(v * len(fit) / len(tr))) for k, v in ch["best_iter"].items()}
    pt = t18.make("solar", cfg["deploy"], g, 0).fit(fit, t18.y_of(fit), n_estimators=n_est).predict(te)

    def day(rs):
        k = np.array([r["elev"] > 0 for r in rs])
        return [r for r, x in zip(rs, k, strict=True) if x], k

    va, kv = day(va)
    te, kt = day(te)
    pv, pt, yv, yt = pick(pv, kv), pick(pt, kt), t18.y_of(va), t18.y_of(te)
    week = np.array([date.fromisoformat(r["day"]).toordinal() // 7 % 2 for r in va])
    cv = {}
    for kind in SCALES:
        s, loss = scale(kind, va, pv), []
        for a in (0, 1):
            c, o = week == a, week != a
            m = score(yv[o], widen(pick(pv, o), s[o], *offsets(yv[c], pick(pv, c), s[c])))
            loss.append((m["pinball_q10"] + m["pinball_q90"]) / 2)
        cv[kind] = round(float(np.mean(loss)), 5)
    chosen = min(cv, key=cv.get)
    height = np.array([r["elev"] for r in te])
    out = {"task": "solar", "scope": "daylight hours", "chosen_scale": chosen, "validation_pinball": cv, "raw": score(yt, pt), "test": {}}
    out["test_period"] = [te[0]["day"], te[-1]["day"]]
    for kind in SCALES:
        lo, hi = offsets(yv, pv, scale(kind, va, pv))
        w = widen(pt, scale(kind, te, pt), lo, hi)
        bands = {f"sun_{a}_{b}": score(yt[m], pick(w, m))["coverage_80"] for a, b in ((0, 10), (10, 25), (25, 60)) if (m := (height > a) & (height <= b)).any()}
        months = {k: score(yt[m], pick(w, m))["coverage_80"] for k in sorted({r["day"][:7] for r in te}) for m in [np.array([r["day"][:7] == k for r in te])]}
        out["test"][kind] = {"offsets": [round(lo, 4), round(hi, 4)], **score(yt, w), "coverage_by_sun": bands, "coverage_by_month": months}
    (t18.OUT / "t20_solar_range.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
