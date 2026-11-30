"""BRIEF 707 (2): a want with no record is tasted by its opinions, by meaning,
WHEN IT IS MADE -- never at the gate.

`mind.spent` holds the rule and the arithmetic; this is the embedding half,
which needs the gateway and so lives brain-side, as the notice's does.

THE EMBEDDER AND THE INDEX ARE RECALL'S AND THE NOTICE'S: bge-small-en-v1.5 in
process (`Gateway.embed`: 384 floats, onnxruntime on two CPU threads, about 7
ms a short phrase on gx10-2, no engine, one `ledger` row of tier `embed`), and
sqlite-vec's `scene_vectors` (migration 0027), under its own `kind`
(`KIND_OPINION`). The notice reads that table by `kind` (`event`, `doing`,
`said`), so an opinion's vector is never its neighbour. Each opinion target is
embedded ONCE (the keys embedded are kept on `spent.STATE`, so a tick reads no
vec0 scan); 306 targets are about 2.3 s of one CPU thread, spread over the
first ticks `EMBED_BATCH` at a time.

WHERE A SUBJECT IS EMBEDDED, all at its making:

* a NOTICE: its EVENT line is already embedded to measure its novelty
  (`notice.offer_notice`), and that vector is the reading's (`note_vector`);
* a CONNECT: the subconscious embeds the thought before it files it and
  reads it once the item is offered (`subconscious`);
* every other want with no record (a ritual's greeting, the night's note, an
  expectation, an afterthought): the inner life's tick, the minute after it
  is made (`taste_new`), batched with any opinion not yet embedded.

A reading is kept under the item's opaque ref (`candidates.ref_for`), so the
gate finds it by the candidate's own join; a ref no longer on the agenda is
dropped at the next tick.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from mind.common import cas_row, read_state

from mind import spent

log = logging.getLogger(__name__)

WRITER = spent.WRITER
OPINIONS_STATE = "mind.opinions"
KIND_OPINION = "opinion"
SOURCE_TABLE = "state"
#: The keys of `mind.opinions` already embedded, on `spent.STATE`.
EMBEDDED_KEY = "opinion_keys"
#: How many nearest opinions are read, so one forgotten opinion's vector
#: does not hide the next nearest held one.
NEAREST_K = 5
EMBED_BATCH = 64
EMBED_DEADLINE_S = 10.0
EMBED_PRIORITY = 1
CONSUMER = "taste.opinions"


def opinions(store: Any) -> dict[str, Any]:
    return spent.opinions_of(read_state(store, OPINIONS_STATE))


def _state(store: Any) -> dict[str, Any]:
    return dict(read_state(store, spent.STATE) or {})


def missing(store: Any, held: Mapping[str, Any] | None = None) -> list[tuple[str, str]]:
    """`(key, target text)` for each held opinion not yet embedded."""
    from . import notice

    if not notice.available(store):
        return []
    done = set(_state(store).get(EMBEDDED_KEY) or ())
    held = opinions(store) if held is None else held
    return [(k, str(v.get("target") or k)) for k, v in held.items() if k not in done]


def remember(store: Any, rows: Sequence[tuple[str, str]],
             vectors: Sequence[Sequence[float]]) -> int:
    """Write each opinion's vector and mark its key embedded."""
    from . import notice

    wrote: list[str] = []
    for (key, _text), vector in zip(rows, vectors, strict=False):
        store.append(notice.VECTORS, {"embedding": list(vector), "kind": KIND_OPINION,
                                      "source_table": SOURCE_TABLE, "source_id": 0,
                                      "text": key}, writer=WRITER)
        wrote.append(key)
    if wrote:
        def change(row: dict[str, Any] | None) -> dict[str, Any]:
            out = dict(row or {})
            out[EMBEDDED_KEY] = sorted({*(out.get(EMBEDDED_KEY) or ()), *wrote})
            return out

        cas_row(store, spent.STATE, change, writer=WRITER)
    return len(wrote)


def nearest(store: Any, vector: Sequence[float],
            held: Mapping[str, Any]) -> tuple[str, float] | None:
    """The nearest HELD opinion to `vector`: `(its key, cosine)`, or None."""
    from . import notice

    rows = store.read_sql(
        f"SELECT text, distance FROM {notice.VECTORS} WHERE embedding MATCH ? "
        "AND k = ? AND kind = ? ORDER BY distance",
        (notice._serialize(vector), NEAREST_K, KIND_OPINION))
    for row in rows:
        key = str(row["text"] or "")
        if key in held:
            return key, 1.0 - float(row["distance"])
    return None


def note(store: Any, ref: str, reading: Mapping[str, Any], *, now: float) -> bool:
    """Keep one want's reading under its ref."""
    if not ref:
        return False

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        held = dict(out.get(spent.READINGS_KEY) or {})
        held[ref] = {**dict(reading), "at": round(float(now), 3)}
        out[spent.READINGS_KEY] = held
        return out

    return cas_row(store, spent.STATE, change, writer=WRITER) is not None


def note_vector(store: Any, ref: str, vector: Sequence[float] | None, *,
                now: float) -> dict[str, Any] | None:
    """A want made with its subject's vector in hand (a notice, a connect):
    its opinion reading, kept. None (and nothing kept, so the tick measures
    it) while an opinion is still to be embedded. Never raises."""
    try:
        if not ref or not vector:
            return None
        held = opinions(store)
        if missing(store, held):
            return None
        reading = spent.opinion_reading(nearest(store, vector, held), held)
        note(store, ref, reading, now=now)
        return reading
    except Exception:  # noqa: BLE001 - a taste never costs the want
        log.warning("want taste: the reading was not made", exc_info=True)
        return None


def unmeasured(store: Any) -> list[tuple[str, str]]:
    """`(ref, subject)` for each agenda item with no record and no reading;
    and the agenda's refs, for the prune."""
    from mind.candidates import ref_for

    from mind import agenda

    items = list(agenda.load(store).get("items") or ())
    done = dict(_state(store).get(spent.READINGS_KEY) or {})
    out = []
    for row in items:
        if not isinstance(row, Mapping) or spent.record_of({}, row) is not None:
            continue
        ref = ref_for(row.get("id"))
        text = str(row.get("event_text") or row.get("subject") or "").strip()
        if ref and text and ref not in done:
            out.append((ref, text))
    return out


def prune(store: Any) -> int:
    """Drop the readings of refs no longer on the agenda."""
    from mind.candidates import ref_for

    from mind import agenda

    live = {ref_for(r.get("id")) for r in agenda.load(store).get("items") or ()
            if isinstance(r, Mapping)}
    gone: list[str] = []

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        out = dict(row or {})
        held = dict(out.get(spent.READINGS_KEY) or {})
        gone[:] = [k for k in held if k not in live]
        if not gone:
            return None
        out[spent.READINGS_KEY] = {k: v for k, v in held.items() if k in live}
        return out

    cas_row(store, spent.STATE, change, writer=WRITER)
    return len(gone)


async def taste_new(store: Any, gateway: Any, *, now: float) -> dict[str, Any]:
    """THE TICK: embed what opinions are not yet embedded, then each new want
    with no record, and keep its reading. Every store read and write is off
    the loop. Never raises."""
    out: dict[str, Any] = {"opinions": 0, "tasted": 0, "pruned": 0, "error": None}
    try:
        embed = getattr(gateway, "embed", None)
        held = await asyncio.to_thread(opinions, store)
        todo = await asyncio.to_thread(missing, store, held)
        wants = [] if todo else await asyncio.to_thread(unmeasured, store)
        texts = [t for _, t in todo[:EMBED_BATCH]] or [t for _, t in wants[:EMBED_BATCH]]
        if texts and embed is not None:
            from ..scheduler.hold import wait_to_start

            await wait_to_start(getattr(gateway, "ambient_hold", None))
            vectors = list(await embed(texts, deadline_s=EMBED_DEADLINE_S,
                                       priority=EMBED_PRIORITY, tags={"consumer": CONSUMER}))
            if todo:
                out["opinions"] = await asyncio.to_thread(remember, store,
                                                          todo[:EMBED_BATCH], vectors)
            else:
                for (ref, _text), vector in zip(wants, vectors, strict=False):
                    got = await asyncio.to_thread(note_vector, store, ref, vector, now=now)
                    out["tasted"] += got is not None
        out["pruned"] = await asyncio.to_thread(prune, store)
    except Exception as exc:  # noqa: BLE001 - a taste never costs the tick
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("want taste: the tick did not finish (%s)", exc)
    return out


__all__ = ["CONSUMER", "EMBEDDED_KEY", "KIND_OPINION", "OPINIONS_STATE", "missing", "nearest",
           "note", "note_vector", "opinions", "prune", "remember", "taste_new", "unmeasured"]
