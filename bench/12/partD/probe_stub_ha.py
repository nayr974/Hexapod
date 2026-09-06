"""Task 12 Part D: the Home Assistant path end to end, against a stub server.

    uv run python bench/12/partD/probe_stub_ha.py | tee bench/12/partD/01-stub-ha.txt

Home Assistant has no credentials on gx10-1 (`00-live-probe.txt`), so this is
the record that the *reachable* half of the shape works: the probe answers, the
family registers, a read and a service call go out with the bearer header, the
server goes away, the family is withdrawn, and the Self block picks up the
sentence. It is the same code path the real house would take; only the
transport is a stub (`httpx.MockTransport`).

Nothing here touches the network, the live store, or any env file.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "brain" / "src"))

import httpx  # noqa: E402

from brain.context.blocks import SELF_LINES, render_self  # noqa: E402
from brain.integrations import IntegrationRunner  # noqa: E402
from brain.integrations import home_assistant as ha  # noqa: E402
from brain.integrations.secrets import IntegrationEnv  # noqa: E402
from brain.store import Store  # noqa: E402
from brain.tools import ToolRegistry  # noqa: E402

TOKEN = "llat_this_is_a_stub_token_and_must_never_appear_below"

STATES = [
    {"entity_id": "light.kitchen", "state": "off",
     "attributes": {"friendly_name": "Kitchen"},
     "last_changed": "2026-09-06T14:00:00+00:00"},
    {"entity_id": "sensor.kitchen_temperature", "state": "21.4",
     "attributes": {"friendly_name": "Kitchen temperature",
                    "unit_of_measurement": "°C"},
     "last_changed": "2026-09-06T14:30:00+00:00"},
    {"entity_id": "automation.wake_up", "state": "on", "attributes": {}},
]
AREAS = [{"area_id": "kitchen", "name": "Kitchen", "entities": 4}]


class Stub:
    up = True
    calls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.method} {request.url.path}")
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            return httpx.Response(401, json={"message": "Unauthorized"})
        path = request.url.path
        if path == "/api/":
            if not self.up:
                return httpx.Response(502, json={"message": "down"})
            return httpx.Response(200, json={"message": "API running."})
        if path == "/api/states":
            return httpx.Response(200, json=STATES)
        if path.startswith("/api/states/"):
            wanted = path.rsplit("/", 1)[1]
            for row in STATES:
                if row["entity_id"] == wanted:
                    return httpx.Response(200, json=row)
            return httpx.Response(404, json={"message": "Entity not found."})
        if path == "/api/template":
            return httpx.Response(200, text=json.dumps(AREAS))
        if path.startswith("/api/services/"):
            return httpx.Response(200, json=[{"entity_id": "light.kitchen",
                                              "state": "on", "attributes": {}}])
        return httpx.Response(404, json={"message": "Not found"})


def stamp() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


async def call(registry: ToolRegistry, name: str, args: dict) -> None:
    result = await registry.execute(name, json.dumps(args))
    body = json.dumps(result.result, sort_keys=True)
    print(f"  {name}({json.dumps(args, sort_keys=True)}) -> {body[:400]}  [{result.ms} ms]")


async def main() -> int:
    print(f"# task 12 Part D, home_assistant against a stub server, {stamp()}")
    print()
    stub = Stub()
    env = IntegrationEnv({"HA_URL": "https://ha.lan", "HA_TOKEN": TOKEN},
                         path="(stub)", exists=True, mode=0o600)
    with tempfile.TemporaryDirectory(prefix="hexapod-partD-ha-") as tmp:
        store = Store.open(pathlib.Path(tmp) / "probe.db")
        registry = ToolRegistry()
        integration = ha.build(env, transport=httpx.MockTransport(stub))
        runner = IntegrationRunner(integration, registry=registry, store=store)

        print("## probe 1 (the server is up)")
        status = await runner.probe_once()
        print(f"  reachable={status.reachable} detail={status.detail!r} "
              f"next probe in {status.next_probe_s:g} s")
        print(f"  registry families: {registry.families()}")
        print(f"  registry tools:    {registry.names()}")
        print(f"  read-only:         "
              f"{tuple(t.name for t in registry if t.read_only)}")
        print()

        print("## the four tools, through the registry (the loop's own path)")
        await call(registry, "ha_list_areas", {})
        await call(registry, "ha_list_entities", {"domain": "light"})
        await call(registry, "ha_get_state", {"entity_id": "sensor.kitchen_temperature"})
        await call(registry, "ha_call_service",
                   {"domain": "light", "service": "turn_on",
                    "entity_id": "light.kitchen", "brightness_pct": 40})
        print()

        print("## what the strict schema refuses, before anything is sent")
        sent = len(stub.calls)
        await call(registry, "ha_call_service",
                   {"domain": "lock", "service": "turn_on", "entity_id": "lock.front"})
        await call(registry, "ha_call_service",
                   {"domain": "light", "service": "turn_on", "entity_id": "switch.kettle"})
        await call(registry, "ha_get_state", {"entity_id": "../../api/config"})
        await call(registry, "ha_list_entities", {"domain": "shell_command"})
        print(f"  HTTP requests made by those four calls: {len(stub.calls) - sent}")
        print()

        print("## probe 2 (the server goes away)")
        stub.up = False
        status = await runner.probe_once()
        print(f"  reachable={status.reachable} last_error={status.last_error!r} "
              f"next probe in {status.next_probe_s:g} s")
        print(f"  registry families: {registry.families()}")
        print(f"  registry specs:    {registry.specs()!r}")
        result = await registry.execute("ha_call_service", "{}")
        print(f"  a call the model had already decided on -> {result.result}")
        print()

        print("## the Self block")
        rows = {key: None for key, _ in SELF_LINES}
        row = store.get("state", "integration.home_assistant")
        rows["integration.home_assistant"] = row["json"]
        for line in render_self(rows, now=_dt.datetime.now().timestamp()).splitlines():
            print("  " + line)
        print()

        print("## probe 3 (it comes back)")
        stub.up = True
        status = await runner.probe_once()
        print(f"  reachable={status.reachable} registry tools: {registry.names()}")
        print()

        print("## every HTTP request this run made")
        for line in stub.calls:
            print("  " + line)
        print()
        blob = json.dumps(
            {"rows": [dict(r) for r in store.query("state")],
             "ledger": [dict(r) for r in store.query("ledger")]},
            default=str,
        )
        print(f"## the token appears in the store rows: {TOKEN in blob}")
        await integration.aclose()
        store.close()
    print()
    print(f"# done {stamp()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
