"""Private, tenant-scoped household profiles with guarded writes (PR-07)."""

from __future__ import annotations

from ..data.store import iso, utcnow
from ..domain.models import HouseholdProfile
from . import auth, home
from .common import NordgridError, current_principal, envelope, get_store, new_id

ACTION = "profiles.save"


def _principal() -> auth.Principal:
    return current_principal.get() or auth.LOCAL


def preview(profile: dict, profile_id: str | None = None) -> dict:
    """Validate and return a confirmation token bound to the exact payload. Writes nothing."""
    p = _principal()
    p.require("write")
    validated = home._validate(profile)
    payload = {"profile_id": profile_id, "profile": validated.model_dump()}
    if profile_id:
        _latest(profile_id)  # must exist and be ours
    return envelope(
        {"would_save": payload, **auth.confirmation_for(p, ACTION, payload)},
        warnings=["Nothing has been saved yet. Commit with the confirmation token and an Idempotency-Key."],
    )


def commit(
    profile: dict, confirmation_token: str, idempotency_key: str, profile_id: str | None = None
) -> dict:
    p = _principal()
    p.require("write")
    validated = home._validate(profile)
    payload = {"profile_id": profile_id, "profile": validated.model_dump()}

    def do() -> dict:
        auth.verify_confirmation(p, ACTION, payload, confirmation_token)
        pid = profile_id or new_id("prof")
        rev = (_latest(pid)[0] + 1) if profile_id else 1
        with get_store().connect() as c:
            c.execute(
                "INSERT INTO profiles VALUES (?,?,?,?,?)",
                (pid, p.tenant, rev, validated.model_dump_json(), iso(utcnow())),
            )
        auth.audit(p, "profile.save", f"{pid}@{rev}")
        return envelope({"profile_id": pid, "revision": rev, "saved": True})

    return auth.idempotent(p, idempotency_key, {"action": ACTION, **payload}, do)


def _latest(profile_id: str) -> tuple[int, HouseholdProfile]:
    p = _principal()
    with get_store().connect() as c:
        r = c.execute(
            "SELECT revision, profile_json, tenant FROM profiles WHERE profile_id=? ORDER BY revision DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
    if not r or r["tenant"] != p.tenant:  # foreign profiles are reported as missing
        raise NordgridError("NOT_FOUND", f"Profile {profile_id} not found")
    return r["revision"], HouseholdProfile.model_validate_json(r["profile_json"])


def get(profile_id: str) -> dict:
    _principal().require("private:read")
    rev, prof = _latest(profile_id)
    return envelope(
        {"profile_id": profile_id, "revision": rev, "profile": prof.model_dump()},
        data_status="synthetic" if prof.synthetic else "user_supplied",
    )


def resolve(profile: dict | None, profile_id: str | None) -> dict | HouseholdProfile:
    """Inline profile for anyone with compute; stored profile only for its tenant with private:read."""
    if profile_id:
        _principal().require("private:read")
        return _latest(profile_id)[1]
    return profile or {}
