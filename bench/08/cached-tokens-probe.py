#!/usr/bin/env python3
"""The cached_tokens probe recorded at the end of bench/08/gateway-live.txt.

Sends one identical 2,220-token prompt to Tier A twice through the model
gateway and prints the `usage` block of each, to show that
`usage.prompt_tokens_details.cached_tokens` reaches `UsageDelta`. Task 08
Part B; run with `uv run python bench/08/cached-tokens-probe.py`.
"""

import asyncio
import time

from brain.gateway import ModelGateway, TextDelta, TurnRequest, UsageDelta

PREFIX = "You are a robot with a long standing-order document. " * 200


async def main() -> None:
    async with ModelGateway() as gw:
        for i in range(2):
            req = TurnRequest(
                tier="a",
                priority=0,
                deadline_s=30.0,
                prefix_id="cache-probe",
                messages=[
                    {"role": "system", "content": PREFIX},
                    {"role": "user", "content": "Say hi."},
                ],
                max_tokens=20,
                temperature=0.0,
            )
            started = time.monotonic()
            ttft = None
            usage = None
            async for delta in gw.stream_turn(req):
                if isinstance(delta, TextDelta) and ttft is None:
                    ttft = time.monotonic() - started
                if isinstance(delta, UsageDelta):
                    usage = delta
            print(
                f"call {i}: ttft={ttft:.3f} prompt={usage.prompt_tokens} "
                f"cached={usage.cached_tokens} completion={usage.completion_tokens}"
            )


if __name__ == "__main__":
    asyncio.run(main())
