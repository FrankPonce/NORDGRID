"""Scene share links (PR-10, TDD §06, master §11 scene.share): scoped, expiring, revocable, redacted by default.

* A share is a frozen snapshot taken at creation; later scene edits never leak into it.
* Redacted (default): equipment sizes, prices (only if every price source may be redistributed), savings as a
  percentage of the no-battery baseline and binding-constraint names. No load, import/export, PV, battery schedule,
  euro amounts, location or consumption parameters: each of those reveals the household's consumption.
  A synthetic demo house may be shared in full; a user-supplied one only with include_details=true (bound into the
  confirmation token, i.e. explicit consent).
* Creation is a guarded write (preview -> confirmation token bound to tenant + exact payload -> commit with an
  Idempotency-Key) and needs the `write` scope. The link token is HMAC-derived from the share id and never stored,
  not even inside the idempotency record; replays re-derive it.
* Resolving needs no account. Unknown, tampered, expired and revoked links all return the same NOT_FOUND.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import timedelta

from ..data.store import iso, parse_iso, utcnow
from . import auth, home, scene
from .common import NordgridError, current_principal, envelope, get_store, new_id

ACTION = "scene.share"
MIN_HOURS, MAX_HOURS, DEFAULT_HOURS = 1, 168, 24
SHAREABLE_PRICES = {"allowed", "attribution", "display"}  # a link shows one day, with its source
GONE = "This share link does not exist, has expired or was revoked"


def _principal() -> auth.Principal:
    return current_principal.get() or auth.LOCAL


def _token(share_id: str) -> str:
    mac = hmac.new(auth._secret(), f"share|{share_id}".encode(), hashlib.sha256).digest()
    return f"{share_id}.{base64.urlsafe_b64encode(mac).decode().rstrip('=')}"


def _check(expires_hours: int) -> None:
    if not isinstance(expires_hours, int) or not MIN_HOURS <= expires_hours <= MAX_HOURS:
        raise NordgridError(
            "INVALID_INPUT", f"expires_hours must be an integer within {MIN_HOURS}..{MAX_HOURS}"
        )


def _price_licence(run: dict) -> tuple[bool, list[dict]]:
    ids = run.get("price_source_ids")
    if not ids:
        return False, []  # runs from before sources were recorded: unknown licence, so do not republish
    with get_store().connect() as c:
        rows = [
            dict(r)
            for r in c.execute(
                f"SELECT id, name, licence, redistribution FROM sources WHERE id IN ({','.join('?' * len(ids))})",
                ids,
            )
        ]
    ok = len(rows) == len(ids) and all(r["redistribution"] in SHAREABLE_PRICES for r in rows)
    return ok, rows


def snapshot(scene_id: str, include_details: bool) -> tuple[dict, bool]:
    """Build what a share would publish. Returns (snapshot, redacted)."""
    m = scene._load(scene_id)
    if m["result_status"] != "current" or not m["run_id"]:
        raise NordgridError(
            "CONFLICT", "Only a scene with a current result can be shared", hint="Call scene.run first."
        )
    run = home.get_run(m["run_id"])
    prof = scene._scenario(m)
    full = include_details or prof.synthetic
    prices_ok, price_sources = _price_licence(run)
    base = run["baseline_cost_eur"]
    snap = {
        "kind": "household_scene",
        "day_local": run["day_local"],
        "interval_minutes": run["interval_minutes"],
        "household": "synthetic demo household" if prof.synthetic else "private household (details withheld)",
        "equipment": {
            "battery": None
            if prof.battery is None
            else {
                "capacity_kwh": prof.battery.capacity_kwh,
                "max_charge_kw": prof.battery.max_charge_kw,
                "max_discharge_kw": prof.battery.max_discharge_kw,
            },
            "solar_kwp": prof.solar.capacity_kwp,
        },
        "savings_pct_of_baseline": round(100 * run["savings_eur"] / base, 1) if base > 0 else None,
        "binding_constraints": sorted({b["constraint"] for b in run.get("binding_constraints", [])}),
        "highlights": m.get("highlights", []),
        "highlight_note": m.get("highlight_note"),
        "metric": m.get("metric"),
        "prices_eur_mwh": [i["price_eur_mwh"] for i in run["intervals"]] if prices_ok else None,
        "price_sources": [{"name": r["name"], "licence": r["licence"]} for r in price_sources]
        if prices_ok
        else [],
        "notices": ([] if prices_ok else ["Prices omitted: their source is not cleared for public redistribution."])
        + (["What-if result: run under a changed market, not the prices of the real day."] if run.get("market_scenario") else []),
        "savings_are": "simulated",
    }
    if full:
        snap["detail"] = {
            "cost_eur": run["cost_eur"],
            "baseline_cost_eur": base,
            "savings_eur": run["savings_eur"],
            "intervals": [
                {
                    k: i[k]
                    for k in (
                        "index",
                        "start_utc",
                        "load_kw",
                        "pv_used_kw",
                        "import_kw",
                        "export_kw",
                        "charge_kw",
                        "discharge_kw",
                        "soc_end_kwh",
                        "cost_eur",
                    )
                }
                for i in run["intervals"]
            ],
        }
        if not prof.synthetic:
            snap["notices"].append("Shared with household details by explicit request of the owner.")
    return snap, not full


def preview(scene_id: str, expires_hours: int = DEFAULT_HOURS, include_details: bool = False) -> dict:
    """Show exactly what would be published and return a confirmation token bound to it. Creates nothing."""
    p = _principal()
    p.require("write")
    _check(expires_hours)
    snap, redacted = snapshot(scene_id, include_details)
    payload = {"scene_id": scene_id, "expires_hours": expires_hours, "include_details": include_details}
    return envelope(
        {"would_publish": snap, "redacted": redacted, **payload, **auth.confirmation_for(p, ACTION, payload)},
        warnings=["Nothing is shared yet. Commit with the confirmation token and an Idempotency-Key."],
    )


def create(
    scene_id: str,
    confirmation_token: str,
    idempotency_key: str,
    expires_hours: int = DEFAULT_HOURS,
    include_details: bool = False,
) -> dict:
    p = _principal()
    p.require("write")
    _check(expires_hours)
    payload = {"scene_id": scene_id, "expires_hours": expires_hours, "include_details": include_details}

    def do() -> dict:
        auth.verify_confirmation(p, ACTION, payload, confirmation_token)
        snap, redacted = snapshot(scene_id, include_details)
        sid, now = new_id("shr"), utcnow()
        expires = now + timedelta(hours=expires_hours)
        with get_store().connect() as c:
            c.execute(
                "INSERT INTO shares VALUES (?,?,?,?,?,?,?,?)",
                (sid, scene_id, p.tenant, iso(now), iso(expires), None, int(redacted), json.dumps(snap)),
            )
        auth.audit(p, "scene.share", sid)
        # the stored (idempotent) response carries no token; it is re-derived below
        return envelope(
            {"share_id": sid, "scene_id": scene_id, "expires_at": iso(expires), "redacted": redacted}
        )

    out = auth.idempotent(p, idempotency_key, {"action": ACTION, **payload}, do)
    out = json.loads(json.dumps(out))
    tok = _token(out["payload"]["share_id"])
    out["payload"].update(token=tok, path=f"/#shared/{tok}", api_path=f"/v1/shared/{tok}")
    return out


def revoke(share_id: str) -> dict:
    p = _principal()
    p.require("write")
    with get_store().connect() as c:
        r = c.execute("SELECT owner, revoked_at FROM shares WHERE share_id=?", (share_id,)).fetchone()
        if not r or r["owner"] != p.tenant:
            raise NordgridError("NOT_FOUND", f"Share {share_id} not found")
        if not r["revoked_at"]:
            c.execute("UPDATE shares SET revoked_at=? WHERE share_id=?", (iso(utcnow()), share_id))
    auth.audit(p, "scene.share.revoke", share_id)
    return envelope({"share_id": share_id, "revoked": True})


def list_mine() -> dict:
    p = _principal()
    with get_store().connect() as c:
        rows = c.execute(
            "SELECT share_id, scene_id, created_at, expires_at, revoked_at, redacted FROM shares WHERE owner=? "
            "ORDER BY created_at DESC LIMIT 100",
            (p.tenant,),
        ).fetchall()
    now = utcnow()
    return envelope(
        {
            "shares": [
                {
                    **dict(r),
                    "redacted": bool(r["redacted"]),
                    "active": r["revoked_at"] is None and parse_iso(r["expires_at"]) > now,
                }
                for r in rows
            ]
        }
    )


def resolve(token: str) -> dict:
    """Public read of a share. Same error for unknown, tampered, expired and revoked links (no existence oracle)."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 200:
        raise NordgridError("NOT_FOUND", GONE)
    sid = token.split(".", 1)[0]
    if not hmac.compare_digest(token, _token(sid)):
        raise NordgridError("NOT_FOUND", GONE)
    with get_store().connect() as c:
        r = c.execute("SELECT * FROM shares WHERE share_id=?", (sid,)).fetchone()
    if not r or r["revoked_at"] or parse_iso(r["expires_at"]) <= utcnow():
        raise NordgridError("NOT_FOUND", GONE)
    return envelope(
        {
            "shared": json.loads(r["snapshot_json"]),
            "expires_at": r["expires_at"],
            "redacted": bool(r["redacted"]),
        },
        data_status="simulated",
    )
