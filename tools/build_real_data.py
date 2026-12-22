"""Build what the public site ships besides code: Fingrid history (deploy/grid_history.npz) and the trained forecasters.

uv run python tools/build_real_data.py            # from the archive in data/ (nordgrid-worker keeps it current)

Only Fingrid Open Data and Open-Meteo forecasts (both CC BY 4.0) go in. Electricity prices are never written to a file here (reserve prices are Fingrid Open Data): the site fetches them itself.
"""

import io
import json
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def weather(store, t0: datetime, t1: datetime) -> np.ndarray:
    """Open-Meteo forecasts made two days ahead (CC BY 4.0): place x variable x hour, up to the last whole day held."""
    from nordgrid.data.forecast_inputs import FC_POINTS, FC_VARS
    from nordgrid.data.store import iso, parse_iso

    a = np.full((len(FC_POINTS), len(FC_VARS), int((t1 - t0).total_seconds() // 3600)), np.nan, "float32")
    at = {p: i for i, p in enumerate(FC_POINTS)}, {v: i for i, v in enumerate(FC_VARS)}
    with store.connect() as c:
        for p, v, t, x in c.execute(
            "SELECT location, variable, target_start_utc, value FROM forecast_vintages WHERE source_id='open_meteo' "
            "AND model='previous_day2' AND target_start_utc>=? AND target_start_utc<?", (iso(t0), iso(t1))
        ):
            if p in at[0] and v in at[1] and x is not None:
                a[at[0][p], at[1][v], int((parse_iso(t) - t0).total_seconds() // 3600)] = x
    held = np.nonzero(np.isfinite(a).all(axis=(0, 1)))[0].max() + 1
    print(f"weather forecasts: {np.isfinite(a[:, :, :held]).mean():.1%} up to {iso(t0 + timedelta(hours=int(held)))}")
    return a[:, :, : held // 24 * 24]


def main() -> None:
    from nordgrid.data.live import BUNDLED, RESERVE
    from nordgrid.data.store import Store, iso, parse_iso
    from nordgrid.domain.fi_market import hourly

    store = Store()
    t0 = datetime(2025, 1, 1, tzinfo=UTC)
    last = parse_iso(store.coverage("nuclear_generation_mw", "FI")["last_interval_end_utc"])
    t1 = last.replace(hour=0, minute=0, second=0, microsecond=0)  # whole UTC days only
    out = {"t0": np.array(iso(t0))}
    for m in BUNDLED:
        out[m] = hourly(store, m, "FI", t0, t1, "fingrid").round(2 if m in RESERVE else 1).astype("float32")
        print(f"{m:32s} {np.isfinite(out[m]).mean():6.1%} of hours")
    assert not any("price" in k for k in out)  # day-ahead prices have other owners
    out["weather"] = weather(store, t0, t1)
    path = ROOT / "deploy" / "grid_history.npz"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_LZMA) as z:
        for k, v in out.items():
            b = io.BytesIO()
            np.save(b, v)
            z.writestr(f"{k}.npy", b.getvalue())
    models = ROOT / "deploy" / "models.zip"
    with zipfile.ZipFile(models, "w", zipfile.ZIP_LZMA) as z:
        for f in sorted((ROOT / "data" / "models").rglob("*")):
            if f.is_file() and f.parent.name in ("t18_demand", "t18_solar"):
                if f.name == "card.json":
                    json.loads(f.read_text(encoding="utf-8"))
                z.write(f, f"models/{f.parent.name}/{f.name}")
    print(f"{iso(t0)} to {iso(t1 - timedelta(hours=1))}: {path.stat().st_size / 1e6:.2f} MB, models {models.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    sys.exit(main())
