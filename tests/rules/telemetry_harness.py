"""BRIEF 573: `brain.body.dispatch`, and then the telemetry's writes made.

From the loop the body telemetry hands every store write to its own worker
thread (`BodyTelemetry._write`), so a frame returns before its row lands; a
test that reads the row back after `dispatch` waits for those writes first
(`BodyTelemetry.flush`, off the loop). Nothing else differs from the real
`dispatch`.
"""

from __future__ import annotations

import asyncio
from typing import Any

from brain.body import dispatch as _dispatch


async def dispatch(*args: Any, telemetry: Any = None, **kwargs: Any) -> Any:
    out = await _dispatch(*args, telemetry=telemetry, **kwargs)
    flush = getattr(telemetry, "flush", None)
    if callable(flush):
        assert await asyncio.to_thread(flush), "the telemetry's writes did not land"
    return out
