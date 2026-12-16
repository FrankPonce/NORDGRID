"""Canonical response envelope and typed errors shared by REST, MCP and the UI (TDD §05)."""

from __future__ import annotations

import contextvars
import uuid
from typing import Any

from .. import SOLVER_VERSION, __version__
from ..data.store import Store, iso, utcnow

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
    global _store
    if _store is None:
        _store = Store()
    return _store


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
    if any(s.get("redistribution") == "internal_only" for s in srcs):
        warns.append(
            "Price data source is licensed for private/internal use only; not cleared for public redistribution."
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
