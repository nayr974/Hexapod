"""BRIEF 697c (1): a line to him is embedded at its minting, beside every open
item's line, so a repeat in other words reinforces the item it repeats.

`mind.curiosity.repeat_of` holds the rule and the bar; this is the embedding
half, which needs the gateway and so lives brain-side, as 707's
`want_taste` does. THE EMBEDDER IS 707's: bge-small-en-v1.5 in process
(`Gateway.embed`, 384 floats, CPU, one `ledger` row of tier `embed`). An open
item's line is embedded once per process (`cache`, keyed by its words and
pruned to the lines still open); the new lines in the same call.

Where it runs: loom, reverie and preoccupation (`reflective._pass_once`,
between the reply and `apply`, onto the pass's `lines`), and the inner
life's WONDER lines (`inner_life`, before `apply_effects`). No vector (no
gateway, a failure, a deadline) is no repeat judged: the line mints as
before. Never raises.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from mind import curiosity, residents

log = logging.getLogger(__name__)

EMBED_DEADLINE_S = 10.0
EMBED_PRIORITY = 1
CONSUMER = "agenda.line_repeat"


async def line_vectors(store: Any, gateway: Any, lines: Iterable[Any], *,
                       cache: dict[str, list[float]] | None = None,
                       now: float | None = None,
                       origin: str = "") -> dict[str, list[float]] | None:
    """`{words: vector}` for each line to him `to_him_line` keeps among
    `lines`, and for every open item's line; None with no line to judge, no
    gateway or on any failure."""
    import asyncio
    import time

    kept = []
    for value in lines:
        #: BRIEF 740 (2): by the minting faculty's own rule (`origin`).
        line, _why = residents.to_him_line(value, origin=origin)
        if line and line not in kept:
            kept.append(line)
    embed = getattr(gateway, "embed", None)
    if not kept or embed is None:
        return None
    at = time.time() if now is None else now
    try:
        held = await asyncio.to_thread(curiosity.open_lines, store, at)
        memo = cache if cache is not None else {}
        for gone in [k for k in memo if k not in held and k not in kept]:
            del memo[gone]
        todo = [t for t in [*kept, *held] if t not in memo]
        if todo:
            got = await embed(todo, deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
                              tags={"consumer": CONSUMER})
            for text, vector in zip(todo, got or (), strict=False):
                memo[text] = [float(x) for x in vector]
        return {t: memo[t] for t in [*kept, *held] if t in memo}
    except Exception:  # noqa: BLE001 - a repeat unjudged never costs the line
        log.warning("line repeat: the lines were not embedded", exc_info=True)
        return None


__all__ = ["CONSUMER", "line_vectors"]
