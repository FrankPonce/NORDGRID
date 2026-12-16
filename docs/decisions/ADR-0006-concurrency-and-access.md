# ADR-0006 — Single-threaded HiGHS, background jobs, and access control

Status: accepted (2026-12-16) · Requirements: PR-03, PR-07, TDD §05, §07

## HiGHS runs single-threaded (root cause of the API stall)
On first use, HiGHS (via `scipy.optimize.milp`) starts a process-wide pool of native worker threads (measured: +9 OS
threads). With that pool alive, Python thread creation on Windows intermittently never returned
(`threading.Thread.start` waiting forever on `_started`), observed as the API freezing (even `/health`) and as the test
suite hanging in roughly every second run. The solver now calls `highspy` directly with `threads=1`, which creates no
pool. After the change: 8/8 consecutive full test runs passed (previously ~1 in 2 hung), and a 96-interval solve takes
~0.06 s (was ~0.12 s). The model and matrix are unchanged; all solver fixtures pass. We cannot prove this was the cause
of the single production stall, but it is the only mechanism we reproduced that freezes the whole process.
Also: API logs go to a rotating file (`data/logs/api.log`) instead of a stdout pipe, and `pytest-timeout` dumps thread
stacks if any test exceeds 60 s.

## Background jobs
Full-year investment replay (`full_year_v1`: last 365 complete days, charge carried overnight, savings summed, no
scaling) runs as a job: `POST /v1/jobs/investments` -> `GET /v1/jobs/{id}` (status, progress) -> `POST .../cancel`.
In-process pool of 2 workers, max 2 active jobs per tenant; state persisted in `jobs`; jobs interrupted by a restart
are marked `interrupted`. A job runs in a copy of the submitter's context (principal + store), so results stay owned by
the submitter.

## Access control
* Anonymous: `public:read` + rate-limited `compute`; objects owned by `anon:<client>`.
* Bearer tokens (hash-only storage, `nordgrid-admin token-create --tenant T --scopes ...`): tenant + scopes
  (`public:read`, `compute`, `private:read`, `write`); 4x compute quota.
* Every lookup of runs, scenes, CSV series, profiles and jobs checks the owner; foreign objects are `NOT_FOUND`.
* Persistent writes (saved profiles): preview -> HMAC confirmation bound to tenant + action + exact payload hash +
  10-minute expiry; commit requires that single-use token and an `Idempotency-Key` (replay returns the original
  response; same key with a different payload is `CONFLICT`). Writes are recorded in `audit`.
* MCP stdio runs as the trusted `local` principal. Remote Streamable HTTP must stay on localhost until OAuth-compatible
  auth exists. No hardware-control capability exists at any scope.
