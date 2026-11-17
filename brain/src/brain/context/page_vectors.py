"""Topic pages: one vector per rebuilt card (topics-design-draft 3.4).

The nightly pass runs in a `mind` child that does not import `brain`, so the
embed is this small brain-side job, run after the window: for each live page
whose card is newer than its vector, one embed of its summary and known
lines, then `mind.page_links.propose` over the vectors.

**THE VECTORS ARE NOT WRITTEN TO THE `embeddings` TABLE.** The turn's own
vector leg (`recall._vector_leg`) takes its nearest three with no filter and
`_scope_to_session` then drops, with a WARNING, any hit that is not a turn
or a ledger row; page vectors in that table would take some of those three
places and be thrown away. So each page's vector is kept in its own `state`
row (`mind.page_vector.<id>`) and compared in plain code: tens to hundreds of
pages need no index, and automatic recall is untouched by construction.

A vector only ever PROPOSES a link. Nothing here files a row or merges a page.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import Any

from mind import page_cards as mind_cards
from mind import page_links as mind_links
from mind import pages as mind_pages

log = logging.getLogger("brain.context.page_vectors")

WRITER = "brain.context.page_vectors"
#: NOT under `mind.page.`: `pages.all_pages` reads that prefix as page rows.
VECTOR_PREFIX = "mind.page_vector."
CONSUMER = "pages.embed"
#: The vector's width (`embeddings` is `FLOAT[384]`, bge-small).
DIMENSIONS = 384


def vector_key(pid: str) -> str:
    return f"{VECTOR_PREFIX}{pid}"


def vector_text(page: Mapping[str, Any]) -> str:
    """What is embedded: the card's summary and its known lines."""
    lines = [mind_cards.summary_of(page) or mind_cards.gist_of(page)]
    lines += [str(k.get("text") or "") for k in (page.get("known") or ())
              if isinstance(k, Mapping)]
    return "\n".join(line for line in lines if line.strip())


def _row(store: Any, pid: str) -> dict[str, Any] | None:
    try:
        got = store.get("state", vector_key(pid))
    except Exception:  # noqa: BLE001
        return None
    payload = (got or {}).get("json")
    return payload if isinstance(payload, dict) else None


def stale(store: Any) -> list[tuple[str, str, str]]:
    """`(page id, text, card_at)` for each live carded page whose card is
    newer than its vector."""
    out = []
    for page in mind_pages.all_pages(store):
        if not mind_links.live(page) or not mind_cards.has_card(page):
            continue
        text = vector_text(page)
        held = _row(store, str(page["id"]))
        if text and (held is None or held.get("card_at") != page.get("card_at")):
            out.append((str(page["id"]), text, str(page.get("card_at") or "")))
    return out


def vectors(store: Any) -> dict[str, list[float]]:
    """Every live page's current vector, by page id."""
    out: dict[str, list[float]] = {}
    for page in mind_pages.all_pages(store):
        if not mind_links.live(page):
            continue
        held = _row(store, str(page["id"]))
        vector = (held or {}).get("vector")
        if isinstance(vector, list) and len(vector) == DIMENSIONS:
            out[str(page["id"])] = [float(x) for x in vector]
    return out


def _write(store: Any, rows: list[tuple[str, str, str]], made: list[list[float]],
           now: float) -> int:
    wrote = 0
    for (pid, text, card_at), vector in zip(rows, made, strict=False):
        if len(vector) != DIMENSIONS:
            continue
        store.set("state", vector_key(pid), {"json": {
            "page": pid, "card_at": card_at, "chars": len(text), "at": now,
            "vector": [float(x) for x in vector]}}, writer=WRITER)
        wrote += 1
    return wrote


async def embed_pages(store: Any, gateway: Any, *, now: float | None = None) -> dict[str, Any]:
    """The job: embed what is stale, then propose links over every vector.
    Every store read and write is off the loop. Never raises."""
    stamp = time.time() if now is None else float(now)
    out: dict[str, Any] = {"embedded": 0, "proposed": [], "error": None}
    try:
        rows = await asyncio.to_thread(stale, store)
        if rows and gateway is not None:
            made = await gateway.embed([text for _, text, _ in rows],
                                       tags={"consumer": CONSUMER})
            out["embedded"] = await asyncio.to_thread(_write, store, rows, list(made), stamp)
        held = await asyncio.to_thread(vectors, store)
        if len(held) >= 2:
            proposed = await asyncio.to_thread(mind_links.propose, store, held, now=stamp)
            out["proposed"] = [list(p) for p in proposed]
    except Exception as exc:  # noqa: BLE001 - never worth the window
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("page vectors: the job did not finish (%s)", exc)
    return out


__all__ = ["CONSUMER", "DIMENSIONS", "VECTOR_PREFIX", "embed_pages", "stale",
           "vector_key", "vector_text", "vectors"]
