"""344: the deliberation's bench -- the REAL reflective harness, the REAL client.

Shared by `test_344_music_is_reached_for_not_executed.py` and by the 318 and
343 files, whose music arms now reach music the way the robot does: restless,
asked, answered.

**EXACTLY ONE THING IS A DOUBLE, AND IT IS THE SOCKET** (brief 332's method,
and 320's lesson: a hand-written `complete_json` written beside the client is
faithful to the level above and blind to the level below). `engine()` is an
`httpx.MockTransport` handed to a REAL `ModelGateway` through its own
`transport=` seam, so the request body, the `response_format` json_schema and
`_parse_json` are production code, and the faculty runs through the REAL
`ReflectiveJobs.run_relief` -> `_pass_once` (knob, refractory, the speech hold,
the attempt stamp, the outcome counters). Nothing here can reach the live Tier
B: the base URLs are `.invalid` and the transport answers every request itself.

WHAT IT LEAVES UNPROVEN: whether the LIVE model, given `relief.SYSTEM` and this
prompt, returns an object matching `relief.SCHEMA`. Only the first live pass
can settle that.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop import reflective


def engine(*replies: dict[str, Any] | None, delay_s: float = 0.0,
           refuse: bool = False, arrived: asyncio.Event | None = None,
           hold: asyncio.Event | None = None,
           ) -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    """A vLLM-shaped answer at the TRANSPORT. `sent` is every body it received.

    `delay_s` holds the answer back (the budget arm); `refuse` is a tier that
    cannot be reached at all (a connection refused, as a dead port is).
    BRIEF 971 (the 344 load flake): `arrived` is set when a request reaches
    the engine, and `hold` keeps the answer back until it is set (never, for
    an answer that does not come) -- an event, not a wall clock.
    """
    sent: list[dict[str, Any]] = []
    queue = list(replies)

    async def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        if arrived is not None:
            arrived.set()
        if refuse:
            raise httpx.ConnectError("connection refused", request=request)
        if hold is not None:
            await hold.wait()
        if delay_s:
            await asyncio.sleep(delay_s)
        payload = queue.pop(0) if queue else {}
        return httpx.Response(200, json={
            "id": "chatcmpl-344", "object": "chat.completion", "model": "fixture-b",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant",
                                     "content": json.dumps(payload)}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    return httpx.MockTransport(handle), sent


def gateway(transport: httpx.MockTransport) -> ModelGateway:
    """The real client, on `.invalid` hosts, over the scripted socket."""
    return ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
            b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b"),
        ),
        transport=transport,
    )


def wire(mind: Any, transport: httpx.MockTransport | None, *,
         config: reflective.ReflectiveConfig | None = None) -> reflective.ReflectiveJobs:
    """Give a loop (or a loop's stand-in) its reflective faculties and client.

    The production wiring is `register_jobs` leaving `ReflectiveJobs` on the
    loop as `.reflective`; this is that attribute, built the same way, with
    the dataclass default config unless an arm says otherwise.
    """
    mind.gateway = None if transport is None else gateway(transport)
    jobs = reflective.ReflectiveJobs(mind, config or reflective.ReflectiveConfig())
    mind.reflective = jobs
    return jobs


def music(query: str = "Neil Young", kind: str = "artist", *,
          why: str = "a familiar voice would settle me",
          thought: str = "I keep looking at the door; something to listen to.") -> dict[str, Any]:
    """An answer choosing music, in the schema's own shape."""
    return {"thought": thought, "choice": "music", "music_type": kind,
            "music_query": query, "why": why}


def other(choice: str, *, why: str = "I would rather turn something over",
          thought: str = "Not music; something quieter.") -> dict[str, Any]:
    """An answer choosing something that is not music."""
    return {"thought": thought, "choice": choice, "music_type": "none",
            "music_query": "", "why": why}


async def settle(task: Any) -> None:
    """Let a deliberation in flight finish, WITHOUT consuming it.

    The tick that consumes it is the next one, which is the production order;
    this only stops a test's event loop closing over a pending task.
    """
    pending = getattr(task, "_relief_task", None)
    if pending is not None and not pending.done():
        await asyncio.wait({pending})
