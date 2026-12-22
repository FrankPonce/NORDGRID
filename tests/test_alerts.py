"""Alerts: consent, confirmation, isolation, once-a-day durable delivery (PR-11 T20)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from nordgrid.api.app import app
from nordgrid.data.store import parse_iso
from nordgrid.services import alerts, auth
from nordgrid.services.common import NordgridError, current_principal

RULE = {"kind": "price_below", "limit_c_per_kwh": 12}
NOW = datetime(2026, 3, 20, 14, tzinfo=UTC)


def _make(rule=RULE, channel="inbox", target=None, key="k1"):
    t = alerts.preview(rule, channel, target)["payload"]["confirmation_token"]
    return alerts.create(rule, t, key, True, channel, target)["payload"]["alert_id"]


def test_create_needs_consent_and_a_matching_confirmation(store):
    t = alerts.preview(RULE)["payload"]["confirmation_token"]
    for kw in ({"consent": False}, {"consent": True, "rule": {**RULE, "limit_c_per_kwh": 13}}):
        with pytest.raises(NordgridError) as e:
            alerts.create(kw.pop("rule", RULE), t, "k0", **kw)
        assert e.value.code == "FORBIDDEN"
    assert alerts.list_mine()["payload"]["alerts"] == []
    a = alerts.create(RULE, t, "k0", True)["payload"]["alert_id"]
    assert alerts.create(RULE, t, "k0", True)["payload"]["alert_id"] == a  # same key: same answer, no second alert
    assert len(alerts.list_mine()["payload"]["alerts"]) == 1


def test_one_message_per_day_and_no_market_price_in_it(store):
    _make(channel="ntfy", target="topic_long_and_random_1")
    sent = []
    for k in range(3):
        alerts.run(NOW + timedelta(minutes=15 * k), send=lambda *a: sent.append(a))
    assert len(sent) == 2  # today and tomorrow, once each
    assert sent[0][1] == "topic_long_and_random_1" and "12 c/kWh" in sent[0][3]
    assert "EUR/MWh" not in sent[0][3]


def test_failed_delivery_is_kept_and_retried_then_given_up(store):
    _make(channel="ntfy", target="topic_long_and_random_1")

    def down(*_):
        raise ConnectionError("offline")

    alerts.run(NOW, send=down)
    sent = []
    alerts.run(NOW + timedelta(minutes=1), send=lambda *a: sent.append(a))
    assert sent == []  # waits before the next try
    alerts.run(NOW + timedelta(minutes=15), send=lambda *a: sent.append(a))
    assert len(sent) == 2
    _make({"kind": "cheapest_window"}, "ntfy", "topic_long_and_random_2", "k2")
    for k in range(1, 12):
        alerts.run(NOW + timedelta(hours=6 * k), send=down)
    with store.connect() as c:
        worst = c.execute("SELECT status, attempts FROM alert_messages ORDER BY attempts DESC").fetchone()
    assert tuple(worst) == ("failed", alerts.MAX_ATTEMPTS)


def test_delete_erases_the_address_and_stops_delivery(store):
    a = _make(channel="ntfy", target="topic_long_and_random_1")
    alerts.delete(a)
    alerts.delete(a)  # harmless
    sent = []
    alerts.run(NOW, send=lambda *x: sent.append(x))
    assert sent == []
    with store.connect() as c:
        assert c.execute("SELECT target FROM alerts WHERE alert_id=?", (a,)).fetchone()[0] is None


def test_alerts_belong_to_one_tenant(store):
    a = _make()
    other = current_principal.set(auth.Principal("someone", auth.ALL_SCOPES, True))
    try:
        assert alerts.list_mine()["payload"]["alerts"] == []
        with pytest.raises(NordgridError) as e:
            alerts.delete(a)
        assert e.value.code == "NOT_FOUND"
    finally:
        current_principal.reset(other)


def test_anonymous_web_visitors_cannot_create_alerts(store):
    c = TestClient(app)
    assert c.post("/v1/alerts/preview", json={"rule": RULE}).status_code == 403
    assert c.get("/v1/alerts").status_code == 403


def test_incomplete_day_never_fires(store):
    assert alerts.evaluate(alerts._parse(RULE), date(2026, 5, 1)) is None


@pytest.mark.parametrize("target", ["short", "has space in the topic name", "", None])
def test_guessable_topics_are_refused(store, target):
    with pytest.raises(NordgridError):
        alerts.preview(RULE, "ntfy", target)


def test_cheapest_window_is_the_cheapest(store):
    m = alerts.evaluate(alerts._parse({"kind": "cheapest_window", "window_hours": 2}), date(2026, 3, 20))
    assert "14:00-16:00" in m["title"]  # the fixture dips 12-14 UTC
    assert parse_iso("2026-03-20T12:00:00Z")
