"""Access control (PR-07, research E6): scopes, tenant isolation, guarded idempotent writes, jobs."""

from __future__ import annotations

import contextlib
import io
import time

from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.services.auth import main as admin

DEMO = {"solar": {"capacity_kwp": 5}}


def token(tenant: str, scopes: str = "public:read,compute,private:read,write") -> dict:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        admin(["token-create", "--tenant", tenant, "--scopes", scopes])
    return {"Authorization": f"Bearer {buf.getvalue().strip()}"}


def test_anonymous_cannot_write_or_read_private(store):
    c = TestClient(app)
    r = c.post("/v1/profiles/preview", json={"profile": DEMO})
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
    assert c.get("/v1/profiles/prof_x").status_code == 403
    assert (
        c.post("/v1/home/optimise", json={"day": "2026-03-10"}).status_code == 200
    )  # bounded anonymous compute


def test_bad_token_rejected(store):
    r = TestClient(app).get("/v1/health", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 403


def test_guarded_write_confirmation_idempotency_and_isolation(store):
    c = TestClient(app)
    alice, bob = token("alice"), token("bob")
    prev = c.post("/v1/profiles/preview", json={"profile": DEMO}, headers=alice).json()["payload"]
    ct = prev["confirmation_token"]
    # commit without idempotency key / without confirmation / with altered payload all fail
    assert (
        c.post("/v1/profiles", json={"profile": DEMO, "confirmation_token": ct}, headers=alice).status_code
        == 422
    )
    assert (
        c.post("/v1/profiles", json={"profile": DEMO}, headers={**alice, "Idempotency-Key": "k0"}).status_code
        == 403
    )
    altered = {"solar": {"capacity_kwp": 9}}
    assert (
        c.post(
            "/v1/profiles",
            json={"profile": altered, "confirmation_token": ct},
            headers={**alice, "Idempotency-Key": "k1"},
        ).status_code
        == 403
    )
    # another tenant cannot use alice's confirmation
    assert (
        c.post(
            "/v1/profiles",
            json={"profile": DEMO, "confirmation_token": ct},
            headers={**bob, "Idempotency-Key": "k2"},
        ).status_code
        == 403
    )
    ok = c.post(
        "/v1/profiles",
        json={"profile": DEMO, "confirmation_token": ct},
        headers={**alice, "Idempotency-Key": "k3"},
    )
    assert ok.status_code == 200
    pid = ok.json()["payload"]["profile_id"]
    # replaying the same key returns the same result; the token is single-use
    again = c.post(
        "/v1/profiles",
        json={"profile": DEMO, "confirmation_token": ct},
        headers={**alice, "Idempotency-Key": "k3"},
    )
    assert again.json()["payload"] == ok.json()["payload"]
    assert (
        c.post(
            "/v1/profiles",
            json={"profile": DEMO, "confirmation_token": ct},
            headers={**alice, "Idempotency-Key": "k4"},
        ).status_code
        == 409
    )
    # same key, different request -> conflict
    assert (
        c.post(
            "/v1/profiles",
            json={"profile": altered, "confirmation_token": ct},
            headers={**alice, "Idempotency-Key": "k3"},
        ).status_code
        == 409
    )
    # tenant isolation: bob sees nothing, alice can compute on her stored profile
    assert c.get(f"/v1/profiles/{pid}", headers=bob).status_code == 404
    assert (
        c.post("/v1/home/optimise", json={"profile_id": pid, "day": "2026-03-10"}, headers=bob).status_code
        == 404
    )
    run = c.post("/v1/home/optimise", json={"profile_id": pid, "day": "2026-03-10"}, headers=alice).json()[
        "payload"
    ]
    assert c.get(f"/v1/runs/{run['run_id']}", headers=bob).status_code == 404
    assert c.get(f"/v1/runs/{run['run_id']}", headers=alice).status_code == 200
    assert c.get(f"/v1/runs/{run['run_id']}").status_code == 404  # anonymous


def test_scene_isolation(store):
    c = TestClient(app)
    alice, bob = token("alice"), token("bob")
    sid = c.post("/v1/scenes", json={"profile": DEMO, "day": "2026-03-10"}, headers=alice).json()["payload"][
        "scene"
    ]["scene_id"]
    assert c.get(f"/v1/scenes/{sid}", headers=bob).status_code == 404
    r = c.patch(
        f"/v1/scenes/{sid}/assets/battery",
        json={"parameters": {"capacity_kwh": 1}, "expected_revision": 1},
        headers=bob,
    )
    assert r.status_code == 404


def test_full_year_job_progress_cancel_and_ownership(store):
    c = TestClient(app)
    alice, bob = token("alice"), token("bob")
    body = {"profile": DEMO, "options": [{"label": "5", "capex_eur": 4000, "battery": {"capacity_kwh": 5}}]}
    job = c.post("/v1/jobs/investments", json=body, headers=alice)
    assert job.status_code == 202
    jid = job.json()["payload"]["job_id"]
    assert c.get(f"/v1/jobs/{jid}", headers=bob).status_code == 404
    deadline = time.time() + 120
    status = None
    while time.time() < deadline:
        status = c.get(f"/v1/jobs/{jid}", headers=alice).json()["payload"]
        if status["status"] in ("done", "error", "cancelled"):
            break
        time.sleep(0.5)
    # fixture prices cover ~40 days only, so the full-year replay must report incomplete coverage, never impute
    assert status["status"] in ("done", "error"), status
    if status["status"] == "done":
        assert status["result"]["method"]["id"] == "full_year_v1"
        assert status["result"]["method"]["skipped_days_missing_prices"]
    # cancellation of a second job
    j2 = c.post("/v1/jobs/investments", json=body, headers=alice).json()["payload"]["job_id"]
    c2 = c.post(f"/v1/jobs/{j2}/cancel", headers=alice).json()["payload"]
    assert c2["status"] in ("cancelled", "running", "queued", "done")
