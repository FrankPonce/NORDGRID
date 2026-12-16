"""NORDGRID core package."""

import os
from pathlib import Path

__version__ = "0.1.0"
SOLVER_VERSION = "battery-milp-1.0"


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from the repo's git-ignored .env without overriding real environment variables."""
    path = Path(os.environ.get("NORDGRID_ENV_FILE", Path(__file__).resolve().parents[2] / ".env"))
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()
