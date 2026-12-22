"""Vercel entry point for the public site: the normal API on real data, with the made-up demo as a choice (?data=demo).

Grid history ships with the function (deploy/grid_history.npz, Fingrid, CC BY 4.0). Prices and newer grid data are
fetched on demand by nordgrid.data.live and kept on the instance's temporary disk, so scenes and jobs vanish when the
instance does. FINGRID_API_KEY is optional: without it the grid data ends where the shipped history ends.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

data = Path(tempfile.mkdtemp(prefix="nordgrid-"))

# set, not setdefault: this entry point must never read an archive or a key file
os.environ.update(
    NORDGRID_LIVE_DATA="1",
    NORDGRID_DATA_DIR=str(data),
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
