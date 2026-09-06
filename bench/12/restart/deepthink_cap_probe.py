"""deep_think's wall cap, forced: `bench/12/partC/live_tools.py deep_think`
with the whole gateway ledger printed instead of its last row.

    BRAIN_DEEP_THINK_WALL_S=20 uv run python bench/12/restart/deepthink_cap_probe.py

Why this exists rather than a restart: `BRAIN_DEEP_THINK_WALL_S` is read once,
by `ToolsConfig.from_env()` when the registry is built, so the only way to give
the RUNNING brain a 20 s wall is to restart it -- and at the time of this pass
the working tree carried another session's uncommitted edits under
`brain/src/brain/`, which that restart would have loaded. So the tool is
driven in-process, against the real Tier A through a real `ModelGateway`, with
the same `deep_think.py` the running brain holds (`git diff` on that file at
the time was one added `expected_s=` kwarg on the `Tool`, no change to the cap
or salvage path).

It differs from `live_tools.py deep_think` in exactly two ways: it prints every
`model_gateway` ledger row with its tags (so the `phase=fallback` salvage
request is visible), and the ledger is the gateway's in-memory one -- nothing
is written to the store, nothing is restarted, and no socket is opened to the
robot.
"""
from __future__ import annotations

import asyncio
import datetime
import json
import time

from brain.gateway import GatewayConfig, ModelGateway
from brain.tools import ToolContext, ToolsConfig
from brain.tools import deep_think as deep_think_tool

CONFIG = ToolsConfig.from_env()
QUESTION = "Why is a robot's own unspoken draft dangerous to quote back later?"


async def main() -> None:
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    print(f"# deep_think, wall cap forced -- {now}, gx10-1")
    gateway = ModelGateway(GatewayConfig.default())
    tool = deep_think_tool.build(CONFIG)[0]
    print(f"tool               {tool.name}, timeout_s={tool.timeout_s}")
    print(f"wall_s             {CONFIG.deep_think_wall_s}")
    print(f"thinking_budget    {CONFIG.deep_think_thinking_budget}")
    print(f"max_tokens         {CONFIG.deep_think_max_tokens}")
    print(f"question           {QUESTION}")
    try:
        t0 = time.monotonic()
        result = await tool.executor(
            {"question": QUESTION},
            ToolContext(gateway=gateway, run_id="deepthink-cap-probe"),
        )
        ms = (time.monotonic() - t0) * 1000
        print(f"tool call          {ms:.1f} ms")
        print()
        print("# every model_gateway row this call produced, in order")
        for i, row in enumerate(getattr(gateway.ledger, "rows", []), 1):
            keep = {k: v for k, v in row.items() if v not in (None, {}, "")}
            print(f"  ({i}) " + " ".join(f"{k}={v}" for k, v in keep.items()))
        print()
        print("# the tool result")
        print(json.dumps({k: (v if k != "answer" else str(v)[:600])
                          for k, v in result.items()}, indent=2))
    finally:
        await gateway.aclose()


asyncio.run(main())
