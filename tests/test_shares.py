"""T15 / PR-10: scene highlight, compare and share links (redaction, expiry, revocation, isolation, licences)."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta

from fastapi.testclient import TestClient
from test_access import token
from test_services import _mcp_json

from nordgrid.api.app import app
from nordgrid.services import shares

DAY = "2026-03-10"
PRIVATE = {"synthetic": False, "label": "Our house", "consumption": {"annual_kwh": 7321}}
# exact JSON keys / values that would reveal consumption, behaviour, location or the household itself
SECRET_KEYS = (
    '"load_kw"',
    '"import_kw"',
    '"export_kw"',
    '"pv_used_kw"',
    '"charge_kw"',
    '"discharge_kw"',
    '"soc_end_kwh"',
    '"annual_kwh"',
    '"latitude"',
    '"longitude"',
    '"cost_eur"',
    '"savings_eur"',
    "Our house",
    "7321",
)


def _scene(c, hdr, profile=None):
    r = c.post("/v1/scenes", json={"profile": profile or {}, "day": DAY, "run": True}, headers=hdr)
    assert r.status_code == 200, r.text
    return r.json()["payload"]["scene"]["scene_id"]


def _share(c, hdr, sid, key, **body):
    prev = c.post(f"/v1/scenes/{sid}/share/preview", json=body, headers=hdr)
    assert prev.status_code == 200, prev.text
    ct = prev.json()["payload"]["confirmation_token"]
    r = c.post(
        f"/v1/scenes/{sid}/share",
        json={**body, "confirmation_token": ct},
        headers={**hdr, "Idempotency-Key": key},
    )
    assert r.status_code == 200, r.text
    return prev.json()["payload"], r.json()["payload"]


def test_private_share_is_redacted_snapshot_and_matches_preview(store):
    c, alice = TestClient(app), token("alice")
    sid = _scene(c, alice, PRIVATE)
    prev, made = _share(c, alice, sid, "s1")
    assert prev["redacted"] and made["redacted"]
    got = c.get(made["api_path"])  # public: no Authorization header
    assert got.status_code == 200
    shared = got.json()["payload"]["shared"]
    assert shared == prev["would_publish"]  # what was previewed is exactly what is published
    text = json.dumps(shared)
    for k in SECRET_KEYS:
        assert k not in text, f"redacted share leaks {k}"
    assert (
        shared["equipment"]["battery"]["capacity_kwh"] > 0 and shared["savings_pct_of_baseline"] is not None
    )
    assert (
        shared["prices_eur_mwh"] and len(shared["prices_eur_mwh"]) == 96
    )  # synthetic fixture prices may be shared
    # a later edit to the scene does not change the published snapshot
    c.post(
        f"/v1/scenes/{sid}/highlight", json={"asset_ids": ["battery"], "note": "after sharing"}, headers=alice
    )
    assert c.get(made["api_path"]).json()["payload"]["shared"] == shared


def test_synthetic_house_shares_detail_and_private_needs_consent(store):
    c, alice = TestClient(app), token("alice")
    _, demo = _share(c, alice, _scene(c, alice), "s2")
    assert not demo["redacted"]
    assert "intervals" in c.get(demo["api_path"]).json()["payload"]["shared"]["detail"]
    sid = _scene(c, alice, PRIVATE)
    _, consented = _share(c, alice, sid, "s3", include_details=True)
    shared = c.get(consented["api_path"]).json()["payload"]["shared"]
    assert not consented["redacted"] and '"load_kw"' in json.dumps(shared)
    assert any("explicit request" in n for n in shared["notices"])


def test_confirmation_binds_exact_parameters_and_replay_is_idempotent(store):
    c, alice = TestClient(app), token("alice")
    sid = _scene(c, alice, PRIVATE)
    prev = c.post(f"/v1/scenes/{sid}/share/preview", json={}, headers=alice).json()["payload"]
    ct = prev["confirmation_token"]
    # cannot reuse a redacted-share confirmation to publish details, or change the expiry
    for body in ({"include_details": True}, {"expires_hours": 168}):
        r = c.post(
            f"/v1/scenes/{sid}/share",
            json={**body, "confirmation_token": ct},
            headers={**alice, "Idempotency-Key": "x"},
        )
        assert r.status_code == 403
    ok = c.post(
        f"/v1/scenes/{sid}/share", json={"confirmation_token": ct}, headers={**alice, "Idempotency-Key": "k"}
    )
    again = c.post(
        f"/v1/scenes/{sid}/share", json={"confirmation_token": ct}, headers={**alice, "Idempotency-Key": "k"}
    )
    assert ok.json()["payload"]["token"] == again.json()["payload"]["token"]
    assert len(c.get("/v1/shares", headers=alice).json()["payload"]["shares"]) == 1
    # the token is never stored: not in shares, idempotency or audit tables
    tok = ok.json()["payload"]["token"]
    with store.connect() as db:
        for table in ("shares", "idempotency", "audit"):
            assert tok.split(".")[1] not in json.dumps(
                [dict(r) for r in db.execute(f"SELECT * FROM {table}")]
            )


def test_expiry_revocation_tampering_and_isolation_look_identical(store, monkeypatch):
    c, alice, bob = TestClient(app), token("alice"), token("bob")
    sid = _scene(c, alice, PRIVATE)
    _, made = _share(c, alice, sid, "s4", expires_hours=1)
    path, share_id = made["api_path"], made["share_id"]
    assert c.get(path).status_code == 200
    gone = c.get(f"/v1/shared/{share_id}.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")  # tampered MAC
    unknown = c.get("/v1/shared/shr_000000000000.abc")
    assert gone.status_code == unknown.status_code == 404
    assert gone.json()["error"]["message"] == unknown.json()["error"]["message"] == shares.GONE
    # bob can neither share alice's scene nor revoke her link (and cannot tell that they exist)
    assert c.post(f"/v1/scenes/{sid}/share/preview", json={}, headers=bob).status_code == 404
    assert c.post(f"/v1/shares/{share_id}/revoke", headers=bob).status_code == 404
    assert c.get(path).status_code == 200
    # anonymous callers cannot create shares
    assert c.post(f"/v1/scenes/{sid}/share/preview", json={}).status_code in (403, 404)
    # expiry
    real = shares.utcnow
    monkeypatch.setattr(shares, "utcnow", lambda: real() + timedelta(hours=2))
    expired = c.get(path)
    assert expired.status_code == 404 and expired.json()["error"]["message"] == shares.GONE
    monkeypatch.setattr(shares, "utcnow", real)
    # revocation
    assert c.post(f"/v1/shares/{share_id}/revoke", headers=alice).status_code == 200
    revoked = c.get(path)
    assert revoked.status_code == 404 and revoked.json()["error"]["message"] == shares.GONE
    assert c.get("/v1/shares", headers=alice).json()["payload"]["shares"][0]["active"] is False


def test_expiry_bounds(store):
    c, alice = TestClient(app), token("alice")
    sid = _scene(c, alice)
    for h in (0, 169):
        assert (
            c.post(f"/v1/scenes/{sid}/share/preview", json={"expires_hours": h}, headers=alice).status_code
            == 422
            or c.post(f"/v1/scenes/{sid}/share/preview", json={"expires_hours": h}, headers=alice).json()[
                "error"
            ]["code"]
            == "INVALID_INPUT"
        )


def test_internal_only_prices_are_never_republished(store):
    with store.connect() as db:  # pretend this day's prices came from the internal-use-only source
        db.execute("UPDATE observations SET source_id='energy_charts' WHERE metric='da_price'")
    c, alice = TestClient(app), token("alice")
    _, made = _share(c, alice, _scene(c, alice), "s5")
    shared = c.get(made["api_path"]).json()["payload"]["shared"]
    assert shared["prices_eur_mwh"] is None and shared["price_sources"] == []
    assert any("not cleared" in n for n in shared["notices"])


def test_highlight_is_presentation_only_and_validated(store):
    c, alice = TestClient(app), token("alice")
    sid = _scene(c, alice)
    before = c.get(f"/v1/scenes/{sid}", headers=alice).json()["payload"]["scene"]
    r = c.post(
        f"/v1/scenes/{sid}/highlight",
        json={"asset_ids": ["battery", "grid"], "metric": "soc", "note": "  <b>evening</b>\n peak  "},
        headers=alice,
    )
    m = r.json()["payload"]["scene"]
    assert m["revision"] == before["revision"] and m["run_id"] == before["run_id"]
    assert m["highlights"] == [{"asset_id": "battery"}, {"asset_id": "grid"}] and m["metric"] == "soc"
    assert (
        m["highlight_note"] == "<b>evening</b> peak"
    )  # stored as plain text; the renderer must not interpret it
    assert (
        c.post(f"/v1/scenes/{sid}/highlight", json={"asset_ids": ["reactor"]}, headers=alice).status_code
        == 422
        or c.post(f"/v1/scenes/{sid}/highlight", json={"asset_ids": ["reactor"]}, headers=alice).json()[
            "error"
        ]["code"]
        == "INVALID_INPUT"
    )


def test_compare_reports_changes_and_rest_mcp_agree(store):
    from nordgrid.mcp import server as mcp_server

    c, me = TestClient(app), token("local")  # MCP over stdio acts as the local tenant
    a = _scene(c, me, {})
    b = _scene(c, me, {"battery": {"capacity_kwh": 15, "max_charge_kw": 6, "max_discharge_kw": 6}})
    rest = c.post("/v1/scenes/compare", json={"scene_a": a, "scene_b": b}, headers=me).json()["payload"]
    changed = {x["parameter"] for x in rest["changed_parameters"]}
    assert {"battery.capacity_kwh", "battery.max_charge_kw"} <= changed
    assert len(rest["interval_cost_delta_eur"]) == 96
    assert abs(sum(rest["interval_cost_delta_eur"]) - (rest["b"]["cost_eur"] - rest["a"]["cost_eur"])) < 0.01
    mcp = _mcp_json(asyncio.run(mcp_server.server.call_tool("scene_compare", {"scene_a": a, "scene_b": b})))[
        "payload"
    ]
    assert (
        mcp["delta_b_minus_a"] == rest["delta_b_minus_a"]
        and mcp["changed_parameters"] == rest["changed_parameters"]
    )
