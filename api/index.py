"""Vercel entry point for the public demo: the normal API on made-up data only (deploy/demo_data.zip).

The data is unpacked to the instance's temporary disk, so scenes and jobs vanish when the instance does. Real
sources are never contacted: no keys are configured and no worker runs.
"""

import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

data = Path(tempfile.mkdtemp(prefix="nordgrid-demo-"))
with zipfile.ZipFile(ROOT / "deploy" / "demo_data.zip") as z:
    z.extractall(data)

# set, not setdefault: this entry point must never serve anything but the demo data
os.environ.update(
    NORDGRID_SYNTHETIC_DATA="1",
    NORDGRID_DATA_DIR=str(data),
    NORDGRID_MODEL_DIR=str(data / "models"),
    NORDGRID_WEB_DIST=str(data / "no-web-build"),  # the CDN serves the web build
    NORDGRID_ENV_FILE=str(data / "no-env"),
    NORDGRID_JOBS_INLINE="1",
)

from nordgrid.api.app import app as _app  # noqa: E402


async def app(scope, receive, send):
    """Rate limits are per client address; behind Vercel that address is in a header Vercel itself sets."""
    if scope["type"] == "http":
        ip = dict(scope["headers"]).get(b"x-vercel-forwarded-for")
        if ip:
            scope = {**scope, "client": (ip.decode("latin-1").split(",")[0].strip(), 0)}
    await _app(scope, receive, send)
