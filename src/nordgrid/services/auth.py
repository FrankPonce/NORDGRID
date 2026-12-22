"""Principals, scopes, tenant isolation and guarded persistent writes (PR-07, TDD §07, master §07).

* Anonymous callers: public read + rate-limited synthetic compute. Their objects are owned by `anon:<client>`.
* Token holders: `Authorization: Bearer <token>`. Tokens are stored only as SHA-256 hashes with a tenant and
  scopes (`nordgrid-admin token-create`). Scopes: public:read, compute, private:read, write.
* Local MCP over stdio runs as the trusted local principal (the user's own machine).
* Every object lookup checks the owner; a foreign object is reported as NOT_FOUND so existence does not leak.
* Persistent writes: preview -> confirmation token bound to tenant + exact payload hash + expiry; commit needs that
  token (single use) and an Idempotency-Key. Replaying the key returns the original response; reusing it with a
  different payload is a CONFLICT.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import timedelta

from ..data.store import iso, parse_iso, utcnow
from .common import NordgridError, get_store

ALL_SCOPES = ("public:read", "compute", "private:read", "write")
ANON_SCOPES = ("public:read", "compute")
CONFIRM_TTL = timedelta(minutes=10)

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_tokens (
    token_sha256 TEXT PRIMARY KEY, tenant TEXT NOT NULL, scopes TEXT NOT NULL, label TEXT,
    created_at TEXT NOT NULL, revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS profiles (
    profile_id TEXT NOT NULL, tenant TEXT NOT NULL, revision INTEGER NOT NULL, profile_json TEXT NOT NULL,
    created_at TEXT NOT NULL, PRIMARY KEY (profile_id, revision)
);
CREATE TABLE IF NOT EXISTS idempotency (
    tenant TEXT NOT NULL, key TEXT NOT NULL, request_sha256 TEXT NOT NULL, response_json TEXT NOT NULL,
    created_at TEXT NOT NULL, PRIMARY KEY (tenant, key)
);
CREATE TABLE IF NOT EXISTS used_confirmations (
    token_sha256 TEXT PRIMARY KEY, used_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, action TEXT NOT NULL, resource TEXT, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shares (
    share_id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, owner TEXT NOT NULL, created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL, revoked_at TEXT, redacted INTEGER NOT NULL, snapshot_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY, tenant TEXT NOT NULL, rule_json TEXT NOT NULL, channel TEXT NOT NULL, target TEXT,
    consent_text TEXT NOT NULL, consent_at TEXT NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS alert_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT NOT NULL, tenant TEXT NOT NULL, event_key TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT, sent_at TEXT, last_error TEXT,
    UNIQUE (alert_id, event_key)
);
"""


@dataclass(frozen=True)
class Principal:
    tenant: str
    scopes: tuple[str, ...]
    authenticated: bool

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise NordgridError(
                "FORBIDDEN",
                f"This action needs the '{scope}' scope",
                hint="Send Authorization: Bearer <token> for a token with that scope.",
            )


LOCAL = Principal("local", ALL_SCOPES, True)


def ensure_schema(store=None) -> None:
    with (store or get_store()).connect() as c:
        have = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"api_tokens", "profiles", "idempotency", "used_confirmations", "audit", "shares", "alerts", "alert_messages"} <= have:
            c.executescript(AUTH_SCHEMA)
        for table in ("scenes", "runs"):
            cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
            if "owner" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN owner TEXT")


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def principal_from_bearer(authorization: str | None, client: str) -> Principal:
    if not authorization:
        return Principal(f"anon:{client}", ANON_SCOPES, False)
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise NordgridError(
            "FORBIDDEN", "Malformed Authorization header", hint="Use: Authorization: Bearer <token>"
        )
    with get_store().connect() as c:
        r = c.execute(
            "SELECT tenant, scopes FROM api_tokens WHERE token_sha256=? AND revoked_at IS NULL",
            (_sha(token.strip()),),
        ).fetchone()
    if not r:
        raise NordgridError("FORBIDDEN", "Unknown or revoked token")
    return Principal(r["tenant"], tuple(r["scopes"].split(",")), True)


def audit(p: Principal, action: str, resource: str | None = None) -> None:
    with get_store().connect() as c:
        c.execute(
            "INSERT INTO audit(actor, action, resource, at) VALUES (?,?,?,?)",
            (p.tenant, action, resource, iso(utcnow())),
        )


# ---------------------------------------------------------------- guarded writes
def _secret() -> bytes:
    s = os.environ.get("NORDGRID_SECRET")
    if s:
        return s.encode()
    path = get_store().data_dir / "secret.key"  # data/ is git-ignored
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def confirmation_for(p: Principal, action: str, payload: dict) -> dict:
    expires = utcnow() + CONFIRM_TTL
    body = f"{p.tenant}|{action}|{_sha(canonical(payload))}|{iso(expires)}"
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return {
        "confirmation_token": f"{iso(expires)}.{sig}",
        "expires_at": iso(expires),
        "payload_sha256": _sha(canonical(payload)),
    }


def verify_confirmation(p: Principal, action: str, payload: dict, token: str | None) -> None:
    if not token or "." not in token:
        raise NordgridError(
            "FORBIDDEN",
            "A confirmation token from the preview step is required",
            hint="Call the preview endpoint with the exact payload first.",
        )
    expires_s, sig = token.rsplit(".", 1)
    try:
        expires = parse_iso(expires_s)
    except ValueError as e:
        raise NordgridError("FORBIDDEN", "Malformed confirmation token") from e
    if utcnow() > expires:
        raise NordgridError("FORBIDDEN", "Confirmation expired", hint="Preview again to get a fresh token.")
    body = f"{p.tenant}|{action}|{_sha(canonical(payload))}|{expires_s}"
    if not hmac.compare_digest(sig, hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()):
        raise NordgridError("FORBIDDEN", "Confirmation does not match this exact payload, tenant or action")
    with get_store().connect() as c:
        try:
            c.execute("INSERT INTO used_confirmations VALUES (?,?)", (_sha(token), iso(utcnow())))
        except Exception as e:  # sqlite3.IntegrityError: replay
            raise NordgridError("CONFLICT", "Confirmation token already used") from e


def idempotent(p: Principal, key: str | None, request: dict, fn) -> dict:
    if not key or len(key) > 200:
        raise NordgridError(
            "INVALID_INPUT", "Idempotency-Key header (1..200 chars) is required for persistent writes"
        )
    rh = _sha(canonical(request))
    with get_store().connect() as c:
        r = c.execute(
            "SELECT request_sha256, response_json FROM idempotency WHERE tenant=? AND key=?", (p.tenant, key)
        ).fetchone()
    if r:
        if r["request_sha256"] != rh:
            raise NordgridError("CONFLICT", "Idempotency-Key was already used with a different request")
        return json.loads(r["response_json"])
    resp = fn()
    with get_store().connect() as c:
        c.execute(
            "INSERT OR IGNORE INTO idempotency VALUES (?,?,?,?,?)",
            (p.tenant, key, rh, json.dumps(resp), iso(utcnow())),
        )
    return resp


# ---------------------------------------------------------------- admin CLI
def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="nordgrid-admin")
    sub = ap.add_subparsers(dest="cmd", required=True)
    tc = sub.add_parser("token-create")
    tc.add_argument("--tenant", required=True)
    tc.add_argument("--scopes", default="public:read,compute,private:read,write")
    tc.add_argument("--label", default="")
    tr = sub.add_parser("token-revoke")
    tr.add_argument("--token", required=True)
    a = ap.parse_args(argv)
    ensure_schema()
    if a.cmd == "token-create":
        scopes = [s for s in a.scopes.split(",") if s]
        bad = set(scopes) - set(ALL_SCOPES)
        if bad:
            raise SystemExit(f"unknown scopes: {sorted(bad)}")
        token = "ngt_" + secrets.token_urlsafe(32)
        with get_store().connect() as c:
            c.execute(
                "INSERT INTO api_tokens VALUES (?,?,?,?,?,NULL)",
                (_sha(token), a.tenant, ",".join(scopes), a.label, iso(utcnow())),
            )
        print(token)  # shown once; only the hash is stored
    else:
        with get_store().connect() as c:
            n = c.execute(
                "UPDATE api_tokens SET revoked_at=? WHERE token_sha256=?", (iso(utcnow()), _sha(a.token))
            ).rowcount
        print("revoked" if n else "not found")
