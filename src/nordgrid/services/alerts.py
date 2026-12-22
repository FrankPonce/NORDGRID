"""Price alerts with consent and durable delivery (PR-11, T20; TDD §05 alerts.preview/create/delete).

Life cycle: preview (writes nothing, shows the consent text and how often the rule would have fired) -> create with
the preview's confirmation token and an idempotency key -> the worker checks it every cycle -> delete, which also
erases the delivery address.

Delivery is at-least-once: a message is stored before it is sent, once per alert and delivery day, and retried with
growing waits. Messages carry times and the owner's own limit, not market prices: a message can leave this machine,
and the price licence does not allow passing prices on.
"""

from __future__ import annotations

import json
import os
import re
import smtplib
from datetime import date, datetime, timedelta
from email.message import EmailMessage

import httpx
import numpy as np
from pydantic import BaseModel, Field, ValidationError, model_validator

from ..data.store import iso, parse_iso, utcnow
from ..domain.models import Tariff
from ..domain.tariff import buy_price_eur_per_kwh
from . import auth, home
from .common import NordgridError, envelope, get_store, new_id
from .profiles import _principal

ACTION = "alerts.create"
MAX_ALERTS = 20
MAX_ATTEMPTS = 6
KINDS = {
    "price_below": "The price goes below your limit",
    "price_above": "The price goes above your limit",
    "cheapest_window": "Every day: when the cheapest hours are",
}
CHANNELS = ("inbox", "ntfy", "email")


class Rule(BaseModel):
    kind: str = Field(description=" | ".join(KINDS))
    limit_c_per_kwh: float | None = Field(None, ge=-50, le=500, description="Everything included, as on your bill")
    window_hours: float = Field(3, ge=0.5, le=12, description="cheapest_window: length of the block")
    label: str = Field("", max_length=60)
    tariff: Tariff = Tariff()

    @model_validator(mode="after")
    def _check(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        if self.kind != "cheapest_window" and self.limit_c_per_kwh is None:
            raise ValueError("limit_c_per_kwh is required for this kind")
        return self


def _channel(channel: str, target: str | None) -> tuple[str, str | None]:
    if channel not in CHANNELS:
        raise NordgridError("INVALID_INPUT", f"channel must be one of {CHANNELS}")
    if channel == "inbox":
        return channel, None
    t = (target or "").strip()
    if channel == "ntfy" and not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", t):
        raise NordgridError(
            "INVALID_INPUT",
            "An ntfy topic needs 16-64 letters, digits, - or _",
            hint="Anyone who knows the topic can read it, so make it long and random.",
        )
    if channel == "email":
        if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s.]{2,}", t):
            raise NordgridError("INVALID_INPUT", "Give a valid email address")
        if not os.environ.get("NORDGRID_SMTP_HOST"):
            raise NordgridError(
                "UNAVAILABLE", "This server has no mail settings", hint="Use the inbox or ntfy, or set NORDGRID_SMTP_HOST."
            )
    return channel, t


def _consent_text(channel: str, target: str | None) -> str:
    where = {
        "inbox": "in this app only",
        "ntfy": f"to the ntfy topic {target} through {_ntfy_base()}, an outside service",
        "email": f"by email to {target}",
    }[channel]
    return (
        f"I agree that NORDGRID checks this rule against published prices and sends me messages {where}, at most one a "
        "day, until I delete the alert. Deleting it also erases the address."
    )


def _ntfy_base() -> str:
    return os.environ.get("NORDGRID_NTFY_URL", "https://ntfy.sh").rstrip("/")


def _parse(rule: dict) -> Rule:
    try:
        return Rule.model_validate(rule or {})
    except ValidationError as e:
        raise NordgridError(
            "INVALID_INPUT", "The alert rule is invalid", {"errors": json.loads(e.json(include_url=False))}
        ) from e


# ---------------------------------------------------------------- evaluation
def evaluate(rule: Rule, day: date) -> dict | None:
    """The message this rule gives for one Helsinki day, or None when it does not fire. Needs a complete day."""
    a, b = home._day_bounds(day, 24)
    rows = get_store().observations("da_price", "FI", a, b)
    span = sum((parse_iso(r["interval_end_utc"]) - parse_iso(r["interval_start_utc"])).total_seconds() for r in rows)
    if not rows or abs(span - (b - a).total_seconds()) > 1:
        return None
    starts = [parse_iso(r["interval_start_utc"]) for r in rows]
    ends = [parse_iso(r["interval_end_utc"]) for r in rows]
    c = 100 * buy_price_eur_per_kwh(rule.tariff, np.array([r["value"] for r in rows]))
    when = f"on {day.strftime('%A')} {day.day}.{day.month}."
    if rule.kind == "cheapest_window":
        dt = min((y - x).total_seconds() for x, y in zip(starts, ends, strict=True)) / 3600
        n = max(1, round(rule.window_hours / dt))
        if n > len(c):
            return None
        s = int(np.argmin([c[i : i + n].mean() for i in range(len(c) - n + 1)]))
        span_txt = _span(starts[s], ends[s + n - 1])
        return {"title": f"Cheapest {rule.window_hours:g} hours: {span_txt}", "body": f"Electricity is cheapest {span_txt} {when}"}
    hit = c < rule.limit_c_per_kwh if rule.kind == "price_below" else c > rule.limit_c_per_kwh
    if not hit.any():
        return None
    spans, i = [], 0
    while i < len(hit):
        if hit[i]:
            j = i
            while j + 1 < len(hit) and hit[j + 1]:
                j += 1
            spans.append(_span(starts[i], ends[j]))
            i = j
        i += 1
    side = "below" if rule.kind == "price_below" else "above"
    more = f" and {len(spans) - 4} more times" if len(spans) > 4 else ""
    return {
        "title": f"Electricity {side} {rule.limit_c_per_kwh:g} c/kWh {when}",
        "body": f"Your limit of {rule.limit_c_per_kwh:g} c/kWh is crossed {when} Times: {', '.join(spans[:4])}{more}.",
    }


def _span(a: datetime, b: datetime) -> str:
    return f"{a.astimezone(home.HEL):%H:%M}-{b.astimezone(home.HEL):%H:%M}"


# ---------------------------------------------------------------- owner operations
def _payload(rule: Rule, channel: str, target: str | None) -> dict:
    return {"rule": rule.model_dump(), "channel": channel, "target": target}


def preview(rule: dict, channel: str = "inbox", target: str | None = None) -> dict:
    p = _principal()
    p.require("write")
    r = _parse(rule)
    channel, target = _channel(channel, target)
    today = utcnow().astimezone(home.HEL).date()
    past = [today - timedelta(days=k) for k in range(30)]
    fired = [d for d in past if evaluate(r, d)]
    example = evaluate(r, fired[0]) if fired else None
    payload = _payload(r, channel, target)
    return envelope(
        {
            "would_create": payload,
            "consent_text": _consent_text(channel, target),
            "would_have_fired_days": len(fired),
            "of_days": len(past),
            "example": example,
            **auth.confirmation_for(p, ACTION, payload),
        },
        warnings=["Nothing has been created. Read the consent text, then create with the confirmation token."],
    )


def create(
    rule: dict,
    confirmation_token: str | None,
    idempotency_key: str | None,
    consent: bool,
    channel: str = "inbox",
    target: str | None = None,
) -> dict:
    p = _principal()
    p.require("write")
    r = _parse(rule)
    channel, target = _channel(channel, target)
    if consent is not True:
        raise NordgridError("FORBIDDEN", "Consent is required", hint="Show the owner the consent text from the preview.")
    payload = _payload(r, channel, target)

    def do() -> dict:
        auth.verify_confirmation(p, ACTION, payload, confirmation_token)
        with get_store().connect() as c:
            n = c.execute("SELECT COUNT(*) FROM alerts WHERE tenant=? AND deleted_at IS NULL", (p.tenant,)).fetchone()[0]
            if n >= MAX_ALERTS:
                raise NordgridError("CONFLICT", f"You already have {MAX_ALERTS} alerts", hint="Delete one first.")
            aid, now = new_id("alert"), iso(utcnow())
            c.execute(
                "INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,NULL)",
                (aid, p.tenant, r.model_dump_json(), channel, target, _consent_text(channel, target), now, now),
            )
        auth.audit(p, "alert.create", aid)
        return envelope({"alert_id": aid, "created": True, **payload})

    return auth.idempotent(p, idempotency_key, {"action": ACTION, **payload}, do)


def delete(alert_id: str) -> dict:
    """Stops the alert and erases its address and unsent messages. Deleting twice is harmless."""
    p = _principal()
    p.require("write")
    with get_store().connect() as c:
        row = c.execute("SELECT tenant, deleted_at FROM alerts WHERE alert_id=?", (alert_id,)).fetchone()
        if not row or row["tenant"] != p.tenant:
            raise NordgridError("NOT_FOUND", f"Alert {alert_id} not found")
        if not row["deleted_at"]:
            c.execute(
                "UPDATE alerts SET deleted_at=?, target=NULL, consent_text='withdrawn' WHERE alert_id=?",
                (iso(utcnow()), alert_id),
            )
            c.execute("DELETE FROM alert_messages WHERE alert_id=? AND status='pending'", (alert_id,))
    auth.audit(p, "alert.delete", alert_id)
    return envelope({"alert_id": alert_id, "deleted": True})


def list_mine() -> dict:
    p = _principal()
    p.require("private:read")
    with get_store().connect() as c:
        al = c.execute(
            "SELECT alert_id, rule_json, channel, target, created_at FROM alerts WHERE tenant=? AND deleted_at IS NULL "
            "ORDER BY created_at DESC",
            (p.tenant,),
        ).fetchall()
        ms = c.execute(
            "SELECT m.id, m.alert_id, m.title, m.body, m.created_at, m.status, m.attempts, a.channel FROM alert_messages m "
            "JOIN alerts a ON a.alert_id=m.alert_id WHERE m.tenant=? AND a.deleted_at IS NULL ORDER BY m.id DESC LIMIT 50",
            (p.tenant,),
        ).fetchall()
    return envelope(
        {
            "alerts": [{**dict(r), "rule": json.loads(r["rule_json"]), "rule_json": None} for r in al],
            "messages": [dict(r) for r in ms],
            "kinds": KINDS,
            "email_available": bool(os.environ.get("NORDGRID_SMTP_HOST")),
        }
    )


# ---------------------------------------------------------------- worker side
def _send(channel: str, target: str | None, title: str, body: str) -> None:
    if channel == "ntfy":
        r = httpx.post(_ntfy_base(), json={"topic": target, "title": title, "message": body}, timeout=15)
        r.raise_for_status()
    elif channel == "email":
        m = EmailMessage()
        m["Subject"], m["To"] = title, target
        m["From"] = os.environ.get("NORDGRID_SMTP_FROM", "nordgrid@localhost")
        m.set_content(body + "\n\nYou asked for this alert in NORDGRID. Delete the alert there to stop it.")
        host, port = os.environ["NORDGRID_SMTP_HOST"], int(os.environ.get("NORDGRID_SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=20) as s:
            if os.environ.get("NORDGRID_SMTP_USER"):
                s.starttls()
                s.login(os.environ["NORDGRID_SMTP_USER"], os.environ.get("NORDGRID_SMTP_PASSWORD", ""))
            s.send_message(m)


def run(now: datetime | None = None, send=_send) -> dict:
    """One worker cycle: store what fires for today and tomorrow, then send what is due."""
    now = now or utcnow()
    today = now.astimezone(home.HEL).date()
    created = sent = failed = 0
    with get_store().connect() as c:
        live = c.execute("SELECT alert_id, tenant, rule_json, channel, created_at FROM alerts WHERE deleted_at IS NULL").fetchall()
    for a in live:
        rule = Rule.model_validate_json(a["rule_json"])
        for d in (today, today + timedelta(days=1)):
            # an alert made in the middle of a day says nothing about hours that are already gone
            if d == today and parse_iso(a["created_at"]).astimezone(home.HEL).date() == today:
                continue
            msg = evaluate(rule, d)
            if not msg:
                continue
            status = "delivered" if a["channel"] == "inbox" else "pending"
            with get_store().connect() as c:
                created += c.execute(
                    "INSERT OR IGNORE INTO alert_messages (alert_id, tenant, event_key, title, body, created_at, status, "
                    "next_attempt_at) VALUES (?,?,?,?,?,?,?,?)",
                    (a["alert_id"], a["tenant"], d.isoformat(), msg["title"], msg["body"], iso(now), status, iso(now)),
                ).rowcount
    with get_store().connect() as c:
        due = c.execute(
            "SELECT m.*, a.channel, a.target FROM alert_messages m JOIN alerts a ON a.alert_id=m.alert_id "
            "WHERE m.status='pending' AND m.next_attempt_at<=? AND a.deleted_at IS NULL ORDER BY m.id",
            (iso(now),),
        ).fetchall()
    for m in due:
        try:
            send(m["channel"], m["target"], m["title"], m["body"])
            upd = ("sent", iso(now), None, None)
            sent += 1
        except Exception as e:  # noqa: BLE001 - one bad address must not stop the others
            n = m["attempts"] + 1
            wait = iso(now + timedelta(minutes=5 * 2**n))
            upd = ("failed" if n >= MAX_ATTEMPTS else "pending", None, type(e).__name__, wait)
            failed += 1
        with get_store().connect() as c:
            c.execute(
                "UPDATE alert_messages SET status=?, sent_at=?, last_error=?, next_attempt_at=?, attempts=attempts+1 WHERE id=?",
                (*upd, m["id"]),
            )
    return {"created": created, "sent": sent, "failed": failed}
