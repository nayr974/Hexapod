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

BRIEF 932: ROUTE 3 TOO (`file_matched_rows`, the night's third part and the
day's job's second). His turns, marked moments, the day's episode, facts in
force, a theme's evidence turn and the card writer's re-file to an existing
page (`mind.pages.due_matched`) are judged by the same embed and the same
one call (`_ask`), shown with their neighbours, answering NONE OR SEVERAL
pages with the words each rests on (`judge_many`); filed by
`mind.pages.file_matched` (a candidate; never mints).

THE CODE HOLDS THE VERDICT: a reply that is not a candidate's id files
nowhere (a judged row); a parse failure, a timeout, any other failed call
writes nothing, so the read is due again the next night. Never raises but for
the caller's own cancel, which also writes nothing for the read in hand.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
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
                tags: Mapping[str, str] | None = None,
                priority: int | None = None) -> tuple[str, str, float]:
    """ONE Tier B call: `(page id or "", why, ms)`. `why` is "" for a page,
    `NONE` for an answer that files nowhere, else the failure (nothing is
    written for it). The caller's cancel propagates."""
    reply, why, ms = await _ask(gateway, mind_pages.verdict_messages(read, candidates),
                                mind_pages.verdict_schema(candidates), schema_name="page",
                                max_tokens=MAX_TOKENS, tags=tags, priority=priority)
    if why:
        return "", why, ms
    pid = mind_pages.read_verdict(reply, candidates)
    return pid, ("" if pid else mind_pages.NONE), ms


async def _ask(gateway: Any, messages: Sequence[Mapping[str, Any]],
               schema: Mapping[str, Any], *, schema_name: str, max_tokens: int,
               tags: Mapping[str, str] | None = None, consumer: str = CONSUMER,
               priority: int | None = None) -> tuple[Any, str, float]:
    """THE ONE CALL (863b2's): Tier B at the nightly's priority (or the
    caller's), deferrable (`ask_deferrable`). `(reply, "" or the failure,
    ms)`. The caller's cancel propagates."""
    from ..gateway import JsonRequest
    from ..scheduler.hold import ask_deferrable
    from ..turn import sampling

    request = JsonRequest(
        tier="b", priority=_priority() if priority is None else int(priority),
        deadline_s=DEADLINE_S,
        tags={"consumer": consumer, "component": "nightly", **dict(tags or {})},
        messages=[dict(m) for m in messages], schema=dict(schema), schema_name=schema_name,
        max_tokens=max_tokens, **sampling.request_kwargs(sampling.JUDGING))
    t0 = time.monotonic()
    try:
        reply = await ask_deferrable(getattr(gateway, "ambient_hold", None),
                                     f"nightly:{consumer}",
                                     lambda: gateway.complete_json(request))
    except Exception as exc:  # noqa: BLE001 - a failed call files nowhere; the row stays
        return None, f"{type(exc).__name__}: {exc}", (time.monotonic() - t0) * 1000.0
    return reply, "", (time.monotonic() - t0) * 1000.0


# ------------------------------------------------ BRIEF 932: route 3 by meaning

#: The judged rows' consumer tag (route 3, evidence, the re-file).
MATCH_CONSUMER = "pages.matched"


async def judge_many(gateway: Any, item: Mapping[str, Any],
                     candidates: Sequence[Mapping[str, Any]], *,
                     tags: Mapping[str, str] | None = None,
                     priority: int | None = None) -> tuple[list[tuple[str, str]], str, float]:
    """BRIEF 932: ONE Tier B call for one row: `([(page id, words)], why,
    ms)`, the pages held to the candidates (`match_verdict`); `why` is the
    failure (nothing is written for it), else "". Its `max_tokens` is its
    schema's bound (`position.cap_of`, 927's way)."""
    from mind.position import cap_of

    schema = mind_pages.match_schema(candidates)
    reply, why, ms = await _ask(gateway, mind_pages.match_messages(item, candidates), schema,
                                schema_name="pages", max_tokens=cap_of(schema), tags=tags,
                                consumer=MATCH_CONSUMER, priority=priority)
    if why:
        return [], why, ms
    if not isinstance(reply, Mapping) or not isinstance(reply.get("pages"), list):
        return [], "no pages in the reply", ms
    return mind_pages.match_verdict(reply, candidates), "", ms


async def plan_matched(store: Any, gateway: Any, items: Sequence[Mapping[str, Any]], *,
                       tags: Mapping[str, str] | None = None,
                       on_step: Callable[[int, int], Any] | None = None,
                       priority: int | None = None,
                       on_judged: Callable[[Mapping[str, Any], list[tuple[str, str]],
                                            list[str]], Any] | None = None
                       ) -> dict[str, Any]:
    """Every row judged, NOTHING WRITTEN: `{filings: [(item, pid, words)],
    judged: [(item, answered ids, candidate ids)], failed: [(item, why)],
    candidates: {key: ids}, calls, ms, stopped}`. The candidates are the
    `READ_NEAREST` pages nearest the row (its line and the line it answers)
    by `vectors` plus its nominees, less its barred pages; a row with no
    candidate is judged onto none with no call. Reads the store only.

    BRIEF 953: `on_judged(item, [(pid, words)], candidate ids)` is awaited
    the moment each row is judged (the caller writes it there), and the
    holder's stop (`holders.stopping`) is read before each row: once it
    began, no further call is made (`stopped`)."""
    from ..store.holders import stopping

    out: dict[str, Any] = {"filings": [], "judged": [], "failed": [], "candidates": {},
                           "calls": 0, "ms": [], "stopped": False}
    if not items:
        return out
    targets = await asyncio.to_thread(mind_pages.match_plan_inputs, store)
    by_id = {t["id"]: t for t in targets}
    texts = [t["embed"] for t in targets] + [mind_pages.match_embed_text(i) for i in items]
    held = await vectors(gateway, texts)
    page_vecs = {t["id"]: held[t["embed"]] for t in targets if t["embed"] in held}
    for k, item in enumerate(items):
        if stopping():
            out["stopped"] = True
            break
        mine = held.get(mind_pages.match_embed_text(item))
        if mine is None:
            out["failed"].append((item, "no vector"))
            continue
        near = mind_pages.nearest(mine, page_vecs) if page_vecs else []
        cands = mind_pages.match_candidates(item, near, by_id)
        ids = [c["id"] for c in cands]
        out["candidates"][str(item["key"])] = ids
        got: list[tuple[str, str]] = []
        if cands:
            if on_step is not None:
                await on_step(k, len(items))
            got, why, ms = await judge_many(gateway, item, cands, tags=tags,
                                            priority=priority)
            out["calls"] += 1
            out["ms"].append(ms)
            if why:
                out["failed"].append((item, why))
                continue
        out["filings"].extend((item, pid, words) for pid, words in got)
        out["judged"].append((item, [pid for pid, _w in got], ids))
        if on_judged is not None:
            await on_judged(item, got, ids)
    return out


async def file_matched_rows(store: Any, gateway: Any, *, target_date: _date, now: float,
                            tz: str = DEFAULT_TZ, priority: int | None = None,
                            tags: Mapping[str, str] | None = None,
                            memo: mind_pages.MatchMemo | None = None) -> dict[str, Any]:
    """BRIEF 932: the rows due a judgement by meaning (`mind.pages.due_matched`)
    judged by `plan_matched`, filed on each answered page (`file_matched`)
    and noted judged (`note_matched`). A failed call writes nothing: the row
    is due again. The nightly leg's third part, and the day's job's too.

    BRIEF 953: EACH ROW IS WRITTEN AS IT IS JUDGED (`on_judged`), its
    filings and its note in ONE worker-thread call (`write_judged`), so a
    cancel cannot split them and a run cut by a stop, a restart or the
    window's end loses at most the call in flight; a judged row is never due
    again. Live 12-10 to 12-11 the batch was written only at its end and 0 of
    12,283 judgements reached the store.

    BRIEF 954: `memo` (the day's job's) keeps the word match of the last run,
    so a row already matched under unchanged pages is not matched again."""
    items = await asyncio.to_thread(mind_pages.due_matched, store, target_date, tz=tz,
                                    memo=memo)
    filed = 0

    async def write(item: Mapping[str, Any], got: list[tuple[str, str]],
                    ids: list[str]) -> None:
        nonlocal filed
        filed += await asyncio.to_thread(write_judged, store, item, got, ids, now=now)

    got = await plan_matched(store, gateway, items, priority=priority, tags=tags,
                             on_judged=write)
    return {**got, "matched": len(items), "filed": filed}


def write_judged(store: Any, item: Mapping[str, Any], got: Sequence[tuple[str, str]],
                 ids: Sequence[str], *, now: float) -> int:
    """BRIEF 953: one judged row written: filed on each answered page
    (`file_matched`), then noted judged (`note_matched`). The pages filed."""
    filed = sum(1 for pid, words in got
                if mind_pages.file_matched(store, item, pid, words=words, now=now))
    mind_pages.note_matched(store, item, [pid for pid, _w in got], list(ids), now=now)
    return filed


async def plan(store: Any, gateway: Any, reads: Sequence[Mapping[str, Any]], *,
               tags: Mapping[str, str] | None = None,
               on_step: Callable[[int, int], Any] | None = None,
               priority: int | None = None) -> dict[str, Any]:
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
        pid, why, ms = await judge(gateway, read, cands, tags=tags, priority=priority)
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
    rows = await file_keyed_rows(store, gateway, target_date=target_date, now=now)
    matched = await file_matched_rows(store, gateway, target_date=target_date, now=now, tz=tz)
    ms = sorted([*got["ms"], *rows["ms"], *matched["ms"]])
    out = {"reads": len(reads), "filed": filed, "nowhere": len(got["nowhere"]),
           "failed": len(got["failed"]),
           "calls": got["calls"] + rows["calls"] + matched["calls"],
           "keyed": rows["keyed"], "keyed_filed": rows["filed"],
           "keyed_nowhere": len(rows["nowhere"]), "keyed_failed": len(rows["failed"]),
           "matched": matched["matched"], "matched_filed": matched["filed"],
           "matched_failed": len(matched["failed"]),
           "median_ms": round(ms[len(ms) // 2], 1) if ms else None}
    if got["failed"]:
        log.info("page reads: %d of %d reads not judged (due again): %s", len(got["failed"]),
                 len(reads), got["failed"][0][1])
    return out


async def file_keyed_rows(store: Any, gateway: Any, *, target_date: _date, now: float,
                          priority: int | None = None,
                          tags: Mapping[str, str] | None = None) -> dict[str, Any]:
    """BRIEF 864: route 1's deferred rows (`mind.pages.due_keyed`: on no
    page, never judged) judged by `plan` and filed (`file_keyed`) or noted
    nowhere. The nightly leg's second half, and the whole of the day's job
    (`DayJob`, at the ambient priority). `{keyed, filed, ...plan}`."""
    keyed = await asyncio.to_thread(mind_pages.due_keyed, store, target_date)
    rows = await plan(store, gateway, keyed, priority=priority, tags=tags)
    filed = 0
    for item, pid in rows["filings"]:
        filed += 1 if await asyncio.to_thread(mind_pages.file_keyed, store, item, pid,
                                              now=now) else 0
    for item, ids in rows["nowhere"]:
        await asyncio.to_thread(mind_pages.note_nowhere, store, item,
                                [{"id": i} for i in ids], now=now)
    return {**rows, "keyed": len(keyed), "filed": filed}


class DayJob:
    """BRIEF 864: ROUTE 1'S DEFERRED ROWS ARE JUDGED DURING THE DAY TOO.

    Before 864 a question or fact was on its page the moment its writer
    filed it (`pages.file_written`), so recall had it that afternoon; the
    rows 864 defers to the meaning leg would otherwise wait for the night.
    THE HOOK IS THE WRITE ITSELF: the writer that deferred a row (`tools/
    memory.py`'s `_file_question_on_its_page`, `_file_fact_on_its_page`)
    KICKS this job (`kick`, safe from its worker thread); kicks while a run
    is under way coalesce into one more run. No timer and no cadence. A run
    is `file_keyed_rows` for the robot's day at the gateway's
    `AMBIENT_PRIORITY`: each call through `ask_deferrable`, so it does not
    start while a reply of his is coming, and a call his onset aborts is asked
    again after the reply. It picks up everything deferred and not yet judged
    since its last run (`due_keyed`). Never raises out of `run` but a cancel."""

    def __init__(self, store: Any, gateway: Any, *, clock: Callable[[], float] = time.time,
                 tz: str = DEFAULT_TZ) -> None:
        self.store, self.gateway, self.clock, self.tz = store, gateway, clock, tz
        self._loop: asyncio.AbstractEventLoop | None = None
        self._due: asyncio.Event | None = None
        self.runs = 0
        #: BRIEF 954: the word match of the last run (`mind.pages.MatchMemo`):
        #: a kick with no new row and no changed page matches nothing again.
        self.matched_memo = mind_pages.MatchMemo()
        #: Set after each run (a test's seam; nothing waits on it in the brain).
        self.ran: asyncio.Event | None = None

    def kick(self) -> None:
        """Ask for one run; from any thread. A no-op before `run` starts."""
        loop, due = self._loop, self._due
        if loop is None or due is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(due.set)

    async def once(self) -> dict[str, Any]:
        from mind.reach_out import robot_day

        from ..gateway import AMBIENT_PRIORITY

        now = float(self.clock())
        day = _date.fromisoformat(robot_day(now, self.tz))
        got = await file_keyed_rows(self.store, self.gateway, target_date=day, now=now,
                                    priority=AMBIENT_PRIORITY, tags={"component": "day"})
        #: BRIEF 932: the day's rows due a judgement by meaning, the same run.
        got["matched_rows"] = await file_matched_rows(
            self.store, self.gateway, target_date=day, now=now, tz=self.tz,
            priority=AMBIENT_PRIORITY, tags={"component": "day"}, memo=self.matched_memo)
        self.runs += 1
        return got

    async def run(self) -> None:
        self._loop, self._due = asyncio.get_running_loop(), asyncio.Event()
        self.ran = asyncio.Event()
        while True:
            await self._due.wait()
            self._due.clear()
            try:
                got = await self.once()
                if got["keyed"]:
                    log.info("page rows (day): %d judged, %d filed, %d nowhere, %d failed",
                             got["keyed"], got["filed"], len(got["nowhere"]),
                             len(got["failed"]))
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a failed run leaves the rows due
                log.warning("page rows (day): the run failed; the rows stay due",
                            exc_info=True)
            self.ran.set()


#: The brain's one `DayJob` (`install`), kicked by the writers (`kick`).
_DAY: dict[str, DayJob | None] = {"job": None}


def install(job: DayJob | None) -> None:
    _DAY["job"] = job


def kick() -> None:
    """A writer deferred a row: the day's job runs. Never raises."""
    job = _DAY["job"]
    if job is not None:
        try:
            job.kick()
        except Exception:  # noqa: BLE001 - a kick never costs the write
            log.warning("page rows (day): the kick failed", exc_info=True)


# ------------------------------------------------ BRIEF 869: the day's first card

#: How long the card's worker thread waits for its one call on the loop: the
#: night pool's own wall for the card leg (`page_cards.FACULTY_TIMEOUT_S`); a
#: call past it is a failed card, and the page is the night's.
CARD_WAIT_S = 900.0


async def card_call(gateway: Any, messages: Sequence[Mapping[str, Any]],
                    schema: Mapping[str, Any], *, schema_name: str = "response",
                    max_tokens: int | None = None, deadline_s: float | None = None,
                    consumer: str = "pages.card") -> Any:
    """BRIEF 869: the night card leg's call, made by day: the card leg's tier
    (`a`) at the gateway's `AMBIENT_PRIORITY`, through `ask_deferrable`
    (decision 216): it does not start while a reply of his is coming, and one
    in flight when his reply becomes certain is aborted and ASKED AGAIN after
    the reply. The caller's cancel propagates."""
    from ..gateway import AMBIENT_PRIORITY, JsonRequest
    from ..scheduler.hold import ask_deferrable
    from ..turn import sampling

    request = JsonRequest(
        tier="a", priority=AMBIENT_PRIORITY, deadline_s=deadline_s,
        tags={"consumer": consumer, "component": "day"}, messages=[dict(m) for m in messages],
        schema=dict(schema), schema_name=schema_name, max_tokens=max_tokens,
        **sampling.request_kwargs(sampling.JUDGING))
    return await ask_deferrable(getattr(gateway, "ambient_hold", None), f"day:{consumer}",
                                lambda: gateway.complete_json(request))


class _CardGateway:
    """The night pool's proxy surface (a blocking `complete_json`), for
    `page_cards.first_card` on a worker thread: each call is `card_call` on
    the brain's loop. BRIEF 871: the digest calls too (`consumer`
    `pages.digest`), the same function. Once cancelled (a shutdown) no call
    is started: each raises, and `first_card` writes nothing for it."""

    def __init__(self, gateway: Any, loop: asyncio.AbstractEventLoop) -> None:
        self.gateway, self.loop = gateway, loop
        self.current: Any = None
        self.stopped = False

    def complete_json(self, messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any],
                      *, schema_name: str = "response", max_tokens: int | None = None,
                      deadline_s: float | None = None, consumer: str = "pages.card") -> Any:
        if self.stopped:
            raise concurrent.futures.CancelledError("the day's card job was cancelled")
        self.current = asyncio.run_coroutine_threadsafe(
            card_call(self.gateway, messages, schema, schema_name=schema_name,
                      max_tokens=max_tokens, deadline_s=deadline_s, consumer=consumer),
            self.loop)
        return self.current.result(timeout=CARD_WAIT_S)

    def cancel(self) -> None:
        self.stopped = True
        if self.current is not None:
            self.current.cancel()


class _CardContext:
    """What `first_card` reads of the night's digest: its gateway, and
    (BRIEF 871) whether the job was cancelled meanwhile."""

    def __init__(self, gateway: Any) -> None:
        self.gateway = gateway

    @property
    def stopped(self) -> bool:
        return bool(getattr(self.gateway, "stopped", False))


class CardDayJob:
    """BRIEF 869: A PAGE GETS ITS FIRST CARD BY DAY.

    Before 869 only the night's card leg wrote a card and `pages_on_turn`
    skips a page with none, so a subject minted today reached no turn until
    tomorrow. THE HOOK IS THE WRITE ITSELF: a page minted, or a page with no
    card gaining a member, is saved (`mind.pages.save_page`) and its id handed
    to `kick` (`pages.on_card_due`, safe from the writer's worker thread);
    kicks while a run is under way coalesce into one more run. No timer and no
    count. A run makes, for EACH kicked page on its own, the night leg's card
    call (`page_cards.first_card` -> `ask_card`, then `write_card`), each call
    deferrable (`card_call`). A written card calls `on_card` (the brain's:
    `owe_reseal`, the off-turn re-seal that refreshes the assembler's
    `pages_on_turn`). The night leg is unchanged and still writes what this
    did not. Never raises out of `run` but a cancel.

    BRIEF 871: a page over its bound first gets the night's digest call(s),
    one span after another from the page as stored (`page_cards.digest_by_day`),
    then the card call; each call is `card_call`, so each yields to a reply
    and is asked again after it. A cancel mid-way leaves what was written,
    and the next kick (or the night) takes up the span not yet digested."""

    def __init__(self, store: Any, gateway: Any, *, clock: Callable[[], float] = time.time,
                 tz: str = DEFAULT_TZ, on_card: Callable[[str], Any] | None = None) -> None:
        self.store, self.gateway, self.clock, self.tz = store, gateway, clock, tz
        self.on_card = on_card
        self._loop: asyncio.AbstractEventLoop | None = None
        self._due: asyncio.Event | None = None
        self._pending: set[str] = set()
        self.runs = 0
        #: The pages carded by day, in order (a test's and `/health`'s read).
        self.written: list[str] = []
        #: BRIEF 871: each page's `first_card` outcome, in order (a test's read).
        self.got: list[dict[str, Any]] = []
        #: Set after each run (a test's seam; nothing waits on it in the brain).
        self.ran: asyncio.Event | None = None

    def kick(self, pid: str) -> None:
        """Ask for `pid`'s first card; from any thread. A no-op before `run`."""
        loop, due = self._loop, self._due
        if loop is None or due is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(self._add, str(pid))

    def _add(self, pid: str) -> None:
        self._pending.add(pid)
        if self._due is not None:
            self._due.set()

    async def card(self, pid: str) -> dict[str, Any]:
        from mind import page_cards

        gateway = _CardGateway(self.gateway, asyncio.get_running_loop())
        try:
            got = await asyncio.to_thread(page_cards.first_card, self.store,
                                          _CardContext(gateway), pid,
                                          now=float(self.clock()), tz=self.tz)
        except asyncio.CancelledError:
            gateway.cancel()
            raise
        self.got.append(got)
        if got.get("written"):
            self.written.append(pid)
            if self.on_card is not None:
                try:
                    self.on_card(pid)
                except Exception:  # noqa: BLE001 - the card stands
                    log.warning("page card (day): on_card failed", exc_info=True)
        return got

    async def once(self) -> list[dict[str, Any]]:
        todo = sorted(self._pending)
        self._pending.clear()
        out = [await self.card(pid) for pid in todo]
        self.runs += 1
        return out

    async def run(self) -> None:
        self._loop, self._due = asyncio.get_running_loop(), asyncio.Event()
        self.ran = asyncio.Event()
        while True:
            await self._due.wait()
            self._due.clear()
            try:
                for got in await self.once():
                    if got.get("called"):
                        log.info("page card (day): page %s %s", got["pid"],
                                 "carded" if got["written"] else f"not carded ({got['why']})")
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a failed run leaves the pages the night's
                log.warning("page card (day): the run failed; the pages stay due",
                            exc_info=True)
            self.ran.set()


def install_cards(job: CardDayJob | None) -> None:
    """The writers' hook (`mind.pages.on_card_due`) is `job.kick`, or none."""
    mind_pages.on_card_due(job.kick if job is not None else None)


def owe_reseal(brain: Any) -> Callable[[str], None]:
    """BRIEF 869: a card written by day OWES THE OFF-TURN RE-SEAL
    (`MindReseal.dirty`, 544's way), whose `Brain.reseal_prelude` sets the
    assembler's `pages_on_turn` from the store, so the page reaches a turn on
    it without a nightly run and without moving the sealed index."""

    def owe(_pid: str) -> None:
        reseal = getattr(brain, "mind_reseal", None)
        if reseal is not None:
            reseal.dirty = True

    return owe


__all__ = ["CARD_WAIT_S", "CardDayJob", "card_call", "install_cards", "owe_reseal",
           "DayJob", "file_keyed_rows", "install", "kick",
           "MATCH_CONSUMER", "file_matched_rows", "judge_many", "plan_matched",
           "write_judged",
           "CONSUMER", "DEADLINE_S", "EMBED_CHUNK", "MAX_TOKENS", "file_reads", "judge", "plan",
           "vectors"]
