"""BRIEF 863b2: the night's web reads filed by their meaning.

`docs/architecture/personality.md` section 7 (the position row). The rule is
`mind.pages`'s (`read_targets`, `nearest`, `read_candidates`,
`verdict_messages`, `read_verdict`, `file_read`, `note_nowhere`); this is the
brain-side leg that reaches the two models the `mind` children cannot hold,
run after the pool beside the page vectors (`scheduler.nightly`, `_brain_leg`
"page_reads"):

* THE EMBED: the read's query and title against each subject page's name and
  card's first lines, in ONE call of 707's embedder (`line_repeat.text_vectors`,
  bge-small in process: no new model);
* ONE Tier B call per read (`plan`), at the nightly's priority
  (`NIGHTLY_PRIORITY`), through `scheduler.hold.ask_deferrable`: it does not
  start while a reply of his is coming, and one in flight when his turn
  becomes certain is aborted and ASKED AGAIN after the reply.

BRIEF 864: ROUTE 1'S ROWS TOO. The same leg, the same `plan` and the same
one call judge the questions, goals, findings and notes route 1 no longer
files by a shared word (`mind.pages.due_keyed`: on no page, never judged);
each is filed with its own kind and standing (`mind.pages.file_keyed`) or
answered `NONE`. DEFERRED, NOT INLINE: route 1's writer on a tool thread
(`pages.file_written`) makes no call during his turn; the row waits for
this leg, whose call does not start while a reply of his is coming and is
asked again after it (`ask_deferrable`); a row whose call fails waits for
the next night.

THE CODE HOLDS THE VERDICT: a reply that is not a candidate's id files
nowhere (a judged row); a parse failure, a timeout, any other failed call
writes nothing, so the read is due again the next night. Never raises but for
the caller's own cancel, which also writes nothing for the read in hand.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date as _date
from typing import Any

from mind.common import DEFAULT_TZ

from mind import pages as mind_pages

log = logging.getLogger("brain.context.page_reads")

CONSUMER = "pages.reads"
#: The one call's ceilings: an id is a few tokens.
MAX_TOKENS = 60
DEADLINE_S = 60.0


def _priority() -> int:
    from ..scheduler.nightly import NIGHTLY_PRIORITY

    return int(NIGHTLY_PRIORITY)


#: Texts per embed call: `text_vectors`' deadline bounds one call, so a
#: catch-up's two thousand reads go in chunks (a night's are one or two).
EMBED_CHUNK = 64


async def vectors(gateway: Any, texts: Sequence[str]) -> dict[str, list[float]]:
    """`texts`' unit vectors by `line_repeat.text_vectors`, `EMBED_CHUNK` a
    call; a chunk that fails leaves its texts out (their reads are not
    judged tonight)."""
    from ..mind_loop.line_repeat import text_vectors

    todo = list(dict.fromkeys(texts))
    out: dict[str, list[float]] = {}
    for k in range(0, len(todo), EMBED_CHUNK):
        out.update(await text_vectors(gateway, todo[k:k + EMBED_CHUNK],
                                      consumer=CONSUMER) or {})
    return out


async def judge(gateway: Any, read: Mapping[str, Any],
                candidates: Sequence[Mapping[str, Any]], *,
                tags: Mapping[str, str] | None = None) -> tuple[str, str, float]:
    """ONE Tier B call: `(page id or "", why, ms)`. `why` is "" for a page,
    `NONE` for an answer that files nowhere, else the failure (nothing is
    written for it). The caller's cancel propagates."""
    from ..gateway import JsonRequest
    from ..scheduler.hold import ask_deferrable
    from ..turn import sampling

    request = JsonRequest(
        tier="b", priority=_priority(), deadline_s=DEADLINE_S,
        tags={"consumer": CONSUMER, "component": "nightly", **dict(tags or {})},
        messages=mind_pages.verdict_messages(read, candidates),
        schema=mind_pages.verdict_schema(candidates), schema_name="page",
        max_tokens=MAX_TOKENS, **sampling.request_kwargs(sampling.JUDGING))
    t0 = time.monotonic()
    try:
        reply = await ask_deferrable(getattr(gateway, "ambient_hold", None),
                                     f"nightly:{CONSUMER}",
                                     lambda: gateway.complete_json(request))
    except Exception as exc:  # noqa: BLE001 - a failed call files nowhere; read stays
        return "", f"{type(exc).__name__}: {exc}", (time.monotonic() - t0) * 1000.0
    ms = (time.monotonic() - t0) * 1000.0
    pid = mind_pages.read_verdict(reply, candidates)
    return pid, ("" if pid else mind_pages.NONE), ms


async def plan(store: Any, gateway: Any, reads: Sequence[Mapping[str, Any]], *,
               tags: Mapping[str, str] | None = None,
               on_step: Callable[[int, int], Any] | None = None) -> dict[str, Any]:
    """Every read judged, NOTHING WRITTEN: `{filings: [(read, pid)], nowhere:
    [(read, candidate ids)], failed: [(read, why)], candidates: {ref: ids},
    calls, ms: [...]}`. `on_step(i, n)` is awaited before each call (the
    bench's own pacing). Reads the store only."""
    out: dict[str, Any] = {"filings": [], "nowhere": [], "failed": [], "candidates": {},
                           "calls": 0, "ms": [], "embedded": 0}
    if not reads:
        return out
    targets, linked = await asyncio.to_thread(mind_pages.read_plan_inputs, store, reads)
    by_id = {t["id"]: t for t in targets}
    texts = [t["embed"] for t in targets] + [mind_pages.read_embed_text(r) for r in reads]
    held = await vectors(gateway, texts)
    out["embedded"] = len(held)
    page_vecs = {t["id"]: held[t["embed"]] for t in targets if t["embed"] in held}
    for k, read in enumerate(reads):
        mine = held.get(mind_pages.read_embed_text(read))
        if mine is None or not page_vecs:
            out["failed"].append((read, "no vector"))
            continue
        near = mind_pages.nearest(mine, page_vecs)
        cands = mind_pages.read_candidates(near, linked.get(str(read["ref"]), ()), by_id)
        out["candidates"][str(read["ref"])] = [c["id"] for c in cands]
        if on_step is not None:
            await on_step(k, len(reads))
        pid, why, ms = await judge(gateway, read, cands, tags=tags)
        out["calls"] += 1
        out["ms"].append(ms)
        if pid:
            out["filings"].append((read, pid))
        elif why == mind_pages.NONE:
            out["nowhere"].append((read, [c["id"] for c in cands]))
        else:
            out["failed"].append((read, why))
    return out


async def file_reads(store: Any, gateway: Any, *, target_date: _date, now: float,
                     tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The nightly leg: the target note-day's reads not yet judged (and a
    failed one's, `READ_LOOKBACK_DAYS` back), judged and filed. A failed call
    writes nothing; the read is asked again the next night."""
    reads = await asyncio.to_thread(mind_pages.due_reads, store, target_date, tz=tz)
    got = await plan(store, gateway, reads)
    filed = 0
    for read, pid in got["filings"]:
        filed += 1 if await asyncio.to_thread(mind_pages.file_read, store, read, pid,
                                              now=now) else 0
    for read, ids in got["nowhere"]:
        await asyncio.to_thread(mind_pages.note_nowhere, store, read,
                                [{"id": i} for i in ids], now=now)
    keyed = await asyncio.to_thread(mind_pages.due_keyed, store, target_date)
    rows = await plan(store, gateway, keyed)
    rows_filed = 0
    for item, pid in rows["filings"]:
        rows_filed += 1 if await asyncio.to_thread(mind_pages.file_keyed, store, item, pid,
                                                   now=now) else 0
    for item, ids in rows["nowhere"]:
        await asyncio.to_thread(mind_pages.note_nowhere, store, item,
                                [{"id": i} for i in ids], now=now)
    ms = sorted([*got["ms"], *rows["ms"]])
    out = {"reads": len(reads), "filed": filed, "nowhere": len(got["nowhere"]),
           "failed": len(got["failed"]), "calls": got["calls"] + rows["calls"],
           "keyed": len(keyed), "keyed_filed": rows_filed,
           "keyed_nowhere": len(rows["nowhere"]), "keyed_failed": len(rows["failed"]),
           "median_ms": round(ms[len(ms) // 2], 1) if ms else None}
    if got["failed"]:
        log.info("page reads: %d of %d reads not judged (due again): %s", len(got["failed"]),
                 len(reads), got["failed"][0][1])
    return out


__all__ = ["CONSUMER", "DEADLINE_S", "EMBED_CHUNK", "MAX_TOKENS", "file_reads", "judge", "plan",
           "vectors"]
