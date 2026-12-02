"""BRIEF 592: what is very new to its eyes is a want to speak.

Ryan, decision 211: "This was kind of the intention of a novelty measure in
the original RRRobot design for the VLM. Something very novel could break the
pressure to speak up about it."

WHERE A NOTICE STOPPED. An emitted `sev_event` reached the room block, the
binds, and -- at SEV's own ring novelty of 0.6 or more -- the scene trigger,
whose pass could write a REACT line; on gx10-1 from 11-17 to 11-22 no pass
did, so nothing the robot saw ever became an item the decider could speak.

THE MEASURE IS BY MEANING (planning's ruling (b) on the first build, which
counted words: "Lifts the smartphone" scored 0.82 for new wording of an
everyday act). Each notice is embedded with recall's own embedder (bge-small,
`Gateway.embed`) and compared with the vectors of EVERY stored scene and every
line the robot has said aloud (`scene_vectors`, migration 0027). Its novelty
falls with its nearest neighbours: the mean cosine `c` of the `NEIGHBOURS`
nearest, against the cosine of two unrelated stored scenes
(`UNRELATED_COSINE`):

    novelty = clamp((1 - c) / (1 - UNRELATED_COSINE), 0, 1)

so an act already seen in any wording sits beside its earlier wordings and is
near nothing, and a thing seen five times is familiar.

WHAT IS SEEN OVER WHAT IS DONE. The describe has no separate list of what is
seen (its prompt: "Don't describe decor"); it writes two lines, DOING (the
standing view, which it is told to name by "the specific object/food/device")
and EVENT (what just changed). The DOING line is the nearer to the thing, so
it weighs `SEEN_WEIGHT` to the EVENT's one; an event with no DOING is its
EVENT alone. The EVENT is compared with stored events and the robot's lines,
the DOING with stored DOING lines.

THE WANT is the novelty times the agenda's own top (`VALUE_BY_ORIGIN
["notice"]`, 12), inside the design's 4-12: below the table's floor
(`agenda.DEFAULT_VALUE`, 4) a notice is no item, at the top it clears the
remark rung's cost (5, 696) and writes a `noticed` opening so the gate is asked
now. The gate is unchanged: what clears is its own arithmetic.

NOT CHANGED: rest, the mute, the nonverbal behaviour. A notice judged while
the microphone is muted is measured and remembered, and writes no item. No
counter, timer, cap or rate: `NEIGHBOURS` is how many neighbours a reading
averages, never how many notices count.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mind.common import append_ledger, iso, truncate

from mind import agenda

log = logging.getLogger(__name__)

WRITER = "mind.notice"
#: The inner life's own ledger source: the notice is judged on its tick.
LEDGER_SOURCE = "route"
EVENT = "mind.notice"
ORIGIN = "notice"
#: The opening's `detector`, so a census can tell it from the subconscious's.
DETECTOR = "notice"
VECTORS = "scene_vectors"
KIND_EVENT = "event"
KIND_DOING = "doing"
KIND_SAID = "said"

OUTCOME_ITEM = "item"
OUTCOME_FAMILIAR = "familiar"
OUTCOME_MUTED = "muted"
OUTCOME_UNMEASURED = "unmeasured"
OUTCOME_DUPLICATE = "duplicate"
OUTCOME_REFUSED = "refused"

#: The nearest five: a thing seen five times, in any words, is familiar.
NEIGHBOURS = 5
#: The median cosine of two UNRELATED stored scenes under bge-small: 0.603,
#: 20,000 random pairs of gx10-1's `sev_event` EVENT lines from 2026-09-19 to
#: 11-16 (before the replayed days). Where a notice's neighbours are no nearer
#: than strangers, it is new. A property of the embedder, not a target.
UNRELATED_COSINE = 0.603
#: DOING (the standing view, the object named) over EVENT (the change).
SEEN_WEIGHT = 2.0
#: The live notice's embed: the inner life's tick, never a turn.
EMBED_DEADLINE_S = 5.0
EMBED_PRIORITY = 1
CONSUMER = "notice"
CONSUMER_BACKFILL = "notice.backfill"
EMBED_BATCH = 64
BACKFILL_DEADLINE_S = 30.0
BACKFILL_PRIORITY = 2

#: The words of the remark, quoted to the words job as the robot's own note.
#: BRIEF 697 B (4), 664's proposal 4: notices were 49 of 66 vague, a caption
#: of a motion ("puts flashlight down" after "moves the flashlight"). The
#: item carries, beside the caption, WHAT MADE IT NEW -- the nearest earlier
#: line and how far this is from it (`tie`) -- and the words are asked for the
#: new thing, not the motion. The subject (the item's ident) is still the
#: caption, so two notices are still two items.
#: BRIEF 728: in the first person, as the telling frame that quotes them.
REMARK = ("A remark that needs no answer, on what is NEW in what I just saw "
          "(the new thing, not the motion): {text}")
LIKE = ("What made it new: the nearest thing I saw before, {when}, was "
        "“{nearest}”, and this is {far} new against it.")
LIKE_SAID = ("What made it new: the nearest thing I said before, {when}, was "
             "“{nearest}”, and this is {far} new against it.")
UNLIKE = "What made it new: nothing I have seen or said is like it."
NEAREST_CHARS = 160


@dataclass(frozen=True)
class Novelty:
    """How new a notice is, and the nearest thing it was measured against."""

    novelty: float
    event: float = 1.0
    doing: float | None = None
    nearest: str = ""
    nearest_ts: str = ""
    nearest_kind: str = ""
    similarity: float = 0.0


def novelty_from(similarities: Sequence[float]) -> float:
    """THE RULE: novelty from the cosines to what is stored. Nothing stored is
    1.0. PURE (the replay calls exactly this)."""
    near = sorted((float(s) for s in similarities), reverse=True)[:NEIGHBOURS]
    if not near:
        return 1.0
    mean = sum(near) / len(near)
    return round(max(0.0, min(1.0, (1.0 - mean) / (1.0 - UNRELATED_COSINE))), 4)


def blend(event: float, doing: float | None) -> float:
    """What is seen (DOING) weighs `SEEN_WEIGHT` to what is done (EVENT). PURE."""
    if doing is None:
        return round(float(event), 4)
    return round((SEEN_WEIGHT * float(doing) + float(event)) / (SEEN_WEIGHT + 1.0), 4)


def want_of(novelty: float, scale: float | None = None) -> float:
    """The notice's want: its novelty at the agenda's top price, or at the
    console's `price.notice` setting when the caller read one (BRIEF 740 (1)).
    PURE."""
    top = agenda.VALUE_BY_ORIGIN[ORIGIN] if scale is None else float(scale)
    return round(float(novelty) * top, 4)


def _serialize(vector: Sequence[float]) -> bytes:
    import sqlite_vec

    return sqlite_vec.serialize_float32([float(x) for x in vector])


def available(store: Any) -> bool:
    return VECTORS in (getattr(store, "tables", None) or ())


def neighbours(store: Any, vector: Sequence[float], *, kind: str,
               before_id: int | None = None) -> list[tuple[float, str, str]]:
    """The `NEIGHBOURS` nearest stored vectors of `kind` (older than
    `before_id` when given): `(cosine, text, ts)`, nearest first."""
    sql = (f"SELECT text, ts, distance FROM {VECTORS} WHERE embedding MATCH ? "
           "AND k = ? AND kind = ?")
    params: list[Any] = [_serialize(vector), NEIGHBOURS, kind]
    if before_id is not None:
        sql += " AND source_id < ?"
        params.append(int(before_id))
    rows = store.read_sql(sql + " ORDER BY distance", tuple(params))
    return [(1.0 - float(r["distance"]), str(r["text"] or ""), str(r["ts"] or ""))
            for r in rows]


def measure(store: Any, *, event_vector: Sequence[float],
            doing_vector: Sequence[float] | None, before_id: int) -> Novelty:
    """The notice's novelty by meaning against everything stored before it."""
    seen = [(*n, KIND_EVENT) for n in neighbours(store, event_vector, kind=KIND_EVENT,
                                                 before_id=before_id)]
    said = [(*n, KIND_SAID) for n in neighbours(store, event_vector, kind=KIND_SAID)]
    near = sorted(seen + said, key=lambda n: -n[0])
    event = novelty_from([n[0] for n in near])
    doing = None
    if doing_vector is not None:
        doing = novelty_from([n[0] for n in neighbours(store, doing_vector, kind=KIND_DOING,
                                                       before_id=before_id)])
    best = near[0] if near else None
    return Novelty(novelty=blend(event, doing), event=event, doing=doing,
                   nearest=best[1] if best else "", nearest_ts=best[2] if best else "",
                   nearest_kind=best[3] if best else "",
                   similarity=round(best[0], 4) if best else 0.0)


def remember(store: Any, ledger_id: int, pairs: Sequence[tuple[str, str, Sequence[float]]],
             *, source_table: str = "ledger") -> int:
    """Write `(kind, text, vector)` for one stored row."""
    wrote = 0
    for kind, text, vector in pairs:
        store.append(VECTORS, {"embedding": list(vector), "kind": kind,
                               "source_table": source_table, "source_id": int(ledger_id),
                               "text": text}, writer=WRITER)
        wrote += 1
    return wrote


def _when(ts: str, now: float) -> str:
    from mind.common import epoch

    from ..context.blocks import ago

    at = epoch(ts)
    return "before" if at is None else ago(max(0.0, now - float(at)))


def tie(found: Novelty, *, now: float) -> str:
    """The notice tied to what the robot already knows: the nearest thing it
    was measured against and how far this is from it (697 B (4): what made
    it new), or that nothing is like it."""
    if not found.nearest or found.similarity <= UNRELATED_COSINE:
        return UNLIKE
    words = LIKE_SAID if found.nearest_kind == KIND_SAID else LIKE
    #: 697 B (4): how far, as the measure's own novelty (0 is the same thing
    #: in other words, 1 is no nearer than two unrelated scenes).
    return words.format(when=_when(found.nearest_ts, now),
                        nearest=truncate(found.nearest, NEAREST_CHARS).strip(),
                        far=f"{float(found.novelty):.0%}")


def remark(text: str, why: str) -> str:
    """The remark's words for the words job (`moment._want_subject`)."""
    line = REMARK.format(text=str(text or "").strip())
    return f"{line} {why}".strip() if why else line


def _muted(store: Any) -> bool:
    from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row

    return bool(muted_from_row(store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)))


def _open_now(store: Any, *, novelty: float, now: float) -> int | None:
    """A `noticed` opening (`subconscious`'s own kind), so the gate is asked now."""
    from ..social import rows
    from ..social.scene import opening_row

    row = opening_row(kind=rows.OPENING_NOTICED, strength=novelty, detector=DETECTOR,
                      window_s=0.0, who=None, ts=iso(now))
    got = store.append("ledger", {"source": rows.SOURCE, "json": row}, writer=WRITER)
    return int(got) if got is not None else None


def doing_of(store: Any, ledger_id: Any) -> str:
    """The scene event's DOING line, off its own row ("" when none)."""
    try:
        rows = store.query("ledger", where={"id": int(ledger_id)}, limit=1)
    except (TypeError, ValueError):
        return ""
    body = rows[0].get("json") if rows else None
    doing = body.get("doing") if isinstance(body, Mapping) else None
    text = str(doing or "").strip()
    return "" if text.upper() == "NONE" else text


async def judge(store: Any, gateway: Any, event: Mapping[str, Any], *, now: float,
                session_id: str) -> dict[str, Any]:
    """ONE notice: embedded through the gateway (the inner life's tick, never a
    turn), measured and offered with every store read and write off the loop.
    Never raises."""
    del session_id  # the said lines are the vectors' own (`backfill`)
    text = str(event.get("text") or "").strip()
    vectors: list[list[float]] | None = None
    doing = ""
    try:
        doing = await asyncio.to_thread(doing_of, store, event.get("ledger_id"))
        embed = getattr(gateway, "embed", None)
        if embed is not None and text:
            #: BRIEF 599 (decision 216): the embed does not start while a reply
            #: is coming or being spoken (598's hold). One in flight is a CPU
            #: thread of a few ms and cannot be cancelled; it is not.
            from ..scheduler.hold import wait_to_start

            await wait_to_start(getattr(gateway, "ambient_hold", None))
            got = await embed([text, *([doing] if doing else [])],
                              deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
                              tags={"consumer": CONSUMER})
            vectors = [list(v) for v in got] if got else None
    except Exception:  # noqa: BLE001 - a notice never costs the tick
        log.warning("notice: the notice was not embedded", exc_info=True)
        vectors = None
    return await asyncio.to_thread(offer_notice, store, event, vectors=vectors,
                                   doing=doing, now=now)


def offer_notice(store: Any, event: Mapping[str, Any], *,
                 vectors: Sequence[Sequence[float]] | None, doing: str = "",
                 now: float) -> dict[str, Any]:
    """ONE notice judged: its novelty, its vectors kept, and an agenda item
    when its want reaches the agenda's floor. `event` is the scene event
    (`inner_life.SceneEvent.arming`), `vectors` its EVENT line's and (when it
    has one) its DOING line's. Writes one `mind.notice` row. Never raises."""
    ledger_id = event.get("ledger_id")
    text = str(event.get("text") or "").strip()
    row: dict[str, Any] = {"event": EVENT, "at": round(float(now), 3), "ts": iso(now),
                           "ledger_id": ledger_id, "sev_id": str(event.get("id") or ""),
                           "text": text}
    if not vectors or not available(store):
        row["outcome"] = OUTCOME_UNMEASURED
        return _append(store, row)
    try:
        doing_vector = vectors[1] if doing and len(vectors) > 1 else None
        found = measure(store, event_vector=vectors[0], doing_vector=doing_vector,
                        before_id=int(ledger_id or 0))
        remember(store, int(ledger_id or 0),
                 [(KIND_EVENT, text, vectors[0]),
                  *([(KIND_DOING, doing, doing_vector)] if doing_vector is not None else [])])
    except Exception as exc:  # noqa: BLE001 - a notice never costs the tick
        log.warning("notice: the notice could not be measured", exc_info=True)
        row.update(outcome=OUTCOME_REFUSED, error=f"{type(exc).__name__}: {exc}")
        return _append(store, row)
    #: BRIEF 740 (1): the console's setting, read at this notice.
    from mind import prices as mind_prices

    want = want_of(found.novelty, mind_prices.one(store, mind_prices.NOTICE))
    row.update(novelty=found.novelty, event_novelty=found.event,
               doing_novelty=found.doing, want=want, nearest=found.nearest,
               nearest_kind=found.nearest_kind, similarity=found.similarity)
    try:
        if _muted(store):
            row["outcome"] = OUTCOME_MUTED
            return _append(store, row)
        if want < agenda.DEFAULT_VALUE:
            row["outcome"] = OUTCOME_FAMILIAR
            return _append(store, row)
        #: The SUBJECT is the scene's own words, so two notices are two items
        #: (`ident` is the subject's slug); the remark's framing is the words
        #: job's (`moment._want_subject`, from `event_text` and `why`).
        item = agenda.Item(subject=text, origin=ORIGIN, value_asked=want,
                           best_moment=agenda.MOMENT_ANY, why=tie(found, now=now),
                           event_id=str(ledger_id), event_text=text)
        from .say import duplicate_of

        dup = duplicate_of(store, item, now)
        if dup:
            row.update(outcome=OUTCOME_DUPLICATE, duplicate_of=dup)
            return _append(store, row)
        ref, _created = agenda.offer(store, item, now=now)
        if ref is None:
            row.update(outcome=OUTCOME_REFUSED, refused="agenda write failed")
            return _append(store, row)
        row.update(outcome=OUTCOME_ITEM, agenda_ref=ref)
        #: BRIEF 707 (2): its taste, by meaning, from the vector already
        #: made, at its making: the nearest opinion at or above the bar.
        from . import want_taste

        tasted = want_taste.note_vector(store, ref, vectors[0], now=now)
        if tasted is not None:
            row["taste_source"] = tasted.get("source")
        from ..social.moment import RUNG_COST

        if want > RUNG_COST[agenda.RUNG_RAISE]:
            row["opening"] = _open_now(store, novelty=found.novelty, now=now)
    except Exception as exc:  # noqa: BLE001 - a notice never costs the tick
        log.warning("notice: the notice's item was not written", exc_info=True)
        row.update(outcome=OUTCOME_REFUSED, error=f"{type(exc).__name__}: {exc}")
    return _append(store, row)


def _append(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    try:
        append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the tick
        log.warning("notice: the %s row was not written", EVENT, exc_info=True)
    return row


# ------------------------------------------------- the nightly leg (566's pattern)


def missing(store: Any, *, session_id: str) -> list[tuple[str, str, int, str]]:
    """Every stored scene line and spoken line with no vector yet:
    `(kind, source_table, source_id, text)`, oldest first."""
    if not available(store):
        return []
    held = {(str(r["kind"]), int(r["source_id"])) for r in store.read_sql(
        f"SELECT kind, source_id FROM {VECTORS}")}
    out: list[tuple[str, str, int, str]] = []
    for r in store.read_sql(
            "SELECT id, json_extract(json, '$.text') AS text, "
            "json_extract(json, '$.doing') AS doing FROM ledger "
            "WHERE source = 'perception' AND json_extract(json, '$.event') = 'sev_event' "
            "ORDER BY id"):
        rid = int(r["id"])
        text = str(r["text"] or "").strip()
        doing = str(r["doing"] or "").strip()
        if text and (KIND_EVENT, rid) not in held:
            out.append((KIND_EVENT, "ledger", rid, text))
        if doing and doing.upper() != "NONE" and (KIND_DOING, rid) not in held:
            out.append((KIND_DOING, "ledger", rid, doing))
    for r in store.read_sql(
            "SELECT id, text FROM turns WHERE role = 'assistant' AND session_id = ? "
            "ORDER BY id", (session_id,)):
        text = str(r["text"] or "").strip()
        if text and (KIND_SAID, int(r["id"])) not in held:
            out.append((KIND_SAID, "turns", int(r["id"]), text))
    return out


async def backfill(store: Any, gateway: Any, *, session_id: str,
                   window_end: float | None = None) -> dict[str, Any]:
    """THE NIGHTLY LEG `scene_vectors`: a vector for every stored scene line
    and spoken line with none, through the gateway's `embed`, in batches, every
    store read and write off the loop. Never raises; never on a turn.

    It YIELDS AT THE WINDOW'S END as the card leg does (`page_cards`'s
    `closed`: `window_clock()` against the window's end, the pool's own
    `window_end`): no batch is started past it, and what is left has no
    vector, so the next run's `missing` starts from it."""
    from mind.page_cards import window_clock

    out: dict[str, Any] = {"missing": 0, "embedded": 0, "yielded": False, "error": None}
    try:
        todo = await asyncio.to_thread(missing, store, session_id=session_id)
        out["missing"] = len(todo)
        embed = getattr(gateway, "embed", None)
        if not todo or embed is None:
            return out
        for start in range(0, len(todo), EMBED_BATCH):
            if window_end is not None and window_clock() >= float(window_end):
                out["yielded"] = True
                break
            batch = todo[start:start + EMBED_BATCH]
            #: BRIEF 599 (decision 216): no batch starts while a reply is
            #: coming or being spoken (598's hold); one in flight is a CPU
            #: thread that cannot be cancelled and is not.
            from ..scheduler.hold import wait_to_start

            await wait_to_start(getattr(gateway, "ambient_hold", None))
            vectors = await embed([t[3] for t in batch], deadline_s=BACKFILL_DEADLINE_S,
                                  priority=BACKFILL_PRIORITY,
                                  tags={"consumer": CONSUMER_BACKFILL})
            out["embedded"] += await asyncio.to_thread(_write_batch, store, batch,
                                                       list(vectors))
    except Exception as exc:  # noqa: BLE001 - never worth the window
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("notice: the scene vectors backfill did not finish (%s)", exc)
    return out


def _write_batch(store: Any, batch: Sequence[tuple[str, str, int, str]],
                 vectors: Sequence[Sequence[float]]) -> int:
    wrote = 0
    for (kind, table, rid, text), vector in zip(batch, vectors, strict=False):
        wrote += remember(store, rid, [(kind, text, vector)], source_table=table)
    return wrote


__all__ = [
    "DETECTOR",
    "EVENT",
    "KIND_DOING",
    "KIND_EVENT",
    "KIND_SAID",
    "LEDGER_SOURCE",
    "NEIGHBOURS",
    "ORIGIN",
    "OUTCOME_DUPLICATE",
    "OUTCOME_FAMILIAR",
    "OUTCOME_ITEM",
    "OUTCOME_MUTED",
    "OUTCOME_REFUSED",
    "OUTCOME_UNMEASURED",
    "SEEN_WEIGHT",
    "UNRELATED_COSINE",
    "VECTORS",
    "Novelty",
    "backfill",
    "blend",
    "judge",
    "measure",
    "missing",
    "novelty_from",
    "offer_notice",
    "remark",
    "tie",
    "want_of",
]
