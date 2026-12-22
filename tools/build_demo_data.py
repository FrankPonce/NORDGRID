"""Build deploy/demo_data.zip: the made-up data set the public demo runs on. No network, no real prices.

uv run --extra forecast python tools/build_demo_data.py
"""

import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "deploy" / "demo_data.zip"


def main() -> None:
    os.environ["NORDGRID_SYNTHETIC_DATA"] = "1"
    scratch = OUT.parents[1] / "data" / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, ignore_cleanup_errors=True) as d:
        tmp = Path(d)
        os.environ["NORDGRID_DATA_DIR"] = d
        from nordgrid.devtools.e2e_server import seed_demo

        seed_demo(tmp)
        if not (tmp / "models" / "t18_demand" / "card.json").exists():
            raise SystemExit("lightgbm is needed to train the demo model: uv sync --extra forecast")
        c = sqlite3.connect(tmp / "nordgrid.sqlite")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("VACUUM")
        c.close()
        OUT.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(OUT, "w", zipfile.ZIP_LZMA) as z:
            z.write(tmp / "nordgrid.sqlite", "nordgrid.sqlite")
            for f in sorted((tmp / "models").rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(tmp).as_posix())
    print(f"{OUT} {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
