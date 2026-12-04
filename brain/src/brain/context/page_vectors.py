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
from collections.abc import Mapping
from typing import Any

from mind import page_cards as mind_cards
from mind import page_links as mind_links
from mind import pages as mind_pages

log = logging.getLogger("brain.context.page_vectors")

WRITER = "brain.context.page_vectors"
#: NOT under `mind.page.`: `pages.all_pages` reads that prefix as page rows.
#: BRIEF 550: the one spelling is `mind.pages`'s, which clears a forgotten
#: page's vector at the forget.
VECTOR_PREFIX = mind_pages.VECTOR_PREFIX
CONSUMER = "pages.embed"
#: The vector's width (`embeddings` is `FLOAT[384]`, bge-small).
DIMENSIONS = 384
#: BRIEF 548: the embed is capped, like every call inside the window's wall.
#: At most this many cards a night (the oldest card first; the rest are
#: stale tomorrow), and the caller stops waiting after this long
#: (`Gateway.embed`'s own `deadline_s`). bge-small is about 3 ms a text in
#: process (`recall.py`), so a full batch is well under a second; the
#: deadline only bounds a wedged embedder.
EMBED_BATCH_MAX = 64
EMBED_DEADLINE_S = 30.0
#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
EMBED_PRIORITY = 2


def vector_key(pid: str) -> str:
    return mind_pages.vector_key(pid)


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
    newer than its vector, the oldest card first."""
    out = []
    for page in mind_pages.all_pages(store):
        if not mind_links.live(page) or not mind_cards.has_card(page):
            continue
        text = vector_text(page)
        held = _row(store, str(page["id"]))
        if text and (held is None or held.get("card_at") != page.get("card_at")):
            out.append((str(page["id"]), text, str(page.get("card_at") or "")))
    return sorted(out, key=lambda r: (r[2], r[0]))


def clear_forgotten(store: Any, *, now: float) -> int:
    """BRIEF 548, 3.5: a forgotten page's vector (made from its card's words)
    is not kept: its row is written over with no vector. Returns how many."""
    cleared = 0
    for page in mind_pages.all_pages(store):
        if not page.get("forgotten"):
            continue
        held = _row(store, str(page["id"]))
        if held is not None and held.get("vector") is not None:
            store.set("state", vector_key(str(page["id"])), {"json": {
                "page": str(page["id"]), "card_at": None, "at": now, "vector": None,
                "cleared": "forgotten"}}, writer=WRITER)
            cleared += 1
    return cleared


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
        #: BRIEF 550: the cards were read before the embed call; a page
        #: forgotten (or merged away) since gets no vector from its old words.
        #: A forget landing between this read and the set is cleared at the
        #: next window (`clear_forgotten`).
        if not mind_links.live(mind_pages.load_page(store, pid)):
            continue
        store.set("state", vector_key(pid), {"json": {
            "page": pid, "card_at": card_at, "chars": len(text), "at": now,
            "vector": [float(x) for x in vector]}}, writer=WRITER)
        wrote += 1
    return wrote


async def embed_pages(store: Any, gateway: Any, *, now: float) -> dict[str, Any]:
    """The job: embed what is stale (at most `EMBED_BATCH_MAX`, inside
    `EMBED_DEADLINE_S`), then propose links over every vector. `now` is the
    window's clock (BRIEF 548: the draft read the wall clock). Every store
    read and write is off the loop. Never raises."""
    stamp = float(now)
    out: dict[str, Any] = {"embedded": 0, "proposed": [], "error": None, "left": 0,
                           "cleared": 0, "withdrawn": 0}
    try:
        out["cleared"] = await asyncio.to_thread(clear_forgotten, store, now=stamp)
        #: BRIEF 772b: every night, a pending proposal to a page that is not
        #: live (merged, forgotten, absent) is withdrawn before any proposing.
        out["withdrawn"] = await asyncio.to_thread(mind_links.withdraw_not_live, store,
                                                   now=stamp)
        rows = await asyncio.to_thread(stale, store)
        rows, out["left"] = rows[:EMBED_BATCH_MAX], max(0, len(rows) - EMBED_BATCH_MAX)
        if rows and gateway is not None:
            #: BRIEF 599 (decision 216): the batch does not start while a reply
            #: is coming or being spoken. BRIEF 600: and one in flight is split
            #: at the hold, the rest made after the reply (`embed_deferrable`):
            #: 1.0 s p50, 1.8 s max on gx10-1 (`pages.embed`, n=4 since 11-09).
            from ..scheduler.hold import embed_deferrable

            made = await embed_deferrable(gateway, [text for _, text, _ in rows],
                                          f"embed:{CONSUMER}",
                                          deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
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


__all__ = ["CONSUMER", "DIMENSIONS", "EMBED_BATCH_MAX", "EMBED_DEADLINE_S", "EMBED_PRIORITY",
           "VECTOR_PREFIX", "clear_forgotten", "embed_pages", "stale",
           "vector_key", "vector_text", "vectors"]
