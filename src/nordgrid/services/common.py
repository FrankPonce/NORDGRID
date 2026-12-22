"""Canonical response envelope and typed errors shared by REST, MCP and the UI (TDD §05)."""

from __future__ import annotations

import contextvars
import os
import threading
import uuid
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from .. import SOLVER_VERSION, __version__
from ..data.store import ROOT, Store, iso, utcnow

SCHEMA_VERSION = "1.0"
ERROR_CODES = (
    "INVALID_INPUT",
    "STALE_DATA",
    "INFEASIBLE",
    "FORBIDDEN",
    "CONFLICT",
    "RATE_LIMIT",
    "UNAVAILABLE",
    "NOT_FOUND",
)

_store: Store | None = None
# The calling principal for this request/tool call. Unset = trusted local caller (CLI, worker, tests, MCP stdio).
current_principal: contextvars.ContextVar = contextvars.ContextVar("nordgrid_principal", default=None)


def owner() -> str:
    p = current_principal.get()
    return p.tenant if p is not None else "local"


def can_see(row_owner: str | None) -> bool:
    """Owner check for every object lookup. Legacy rows without an owner are visible only to the local principal."""
    return (row_owner or "local") == owner()


_store_override: contextvars.ContextVar = contextvars.ContextVar("nordgrid_store", default=None)


def get_store() -> Store:
    """The active store. Background jobs pin the store they were submitted against (see jobs.py)."""
    pinned = _store_override.get()
    if pinned is not None:
        return pinned
    if demo_chosen():
        return _demo_store()
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                _store = _open_store()
    return _store


def _open_store() -> Store:
    """The archive in data/, or with NORDGRID_LIVE_DATA=1 a store that fetches real data on demand."""
    if os.environ.get("NORDGRID_LIVE_DATA") != "1":
        return Store()
    from ..data import live

    d = _live_dir()
    d.mkdir(parents=True, exist_ok=True)
    if MODELS_ZIP.exists() and not (d / "models").exists():
        with zipfile.ZipFile(MODELS_ZIP) as z:
            z.extractall(d)
    return live.LiveStore(d, ROOT / "deploy" / "grid_history.npz")


def _live_dir() -> Path:
    from ..data.store import DEFAULT_DATA_DIR

    return DEFAULT_DATA_DIR / "live"


# The made-up demonstration data, chosen per request with ?data=demo. Never the default where real data exists.
_demo: contextvars.ContextVar = contextvars.ContextVar("nordgrid_demo", default=False)
_store_lock = threading.Lock()
MODELS_ZIP = ROOT / "deploy" / "models.zip"
DEMO_ZIP = Path(os.environ.get("NORDGRID_DEMO_ZIP", ROOT / "deploy" / "demo_data.zip"))


def choose_demo(on: bool) -> None:
    _demo.set(bool(on) and demo_available())


def demo_available() -> bool:
    """True where a reader can switch between real and demonstration data. A test server has only made-up data."""
    return DEMO_ZIP.exists() and os.environ.get("NORDGRID_SYNTHETIC_DATA") != "1"


def demo_chosen() -> bool:
    return _demo.get()


def _demo_dir() -> Path:
    from ..data.store import DEFAULT_DATA_DIR

    return DEFAULT_DATA_DIR / "demo"


@lru_cache(maxsize=1)
def _open_demo() -> Store:
    d = _demo_dir()
    d.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DEMO_ZIP) as z:
        z.extractall(d)
    return Store(d)


def _demo_store() -> Store:
    with _store_lock:
        return _open_demo()


def model_dir() -> Path:
    if demo_chosen():
        _demo_store()
        return _demo_dir() / "models"
    own = _live_dir() / "models"
    if os.environ.get("NORDGRID_LIVE_DATA") == "1" and own.exists():
        return own
    return Path(os.environ.get("NORDGRID_MODEL_DIR", ROOT / "data" / "models"))


def set_store(store: Store) -> None:
    global _store
    _store = store


class NordgridError(Exception):
    http_status = {
        "INVALID_INPUT": 422,
        "STALE_DATA": 409,
        "INFEASIBLE": 422,
        "FORBIDDEN": 403,
        "CONFLICT": 409,
        "RATE_LIMIT": 429,
        "UNAVAILABLE": 503,
        "NOT_FOUND": 404,
    }

    def __init__(self, code: str, message: str, details: dict | None = None, hint: str | None = None):
        assert code in ERROR_CODES, code
        super().__init__(message)
        self.code, self.message, self.details, self.hint = code, message, details or {}, hint

    def as_envelope(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "request_id": new_id("req"),
            "status": "error",
            "generated_at": iso(utcnow()),
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
                "next_step": self.hint,
            },
        }


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def source_refs(store: Store, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    with store.connect() as c:
        rows = c.execute(f"SELECT * FROM sources WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
    return [dict(r) for r in rows]


def synthetic_server() -> bool:
    """True for made-up data: the demonstration was chosen, or this is a test server. Declared, because the made-up rows
    imitate the real sources (same ids), so the rows themselves cannot tell."""
    return demo_chosen() or os.environ.get("NORDGRID_SYNTHETIC_DATA") == "1"


SYNTHETIC_SOURCE = {
    "id": "synthetic",
    "name": "NORDGRID synthetic demo data",
    "licence": "generated by this project",
    "redistribution": "allowed",
}


def envelope(
    payload: dict[str, Any],
    *,
    as_of: str | None = None,
    units: dict[str, str] | None = None,
    sources: list[dict] | None = None,
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
    freshness: dict | None = None,
    data_status: str | None = None,
) -> dict:
    srcs = sources or []
    warns = list(warnings or [])
    if synthetic_server():  # never credit a real provider with made-up numbers
        srcs = [SYNTHETIC_SOURCE] if srcs else []
        warns.insert(0, "Demo data: prices, flows and grid series are made up. Nothing here is market data.")
        data_status = data_status and data_status.replace("published", "synthetic")
    if any(s.get("redistribution") == "internal_only" for s in srcs):
        warns.append(
            "Price data source is licensed for private/internal use only; not cleared for public redistribution."
        )
    shown = [f"{s['name']} ({s['url']})" for s in srcs if s.get("redistribution") == "display"]
    if shown:
        warns.append(
            f"Prices from {', '.join(shown)}: shown here with their permission. For bulk data ask them, not NORDGRID."
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "request_id": new_id("req"),
        "status": "ok",
        "generated_at": iso(utcnow()),
        "as_of": as_of or iso(utcnow()),
        "timezone": "Europe/Helsinki",
        "units": units or {},
        "sources": srcs,
        "assumptions": assumptions or [],
        "warnings": warns,
        "model_version": {"nordgrid": __version__, "solver": SOLVER_VERSION},
        "freshness": freshness or {},
        "data_status": data_status,
        "payload": payload,
    }
