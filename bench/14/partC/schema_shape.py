"""Why the appraiser's JSON schema requires five fields and not nine.

One brief, four requests, on the live Tier A. Records the latency and the
object each schema shape produced. See `brain/mind_loop/appraise.py:SCHEMA`.

    uv run python bench/14/partC/schema_shape.py
"""

from __future__ import annotations

import asyncio
import time

from brain.gateway import CompletionRequest, GatewayConfig, JsonRequest, ModelGateway, TierConfig
from brain.mind_loop.appraise import SCHEMA, load_prompt

BRIEF = (
    "NOW: Ryan present [local_time 14:02]\n"
    "RECENT: nothing notable\n"
    "ME: mood=content (v+0.3/a+0.0), restlessness=low\n"
    "TIME: Sun 14:02"
)
NINE = {**SCHEMA, "required": sorted(SCHEMA["properties"])}


async def main() -> None:
    prompt = load_prompt("prompts")
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": BRIEF + "\n\nRespond with ONLY the JSON."},
    ]
    gateway = ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url="http://127.0.0.1:8000", served_model_name="tier-a"),
            b=TierConfig(base_url="http://127.0.0.1:8004", served_model_name="tier-b"),
        )
    )
    for label in ("no-schema-1", "no-schema-2"):
        t = time.monotonic()
        reply = await gateway.complete(
            CompletionRequest(
                tier="a", priority=1, deadline_s=60, messages=messages,
                max_tokens=90, temperature=0.3,
            )
        )
        print(f"{label}: {(time.monotonic() - t) * 1000:.0f} ms {reply.usage} {reply.text!r}")
    for label, schema in (("nine-required", NINE), ("five-required", SCHEMA),
                          ("five-required-2", SCHEMA)):
        t = time.monotonic()
        got = await gateway.complete_json(
            JsonRequest(
                tier="a", priority=1, deadline_s=60, messages=messages, schema=schema,
                schema_name="appraisal", max_tokens=90, temperature=0.3,
            )
        )
        print(f"{label}: {(time.monotonic() - t) * 1000:.0f} ms -> {got}")
    await gateway.aclose()


if __name__ == "__main__":
    asyncio.run(main())
