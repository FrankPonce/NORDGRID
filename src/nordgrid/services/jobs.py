"""Long-running computations (TDD §05: long jobs return job_id; poll/cancel).

In-process worker pool: jobs survive only as long as the API process, and their state is persisted in the `jobs`
table so a restart reports them as `interrupted` instead of silently forgetting them. Durable background delivery
(alerts) belongs to the separate worker, not here.
"""

from __future__ import annotations

import contextvars
import json
import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from ..data.store import iso, utcnow
from . import home
from .common import NordgridError, _store_override, envelope, get_store, new_id

MAX_WORKERS = 2
MAX_ACTIVE_PER_OWNER = 2  # TDD §07 suggested limit

_pool = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="nordgrid-job")
_lock = threading.Lock()
_progress: dict[str, float] = {}
_cancel: set[str] = set()


def _update(job_id: str, **fields) -> None:
    sets = ", ".join(f"{k}=?" for k in fields)
    with get_store().connect() as c:
        c.execute(
            f"UPDATE jobs SET {sets}, updated_at=? WHERE job_id=?", (*fields.values(), iso(utcnow()), job_id)
        )


def _row(job_id: str) -> dict:
    with get_store().connect() as c:
        r = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not r:
        raise NordgridError("NOT_FOUND", f"Job {job_id} not found")
    return dict(r)


def _owner_of(row: dict) -> str:
    return json.loads(row["request_json"]).get("_owner", "")


def recover_interrupted() -> int:
    """Mark jobs left running by a previous process as interrupted (called at API start-up)."""
    with get_store().connect() as c:
        cur = c.execute(
            "UPDATE jobs SET status='interrupted', error='API restarted before completion', updated_at=? "
            "WHERE status IN ('queued', 'running')",
            (iso(utcnow()),),
        )
        return cur.rowcount


def submit_investment(owner: str, request: dict) -> dict:
    """Queue an investment comparison. Validation errors surface immediately, not inside the job."""
    home._validate(request.get("profile") or {})
    if not 1 <= len(request.get("options") or []) <= home.MAX_INVEST_OPTIONS:
        raise NordgridError("INVALID_INPUT", f"Provide 1..{home.MAX_INVEST_OPTIONS} options")
    with _lock, get_store().connect() as c:
        active = [
            r
            for r in c.execute(
                "SELECT request_json FROM jobs WHERE status IN ('queued','running')"
            ).fetchall()
            if json.loads(r["request_json"]).get("_owner") == owner
        ]
        if len(active) >= MAX_ACTIVE_PER_OWNER:
            raise NordgridError(
                "RATE_LIMIT",
                f"At most {MAX_ACTIVE_PER_OWNER} active jobs per client",
                hint="Wait for a running job to finish or cancel one.",
            )
        job_id = new_id("job")
        now = iso(utcnow())
        c.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?)",
            (
                job_id,
                "investment_full_year",
                "queued",
                json.dumps({**request, "_owner": owner}),
                None,
                None,
                now,
                now,
            ),
        )
    _progress[job_id] = 0.0
    # run inside a copy of the submitter's context so results are owned by the same principal
    ctx = contextvars.copy_context()
    ctx.run(_store_override.set, get_store())  # the job keeps using the store it was submitted against
    done = _pool.submit(ctx.run, _run, job_id, request)
    if os.environ.get("NORDGRID_JOBS_INLINE") == "1":  # serverless: work after the response may be frozen
        done.result()
    return get(job_id, owner)


def _run(job_id: str, request: dict) -> None:
    if job_id in _cancel:
        _update(job_id, status="cancelled")
        return
    _update(job_id, status="running")
    progress: Callable[[float], None] = lambda f: _progress.__setitem__(job_id, f)  # noqa: E731
    try:
        res = home.compare_investments(
            request.get("profile") or {},
            request["options"],
            request.get("lifetime_years", 15),
            request.get("discount_rate", 0.04),
            request.get("annual_savings_degradation", 0.02),
            request.get("price_escalation", 0.0),
            request.get("balancing_share", home.BALANCING_SHARE),
            progress=progress,
            cancelled=lambda: job_id in _cancel,
        )
        _progress[job_id] = 1.0
        _update(job_id, status="done", result_run_id=res["payload"]["run_id"])
    except home.JobCancelled:
        _update(job_id, status="cancelled")
    except NordgridError as e:
        _update(job_id, status="error", error=json.dumps({"code": e.code, "message": e.message}))
    except Exception as e:  # noqa: BLE001 - a job must never take the pool down
        _update(job_id, status="error", error=json.dumps({"code": "UNAVAILABLE", "message": str(e)[:500]}))


def get(job_id: str, owner: str) -> dict:
    row = _row(job_id)
    if _owner_of(row) != owner:  # do not reveal other clients' jobs
        raise NordgridError("NOT_FOUND", f"Job {job_id} not found")
    payload = {
        "job_id": job_id,
        "kind": row["kind"],
        "status": row["status"],
        "progress": round(_progress.get(job_id, 1.0 if row["status"] == "done" else 0.0), 3),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "result_run_id": row["result_run_id"],
        "error": json.loads(row["error"]) if row["error"] and row["error"].startswith("{") else row["error"],
    }
    if row["status"] == "done" and row["result_run_id"]:
        payload["result"] = home.get_run(row["result_run_id"])
    return envelope(
        payload, data_status="synthetic_load+published_prices" if row["status"] == "done" else None
    )


def cancel_all() -> None:
    """Request cancellation of every job in this process (tests, shutdown)."""
    with get_store().connect() as c:
        _cancel.update(
            r[0] for r in c.execute("SELECT job_id FROM jobs WHERE status IN ('queued','running')")
        )


def cancel(job_id: str, owner: str) -> dict:
    row = _row(job_id)
    if _owner_of(row) != owner:
        raise NordgridError("NOT_FOUND", f"Job {job_id} not found")
    if row["status"] in ("queued", "running"):
        _cancel.add(job_id)
        if row["status"] == "queued":
            _update(job_id, status="cancelled")
    return get(job_id, owner)
