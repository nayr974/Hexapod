"""BRIEF 716 (a): a spoken line's subject is its meaning -- the embedding half.

`mind.subject` holds the rule, the bar (`MEANING_BAR`) and the table
(`MEANING_STATE`); this is the half that needs the gateway, so it lives
brain-side, as 707's `want_taste` and 697c's `line_repeat` do. THE EMBEDDER
IS 707's: bge-small-en-v1.5 in process (`Gateway.embed`, 384 floats, CPU).

WHAT IS EMBEDDED, OFF THE VOICE PATH: on the inner life's minute tick, after
707's `taste_new`, each robot line of the live session inside the subject
term's look-back (`subject.read_turns`, the gate's own population) and each
open agenda item's own line (`subject.item_line`: its record's note, else its
event, else its subject). A text is embedded once per process (`_MEMO`, by its
words, pruned to what is still read), at most `EMBED_BATCH` new texts a tick.
A text with no content word (`subject.words` empty: "Hey Ryan.") is never
matched. The pairs at or over `subject.MEANING_BAR` are written as
`{items: {ref: [turn ids]}}`; the gate reads them ahead of its tick and the
settle reads them for a rebuke's neighbours. No vector (no gateway, a failure,
a deadline) is no meaning match: the words matcher still applies. Never raises.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from mind.candidates import ref_for
from mind.common import read_state, write_state

from mind import agenda, subject

log = logging.getLogger(__name__)

WRITER = "brain.said_meaning"
CONSUMER = "subject.said_meaning"
EMBED_BATCH = 128
EMBED_DEADLINE_S = 10.0
EMBED_PRIORITY = 1
#: The process's vectors, by text.
_MEMO: dict[str, list[float]] = {}


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    num = sum(float(x) * float(y) for x, y in zip(a, b, strict=False))
    den = (sum(float(x) * float(x) for x in a) * sum(float(y) * float(y) for y in b)) ** 0.5
    return num / den if den else 0.0


def gather(store: Any, *, now: float) -> tuple[list[tuple[int, str]], list[tuple[str, str]]]:
    """`([(turn id, line)], [(item ref, its line)])`, each with content words.
    Reads only (on a worker thread)."""
    from mind.interests import live_session

    lines = []
    for turn in subject.read_turns(store, now=now, session=live_session()):
        text = str(turn.get("text") or "")
        if turn.get("role") == subject.ROLE_ROBOT and subject.words(text):
            lines.append((int(turn["id"]), text))
    items = []
    for row in (read_state(store, agenda.STATE) or {}).get("items") or ():
        if not isinstance(row, Mapping) or not row.get("id"):
            continue
        text = subject.item_line(store, row)
        if text and subject.words(text):
            items.append((ref_for(row["id"]), text))
    return lines, items


def table(lines: Sequence[tuple[int, str]], items: Sequence[tuple[str, str]],
          vectors: Mapping[str, Sequence[float]], *,
          bar: float = subject.MEANING_BAR) -> dict[str, list[int]]:
    """`{ref: [turn ids]}`: each item's lines at or over the bar. Pure.
    BRIEF 796: each vector's norm is taken once, not once per pair; the tick
    runs this on a worker thread (it held the loop 1.0 to 1.7 s a minute)."""
    norms: dict[str, float] = {}

    def norm(text: str) -> float:
        got = norms.get(text)
        if got is None:
            got = norms[text] = sum(float(x) * float(x) for x in vectors[text]) ** 0.5
        return got

    held = [(ident, line) for ident, line in lines if vectors.get(line) and norm(line)]
    out: dict[str, list[int]] = {}
    for ref, text in items:
        mine = vectors.get(text)
        if not mine or not norm(text):
            continue
        near = [ident for ident, line in held
                if sum(float(x) * float(y) for x, y in zip(mine, vectors[line], strict=False))
                / (norm(text) * norm(line)) >= bar]
        if near:
            out[ref] = sorted(near)
    return out


async def tick(store: Any, gateway: Any, *, now: float) -> dict[str, Any]:
    """THE TICK: embed what is new, then write the table if it moved. Every
    store read and write, and the table (796), is off the loop. Never raises."""
    out: dict[str, Any] = {"embedded": 0, "items": 0, "error": None}
    try:
        embed = getattr(gateway, "embed", None)
        lines, items = await asyncio.to_thread(gather, store, now=now)
        wanted = {t for _, t in lines} | {t for _, t in items}
        for gone in [t for t in _MEMO if t not in wanted]:
            del _MEMO[gone]
        todo = [t for t in wanted if t not in _MEMO][:EMBED_BATCH]
        if todo and embed is not None:
            from ..scheduler.hold import wait_to_start

            await wait_to_start(getattr(gateway, "ambient_hold", None))
            got = await embed(todo, deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
                              tags={"consumer": CONSUMER})
            for text, vector in zip(todo, got or (), strict=False):
                _MEMO[text] = [float(x) for x in vector]
            out["embedded"] = len(todo)
        found = await asyncio.to_thread(table, lines, items, dict(_MEMO))
        out["items"] = len(found)
        await asyncio.to_thread(_write, store, found, now)
    except Exception as exc:  # noqa: BLE001 - a meaning unread never costs the tick
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("said meaning: the tick did not finish (%s)", exc)
    return out


def _write(store: Any, found: Mapping[str, list[int]], now: float) -> bool:
    held = read_state(store, subject.MEANING_STATE) or {}
    if held.get(subject.MEANING_ITEMS_KEY) == dict(found):
        return False
    write_state(store, subject.MEANING_STATE,
                {subject.MEANING_ITEMS_KEY: dict(found), "bar": subject.MEANING_BAR,
                 "at": round(float(now), 3)}, writer=WRITER)
    return True


__all__ = ["CONSUMER", "EMBED_BATCH", "gather", "table", "tick"]
