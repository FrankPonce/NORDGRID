"""Small typed client for the NORDGRID REST API.

    from nordgrid.sdk import Client
    ng = Client("http://127.0.0.1:8000")
    r = ng.optimise("2026-12-15")
    print(r.payload["savings_eur"], r.warnings)

Every call returns a `Result`: the payload plus the things you must not lose (status, warnings, sources). API errors
raise `ApiError` with the same typed code that MCP and the web app see.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None, next_step: str | None = None):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.details, self.next_step = code, message, details or {}, next_step


@dataclass(frozen=True)
class Result:
    payload: dict[str, Any]
    data_status: str | None
    warnings: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    units: dict[str, str] = field(default_factory=dict)
    request_id: str = ""


class Client:
    def __init__(self, base_url: str = "http://127.0.0.1:8000", token: str | None = None, transport=None, timeout: float = 60):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._http = httpx.Client(base_url=base_url, headers=headers, timeout=timeout, transport=transport)

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def request(self, method: str, path: str, *, headers: dict | None = None, **kw: Any) -> Result:
        r = self._http.request(method, path, headers=headers, **kw)
        try:
            body = r.json()
        except ValueError:
            raise ApiError("UNAVAILABLE", f"HTTP {r.status_code} without a JSON body") from None
        if r.is_error or body.get("status") == "error":
            e = body.get("error") or {"code": "INVALID_INPUT", "message": str(body.get("detail", body))[:500]}
            raise ApiError(e["code"], e["message"], e.get("details"), e.get("next_step"))
        return Result(
            body["payload"],
            body.get("data_status"),
            body.get("warnings", []),
            body.get("assumptions", []),
            body.get("sources", []),
            body.get("units", {}),
            body.get("request_id", ""),
        )

    # market
    def prices(self, start: str, end: str) -> Result:
        return self.request("GET", "/v1/market/prices", params={"start": start, "end": end})

    def drivers(self, day: str | None = None, reference_day: str | None = None) -> Result:
        params = {k: v for k, v in (("day", day), ("reference_day", reference_day)) if v}
        return self.request("GET", "/v1/market/drivers", params=params)

    def compare_scenarios(self, scenarios: list[dict], day: str | None = None, profile: dict | None = None) -> Result:
        return self.request("POST", "/v1/market/compare", json={"day": day, "scenarios": scenarios, "profile": profile or {}})

    # home
    def optimise(self, day: str, profile: dict | None = None, **options: Any) -> Result:
        return self.request("POST", "/v1/home/optimise", json={"day": day, "profile": profile or {}, **options})

    def cost_carbon(self, day: str, profile: dict | None = None) -> Result:
        return self.request("POST", "/v1/home/cost-carbon", json={"day": day, "profile": profile or {}})

    def investments(self, options: list[dict], profile: dict | None = None, **finance: Any) -> Result:
        return self.request("POST", "/v1/home/investments", json={"options": options, "profile": profile or {}, **finance})

    def explain(self, run_id: str, interval_index: int | None = None) -> Result:
        params = {} if interval_index is None else {"interval_index": interval_index}
        return self.request("GET", f"/v1/runs/{run_id}/explain", params=params)

    # everyday and community
    def plan_day(self, day: str, loads: list[dict] | None = None, market_scenario: dict | None = None) -> Result:
        return self.request("POST", "/v1/everyday/plan", json={"day": day, "loads": loads, "market_scenario": market_scenario})

    def contracts(self, annual_kwh: float, fixed_c_per_kwh: float | None = None, **kw: Any) -> Result:
        return self.request(
            "POST", "/v1/everyday/contracts", json={"annual_kwh": annual_kwh, "fixed_c_per_kwh": fixed_c_per_kwh, **kw}
        )

    def community(self, day: str, members: list[dict], **shared: Any) -> Result:
        return self.request("POST", "/v1/community/simulate", json={"day": day, "members": members, **shared})

    # alerts: preview first, show the consent text to the owner, then create
    def preview_alert(self, rule: dict, channel: str = "inbox", target: str | None = None) -> Result:
        return self.request("POST", "/v1/alerts/preview", json={"rule": rule, "channel": channel, "target": target})

    def create_alert(
        self, rule: dict, confirmation_token: str, consent: bool, channel: str = "inbox", target: str | None = None, key: str | None = None
    ) -> Result:
        return self.request(
            "POST",
            "/v1/alerts",
            headers={"Idempotency-Key": key or uuid.uuid4().hex},
            json={"rule": rule, "channel": channel, "target": target, "consent": consent, "confirmation_token": confirmation_token},
        )

    def alerts(self) -> Result:
        return self.request("GET", "/v1/alerts")

    def delete_alert(self, alert_id: str) -> Result:
        return self.request("DELETE", f"/v1/alerts/{alert_id}")
