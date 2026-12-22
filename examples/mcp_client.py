"""Headless agent demo (research E6): battery comparison through MCP only — no browser, no WebGL, no LLM.

    uv run python examples/mcp_client.py 2026-12-15

Spawns the NORDGRID MCP server over stdio, then:
  1. reads published prices,
  2. creates a scene with a 10 kWh battery and optimises it,
  3. reconfigures the battery to 5 kWh (revision-checked) and re-runs,
  4. selects an interval and asks for the explanation,
  5. prints both outcomes side by side.
"""

from __future__ import annotations

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _json(result) -> dict:
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc)
    return json.loads(result.content[0].text)


async def main(day: str) -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "nordgrid.mcp.server"])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = [t.name for t in (await s.list_tools()).tools]
        print(f"{len(tools)} tools:", ", ".join(tools))

        prices = _json(
            await s.call_tool(
                "market_get_prices", {"start": f"{day}T00:00:00+02:00", "end": f"{day}T23:59:00+02:00"}
            )
        )
        vals = [i["value"] for i in prices["payload"]["intervals"]]
        print(
            f"\n{day}: {len(vals)} published intervals, {min(vals):.2f}..{max(vals):.2f} EUR/MWh; warnings: {prices['warnings']}"
        )

        profile = {
            "solar": {"capacity_kwp": 6},
            "battery": {"capacity_kwh": 10, "max_charge_kw": 5, "max_discharge_kw": 5},
        }
        a = _json(await s.call_tool("scene_create", {"profile": profile, "day": day, "run": True}))
        if a["status"] != "ok":
            raise SystemExit(a["error"])
        scene = a["payload"]["scene"]
        b = _json(
            await s.call_tool(
                "scene_configure_asset",
                {
                    "scene_id": scene["scene_id"],
                    "asset_id": "battery",
                    "parameters": {"capacity_kwh": 5, "max_charge_kw": 3, "max_discharge_kw": 3},
                    "expected_revision": scene["revision"],
                },
            )
        )
        print("after configure:", b["payload"]["scene"]["result_status"], "| warnings:", b["warnings"])
        c = _json(await s.call_tool("scene_run", {"scene_id": scene["scene_id"]}))

        for label, res in (("10 kWh", a["payload"]), ("5 kWh", c["payload"])):
            print(
                f"  {label}: cost {res['cost_eur']:.3f} EUR vs no battery {res['baseline_cost_eur']:.3f} "
                f"-> simulated saving {res['savings_eur']:.3f} EUR (run {res['run_id']})"
            )

        peak = max(
            range(len(c["payload"]["intervals"])), key=lambda i: c["payload"]["intervals"][i]["buy_eur_kwh"]
        )
        t = _json(
            await s.call_tool("scene_set_time", {"scene_id": scene["scene_id"], "interval_index": peak})
        )
        ex = _json(
            await s.call_tool(
                "home_explain_schedule", {"run_id": c["payload"]["run_id"], "interval_index": peak}
            )
        )
        print(
            f"\nMost expensive interval {t['payload']['interval']['start_utc']}: {ex['payload']['explanations'][0]['reason']}"
        )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-15"))
