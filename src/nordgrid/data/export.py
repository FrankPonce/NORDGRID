"""Power BI-ready exports (roadmap T16): a small star schema as Parquet files.

    uv run nordgrid-worker export            # -> data/exports/<date>/*.parquet + README.md

Tables
  fact_price      day-ahead prices for FI and neighbours (zone, UTC and Helsinki time, value, publication basis)
  fact_system     Fingrid system series (metric, interval, value, unit)
  fact_forecast   committed forecasts with their scores (model, track, origin, target, value, actual, error)
  dim_model       registered forecasting models and configurations
  dim_source      data sources with licence and redistribution status
Licence: prices from Energy-Charts are for private/internal use only; the export inherits that restriction.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq

from .store import Store, utcnow

HEL = ZoneInfo("Europe/Helsinki")


def _ts(s: str | None):
    return None if s is None else datetime.fromisoformat(s.replace("Z", "+00:00"))


def _table(
    store: Store, sql: str, schema: list[tuple[str, pa.DataType]], convert: dict | None = None
) -> pa.Table:
    convert = convert or {}
    cols: dict[str, list] = {name: [] for name, _ in schema}
    with store.connect() as c:
        for row in c.execute(sql):
            for name, _ in schema:
                v = row[name]
                cols[name].append(convert[name](v) if name in convert and v is not None else v)
    return pa.table({name: pa.array(cols[name], type=t) for name, t in schema})


def export_all(store: Store, out_dir: Path | None = None) -> Path:
    stamp = utcnow().strftime("%Y-%m-%d")
    out = out_dir or store.data_dir / "exports" / stamp
    out.mkdir(parents=True, exist_ok=True)
    ts = pa.timestamp("s", tz="UTC")
    latest = (
        "revision = (SELECT MAX(revision) FROM observations i WHERE i.source_id=o.source_id AND i.metric=o.metric "
        "AND i.zone=o.zone AND i.interval_start_utc=o.interval_start_utc)"
    )
    prices = _table(
        store,
        f"SELECT zone, source_id, interval_start_utc, interval_end_utc, value, published_at, published_at_basis, "
        f"interval_start_utc AS local_start FROM observations o WHERE metric='da_price' AND {latest}",
        [
            ("zone", pa.string()),
            ("source_id", pa.string()),
            ("interval_start_utc", ts),
            ("interval_end_utc", ts),
            ("value", pa.float64()),
            ("published_at", ts),
            ("published_at_basis", pa.string()),
            ("local_start", pa.string()),
        ],
        {
            "interval_start_utc": _ts,
            "interval_end_utc": _ts,
            "published_at": _ts,
            "local_start": lambda s: _ts(s).astimezone(HEL).strftime("%Y-%m-%d %H:%M"),
        },
    )
    system = _table(
        store,
        f"SELECT metric, interval_start_utc, interval_end_utc, value, unit, published_at_basis FROM observations o "
        f"WHERE source_id='fingrid' AND {latest}",
        [
            ("metric", pa.string()),
            ("interval_start_utc", ts),
            ("interval_end_utc", ts),
            ("value", pa.float64()),
            ("unit", pa.string()),
            ("published_at_basis", pa.string()),
        ],
        {"interval_start_utc": _ts, "interval_end_utc": _ts},
    )
    forecasts = _table(
        store,
        "SELECT p.benchmark, p.track, p.model, p.model_version, p.origin_utc, p.target_start_utc, p.horizon_h, "
        "p.value, s.actual, s.error FROM predictions p LEFT JOIN scores s ON s.prediction_id=p.id",
        [
            ("benchmark", pa.string()),
            ("track", pa.string()),
            ("model", pa.string()),
            ("model_version", pa.string()),
            ("origin_utc", ts),
            ("target_start_utc", ts),
            ("horizon_h", pa.float64()),
            ("value", pa.float64()),
            ("actual", pa.float64()),
            ("error", pa.float64()),
        ],
        {"origin_utc": _ts, "target_start_utc": _ts},
    )
    models = _table(
        store,
        "SELECT benchmark, model, version, description, config_json FROM models",
        [
            ("benchmark", pa.string()),
            ("model", pa.string()),
            ("version", pa.string()),
            ("description", pa.string()),
            ("config_json", pa.string()),
        ],
    )
    sources = _table(
        store,
        "SELECT id, name, licence, redistribution, terms_checked_at FROM sources",
        [
            ("id", pa.string()),
            ("name", pa.string()),
            ("licence", pa.string()),
            ("redistribution", pa.string()),
            ("terms_checked_at", pa.string()),
        ],
    )
    sizes = {}
    for name, t in (
        ("fact_price", prices),
        ("fact_system", system),
        ("fact_forecast", forecasts),
        ("dim_model", models),
        ("dim_source", sources),
    ):
        pq.write_table(t, out / f"{name}.parquet", compression="zstd")
        sizes[name] = t.num_rows
    (out / "README.md").write_text(
        "# NORDGRID export\n\nLoad in Power BI: Get data -> Folder (or Parquet) -> this folder. Relationships: "
        "fact_forecast.model -> dim_model.model; fact_price.source_id -> dim_source.id.\n\n"
        + "\n".join(f"- {k}: {v:,} rows" for k, v in sizes.items())
        + "\n\nLicence: prices sourced from Energy-Charts are for private/internal use only. Fingrid data: CC BY 4.0.\n",
        encoding="utf-8",
    )
    return out
