"""TASK 46 ITEM 3. The periodic prefix warm: keep the stable prefix resident
whenever the brain is up and no voice turn is in flight, so neither Ryan's first
word nor the robot's first greeting pays for an eviction.

**THE MICROPHONE GUARD CAME OFF ON 2026-10-05 (task 143 item 4, ruled).** This
read "while a voice session is open" until then, and `hold()` carries the
measurement that ordered the change: the arrival greeting is the one turn that
happens before any microphone socket exists, so the guard was exactly true at
the moment the prefix was most needed, and that greeting paid a 12.4 s cold
prefill. The interval is unchanged; only the guard is gone.

THE EVIDENCE THAT ORDERED THIS. 2026-09-19T00:39:45Z: the first call after
**70 minutes** of silence read **2,813 ms** at `prompt_tokens 16,300` against
a **14,400-token seal** -- a volatile region of only ~1,900 tokens, so the
history budget is not what was cold. What went cold in those 70 minutes was
**the stable prefix itself**, evicted by the other consumers sharing this
engine's KV pool (`appraiser` alone ran 156 calls in a day against a different
prefix). `TTFT = 220 + 0.586 x uncached` (r=0.957, n=35, gx10-1, task 46
sweep), so 16,300 uncached tokens is ~9.8 s of prefill at the fitted slope and
2,813 ms is what a partially-resident prefix cost on the night.

Part I measured the decay directly: a warm's gain was **intact at 101 s** and
**gone by 757 s** (n=2 pairs, one box, one prefix -- the interval below is set
from those two points and is expected to move when the measurement improves).
Hence 120 s.

WHY A WARM IS THE RIGHT INSTRUMENT AND NOT JUST A COST. Part J: when the
prefix is already cached a warm is **377 ms** at the floor (n=1). When it is
NOT cached the warm pays the prefill **in silence**, which is the whole
trade -- it pays in a quiet room what Ryan would otherwise pay mid-sentence.

WHY THIS CANNOT DELAY A TURN'S FIRST TOKEN. Four independent structures, none
of them new here, and the first three are the reason this module reuses
`Brain.warm_prefix` rather than writing a second warm path:

  1. **It is not issued while his run is live.** `hold()` refuses to fire
     while HIS session has an active or queued run (`RunEngine.active_run_id` /
     `queued_run_id`), and the check fails CLOSED: a registry that cannot be
     read counts as busy. BRIEF 665: another session's run (the inner voice's)
     no longer holds it -- that burst is what evicted his prefix.
  2. **A turn that arrives after it aborts it.** The request carries
     `WARM_PRIORITY` (1) and `tags={"consumer": "warm"}`, so it is registered
     in `ModelGateway._ambient`; `RunEngine.submit` calls
     `gateway.abort_ambient` the moment a voice turn is admitted, which
     cancels this call's future and raises `AmbientAborted` here. Task 14
     Part F.6 measured what that abort is worth: 16 of 41 turns had been
     waiting behind an in-flight priority-1 call at **TTFT p50 3,017 ms
     against 571 ms**.
  3. **A reply in progress holds it.** `warm_prefix` asks `_defer_warm`
     first, and the gateway re-asks `ambient_hold` on the way out, so a warm
     is never issued while the robot's audio is streaming.
  4. **The engine outranks it even in the window between 1 and 2.** Both
     units run `--scheduling-policy priority` and every call a person waits
     on is `priority=0` by construction (`gateway/gateway.py:91`), so a turn
     admitted a microsecond after this request left is scheduled ahead of it.

The residual is the one case none of the four covers: a turn admitted while
this call's own prefill is on the GPU, aborted at 2 but not yet preempted.
That is `max_tokens=8` of decode on a prompt the turn is about to send
anyway -- the prefill the turn would have paid for itself.

WHY THE WARM IS ALSO A PROBE. `vllm:prefix_cache_queries_total` and
`vllm:prefix_cache_hits_total` are read immediately before and after each
periodic call, exactly as `bench/46/gx10-1/sweep.py` reads them:
`uncached = queries_delta - hits_delta`. A warm completes, so unlike the
aborted first call of the night its terminal `prompt_tokens`/`cached_tokens`
are both on the row too. **The eviction rate stops being an inference**: every
120 s of a quiet session leaves a row saying how much of a prefix that was
resident 120 s ago had to be prefilled again.

TASK 46, THE TAIL ITEM: WHAT MAKES THE PROBE READABLE. The warm's prompt now
ends at the SEALED BOUNDARY -- stable prefix, sealed history, an empty user
message, no `now`/`room`/`self`/recall tail (`Brain.warm_prefix`, and
`ContextAssembler.build(sealed_only=True)`). Part P measured that tail at
**291-318 tokens of which 0 were ever reused**: the cache unit is 800, the
prefix and the history are both padded to 800, and the whole tail is under
half a block, so it starts on-grid and can never join a hittable one.

The ~290 ms that removing it saves per warm is incidental. **The probe is the
point.** With the tail on, `uncached` read a flat ~310 every time -- which
cannot distinguish "the prefix is still resident" from "a block was evicted
and re-paid", the one question this loop exists to answer. With it off,
`uncached` is `SEALED_TAIL_TOKENS` (17 on this template with thinking off)
when the prefix is whole and `17 + 800k` when k blocks have gone. Every row
carries `sealed_tail` beside the number, because the number means nothing
without it.

`uncached_clean` is the sweep's own guard: the counters are process-wide, so a
delta taken around a call that shared its window with another consumer's
request is not this call's. `queries_delta == prompt_tokens` is the test, and
a dirty row is kept and flagged rather than dropped.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from typing import Any

from ..row_keys import (
    WARM_CACHE_HITS,
    WARM_CACHE_QUERIES,
    WARM_PERIODIC,
    WARM_SEALED_TAIL,
    WARM_TRIGGER,
    WARM_UNCACHED,
    WARM_UNCACHED_CLEAN,
)

log = logging.getLogger(__name__)

#: Seconds between periodic warms, and equally the minimum gap since a warm of
#: ANY kind -- the two are one number on purpose (see `hold`). From Part I's
#: decay curve: the gain was intact at 101 s and gone by 757 s (n=2 pairs, one
#: box, one prefix). 120 s is the first round number past the last point where
#: the gain was still whole. `BRAIN_PREFIX_WARM_PERIOD_S`; 0 turns it off.
#:
#: BRIEF 665: 60 s, read from the engine. The pool is 508 blocks of 1,600
#: tokens shared by one attention and three Mamba groups, so a fresh prefill
#: writes 4 blocks per 1,600 tokens and evicts the least recently used. After a
#: warm his blocks sit about 440 blocks from the head; the engine's full
#: prefill rate (2,121 tok/s, 5.3 blocks/s) turns that over in >= 83 s and a
#: measured inner-voice burst (~1.5k fresh tok/s) in ~120 s. 60 s is inside
#: both. A warm on a held prefix is 17 tokens, p50 256 ms (n=10,790), so this
#: costs about 15 s of engine time an hour.
PREFIX_WARM_PERIOD_S = 60.0

#: BRIEF 665: why a warm was sent, on its row and on `/health`. `periodic` is
#: the interval; the other two are the moments his prefix can be needed: a
#: burst of the other sessions' passes has just ended (their prefill is what
#: pushed his blocks to the head of the engine's LRU queue), and the decider
#: has chosen to bid (his answer comes next).
TRIGGER_PERIODIC = "periodic"
TRIGGER_BURST_END = "burst_end"
TRIGGER_BID = "bid"

#: How often the guards are re-asked. NOT how often a warm is sent. A tick is
#: four comparisons and two integer reads, and a cadence shorter than the
#: period is what stops "N seconds since the last warm of any kind" from
#: rounding a 120 s interval up to 240 -- the same argument `rest_watch.py`
#: makes for a 20 s tick under a 60 s keepalive.
TICK_S = 5.0

#: How long the `/metrics` scrape is given. It is one GET against the engine's
#: own HTTP port on loopback, off the event loop, and a miss costs the row its
#: `uncached` field and nothing else.
METRICS_TIMEOUT_S = 2.0

#: The budget for the scrape that closes the window AT LEDGER-ROW TIME, which
#: is the one place this probe runs ON the event loop (`stream_turn`'s
#: `finally`, before the row is written -- see `row_provider`). Short on
#: purpose: the loop it would block is the one serving the microphone, and a
#: reading that costs more than this is worth less than the audio it delays.
#: Absent beats late, the same rule the 2 s scrape above follows.
ROW_TIME_TIMEOUT_S = 0.5


def cache_deltas(before: Any, after: Any, prompt: Any) -> dict[str, Any]:
    """The four probe fields from a pair of `(queries, hits)` readings.

    THE ONE SPELLING OF THESE KEYS' ARITHMETIC. `PeriodicWarm` calls it and so
    does `app.py:Brain.warm_prefix` for the warms this loop does not issue
    (the startup warm, the fold's re-warm, a tools realign) -- two callers,
    one function, because two call sites each doing `queries - hits` is how a
    reader ends up with two numbers that disagree and no way to say which is
    the eviction.

    `{}` -- absent, never zero -- when either scrape failed or when the engine
    restarted between the two reads and a counter went backwards. A `0` here
    would be a claim nobody made, which is the rule `mic_ingest`'s `null`
    follows.
    """
    if not before or not after:
        return {}
    queries = float(after[0]) - float(before[0])
    hits = float(after[1]) - float(before[1])
    if queries < 0 or hits < 0:
        # The engine restarted between the two reads; its counters are
        # monotonic within one process and nothing else.
        return {}
    out: dict[str, Any] = {
        WARM_CACHE_QUERIES: int(queries),
        WARM_CACHE_HITS: int(hits),
        WARM_UNCACHED: int(queries - hits),
    }
    # `bench/46/gx10-1/sweep.py`: "a row whose queries_delta does not equal
    # its own prompt_tokens had another request in the window".
    out[WARM_UNCACHED_CLEAN] = (
        None if prompt is None else int(queries) == int(prompt)
    )
    return out


def row_provider(counters: Callable[[], tuple[float, float] | None],
                 before: Any,
                 *,
                 periodic: bool,
                 seen: dict[str, Any]) -> Callable[[Any], dict[str, Any]]:
    """A `TurnRequest.ledger_extra` provider: the probe, closed at row time.

    TASK 46 ITEM 3, the half that was missing. The probe's numbers were
    written only to `/health`, which keeps a single `last`; thirty-five warms
    in a night left one readable number, so "what did `uncached` do over the
    night" -- the question that sets the 120 s interval -- could only be
    answered by reconstruction. The gateway writes one ledger row per call and
    that row is the durable series, so the fields go on it.

    WHY THE WINDOW CLOSES HERE AND NOT AFTER `warm_prefix` RETURNS. The row is
    written in `stream_turn`'s `finally`, which runs before the caller gets
    its result back; a provider is the only point at which the call is over
    and the row is not yet written. It is also the tighter window of the two:
    the reading is taken with the call's last token in hand rather than after
    the caller's epilogue, and `uncached_clean` -- `queries_delta ==
    prompt_tokens` -- is tested against that same row's terminal usage.

    **It does no I/O on a failed or aborted call.** `row.error` is set the
    moment a voice turn aborts the warm (`AmbientAborted`), which is exactly
    when a person has started speaking, and this runs on the loop serving the
    microphone. The row still says it was a periodic warm; it just does not
    say what the eviction was, which is honest -- an aborted call has no
    terminal `prompt_tokens` to test the window against either.

    `seen` is the caller's dict and is filled with whatever was resolved, so
    `/health` carries the same reading the ledger row does rather than a
    second one taken from a different window.
    """
    #: BRIEF 895: the AFTER reading, taken by `prefetch` on a worker thread
    #: (the gateway's `_prefetch_extra`) at row time, and used once here.
    fetched: dict[str, Any] = {}

    def prefetch() -> None:
        try:
            fetched["after"] = counters()
        except Exception:  # noqa: BLE001 - a probe never costs a warm
            fetched["after"] = None

    def provide(row: Any) -> dict[str, Any]:
        extra: dict[str, Any] = {WARM_PERIODIC: bool(periodic)}
        if getattr(row, "error", None) is None:
            if "after" in fetched:
                after = fetched["after"]
            else:
                try:
                    after = counters()
                except Exception:  # noqa: BLE001 - a probe never costs a warm
                    after = None
            extra.update(cache_deltas(before, after,
                                      getattr(row, "prompt_tokens", None)))
        fetched.clear()
        seen.clear()
        seen.update(extra)
        return extra

    provide.prefetch = prefetch  # type: ignore[attr-defined]
    return provide

#: The reasons a tick did not warm, as `/health.prefix_warm_periodic.held`
#: counts them. One constant each: this dict is read by a person asking "why
#: has it never fired", and a typo in a key there is a silent zero.
HELD_OFF = "off"
#: `HELD_NO_VOICE = "no voice session"` WAS HERE AND IS STRUCK (task 143 item 4,
#: 2026-10-05). Nothing can return it now that the microphone guard is gone, and
#: a reason string in this dict that no tick can produce is the reader-with-no-
#: writer fault in the one place built to answer "why has it never fired": a
#: person reading `/health.prefix_warm_periodic.held` would see a key that is
#: structurally absent and no way to tell that from a guard that never bit.
#: Checked before removing: the whole tree's only readers were this module and
#: `tests/test_prefix_warm_periodic.py`. The way back, if the guard ever
#: returns, is this line and the arm in `hold()`.
HELD_RUN_IN_FLIGHT = "a run is in flight"
HELD_INTERVAL = "within the interval"
HELD_NOT_READY = "the brain is not warm yet"


class PeriodicWarm:
    """The timer, the three guards, and the counters around the call.

    Holds no warm machinery of its own: the request, the seal, the deferral
    and the abort are all `Brain.warm_prefix` (`app.py`), and what is here is
    only WHEN to call it and WHAT to read around it.
    """

    def __init__(
        self,
        brain: Any,
        *,
        period_s: float = PREFIX_WARM_PERIOD_S,
        tick_s: float = TICK_S,
        clock: Callable[[], float] = time.monotonic,
        counters: Callable[[], tuple[float, float] | None] | None = None,
    ) -> None:
        self.brain = brain
        self.period_s = max(0.0, float(period_s))
        self.tick_s = max(0.1, float(tick_s))
        self.clock = clock
        #: Injected by the tests; `None` means "scrape the configured Tier A".
        self._counters = counters
        self._started_at = clock()
        self._task: asyncio.Task[None] | None = None
        #: BRIEF 665: were the OTHER sessions' runs in flight at the last tick?
        #: Its fall from true to false is the end of a burst.
        self._others_busy = False
        #: BRIEF 665: the warm in flight, so a bid and a burst end that meet
        #: share one request rather than sending two.
        self._inflight: asyncio.Task[Any] | None = None
        self.triggers: dict[str, int] = {}
        #: `/health.prefix_warm_periodic`.
        self.ticks = 0
        self.warms = 0
        self.errors = 0
        self.held: dict[str, int] = {}
        self.last_hold: str | None = None
        self.last: dict[str, Any] | None = None

    # -- the guard ---------------------------------------------------------

    def hold(self, now: float | None = None, *, interval: bool = True) -> str | None:
        """Why this tick must NOT warm, or `None` if it may. Never raises.

        The order is deliberate -- cheapest first, and `HELD_INTERVAL` last so
        the counters say "there was a session and a quiet engine, it was just
        too soon" rather than hiding that behind a timer.

        **The interval is one number, not two.** The requirement is both "warm
        every 120 s" and "at least 120 s since the last warm of ANY kind, so it
        never piles onto the fold's own re-warm", and both are satisfied by
        measuring from `Brain._warm_last_at` -- which every warm on every path
        stamps, because they all go through `warm_prefix`. A fold that
        re-warms at t+30 pushes this loop's next fire to t+150 for free.
        """
        at = self.clock() if now is None else float(now)
        if self.period_s <= 0:
            return HELD_OFF
        if not getattr(self.brain, "ready", False):
            # The startup warm has not landed. Nothing to keep resident yet,
            # and a second warm beside it is contention for the same prefix.
            return HELD_NOT_READY
        #: **THE MICROPHONE GUARD IS GONE (TASK 143 ITEM 4, ruled 2026-10-05).**
        #: It read `if self.open_mics() <= 0: return HELD_NO_VOICE`, and it was
        #: exactly true at the moment the robot most needed the prefix: the
        #: ARRIVAL GREETING is the one turn that happens BEFORE any microphone
        #: socket exists, because the robot notices him by camera and speaks
        #: first. Measured 2026-10-05: no tier-A call at all between
        #: 04:01:01.345Z and 06:16:44.557Z, and the greeting then paid
        #: `prompt_tokens 22882, cached_tokens 0, ttft 12423.794` -- a full cold
        #: prefill at ~1,840 tok/s -- while the three warms that followed it 2 to
        #: 6 s later, at the SAME prompt size, read `cached 20800/22400/24000`
        #: and ttft 1853/2370/348 ms. The gaps the guard made over four days of
        #: consecutive `periodic=1` rows were 22.8 h, 11.0 h, 7.5 h, 3.4 h,
        #: 2.6 h, 2.4 h, 1.9 h and 1.7 h.
        #:
        #: So the loop now runs whenever the brain is up and no voice turn is in
        #: flight. **"NO VOICE TURN IN FLIGHT" IS THE TWO CHECKS BELOW AND NOT A
        #: COMMENT**: `voice_admission.busy()` is the flag the voice gateway
        #: raises on an arriving turn, and `runs_in_flight()` is the engine's own
        #: active-or-queued registry, which FAILS CLOSED (an unreadable registry
        #: counts as busy). Both predate this change and both are driven SHUT
        #: and OPEN by their own tests in this module's test file.
        #:
        #: The interval is untouched, and so are the four structures in the
        #: module docstring that stop a warm delaying a turn's first token --
        #: none of them was the microphone.
        admission = getattr(self.brain, "voice_admission", None)
        if admission is not None and admission.busy():
            admission.warm_held += 1
            return "voice_admission"
        if self.runs_in_flight() > 0:
            return HELD_RUN_IN_FLIGHT
        if not interval:
            # BRIEF 665: a burst end or a bid. Its moment is the reason, so the
            # interval is not asked; the guards above still are.
            return None
        last = getattr(self.brain, "_warm_last_at", None)
        since = at - (self._started_at if last is None else float(last))
        if since < self.period_s:
            return HELD_INTERVAL
        return None

    def open_mics(self) -> int:
        """Open microphone sockets, from the registry the gateway writes.

        **A READING, NOT A GUARD, SINCE TASK 143 ITEM 4.** `hold()` no longer
        consults it; it is kept and put on `snapshot()` because a reader who
        sees warms firing in an empty house will want to know whether anyone is
        connected at all, and because the `bytes_` lesson below is a measured
        one that would be lost with the method -- it is still driven through
        this call by `tests/test_prefix_warm_periodic.py`.

        `IngestRegistry.open_mics` (`gateway_voice/ingest.py`) -- the
        in-process object `/health.voice.mic_ingest` is a `snapshot()` OF, and
        therefore the authoritative signal rather than the dict rendered from
        it. It is armed in `VoiceSession.__init__` when the socket opens and
        closed in the session's teardown, so it cannot outlive a socket.

        **INCLUDING A SOCKET THAT HAS NEVER RECEIVED A BYTE, and that is the
        whole of this guard's history.** It shipped counting only sockets with
        `bytes_` on them, which is "audio has already arrived at some point",
        and a fresh socket fails that until the moment someone speaks. The
        session that ordered this module sat 70 minutes from restart to
        Ryan's first word: this loop would have held "no voice session" for
        every tick of it and the 2,813 ms first call would have happened
        anyway. Measured on the shipped build at 01:17:42Z -- 44 ticks, 0
        warms, 43 holds, one socket open the entire time.

        `open_mics` and not `len(_open)`: the Pi opens one socket per REPLY as
        well (contract 2.3), and the registry now tells the two apart by the
        only thing that ever distinguishes them -- a `tts` request on a socket
        that has carried no audio. `ingest.py:open_mics` has the argument, and
        that is where it belongs: this method must stay a read.
        """
        try:
            from ..gateway_voice.ingest import INGEST

            return int(INGEST.open_mics())
        except Exception:  # noqa: BLE001 - a registry that cannot be read is no session
            return 0

    def own_session(self) -> str | None:
        """BRIEF 665: the session whose prefix this loop keeps. `None` when the
        brain names none (a bare double), which keeps the old reading: every
        session counts."""
        name = getattr(getattr(self.brain, "config", None), "session_id", None)
        return str(name) if name else None

    def _busy_sessions(self) -> list[str]:
        engine = getattr(self.brain, "engine", None)
        if engine is None:
            return []
        return [session_id for session_id in engine.sessions()
                if engine.active_run_id(session_id) or engine.queued_run_id(session_id)]

    def others_in_flight(self) -> int:
        """BRIEF 665: sessions OTHER than his with a run active or queued -- the
        inner voice's passes, a probe. Read only to see a burst end; it never
        holds a warm. An unreadable registry reads 0 here: the burst end it
        would miss is caught by the next periodic warm."""
        own = self.own_session()
        try:
            return sum(1 for s in self._busy_sessions() if own is None or s != own)
        except Exception:  # noqa: BLE001 - a reading, never a guard
            return 0

    def runs_in_flight(self) -> int:
        """HIS session's run active or queued. **Fails closed.**

        BRIEF 665: until it, this counted every session, so the inner voice's
        run on `reachy-iv` stopped the warm of his prefix for the whole of its
        burst -- the 20 to 57 passes that evicted it. A run on his own session
        still holds it: that run's own prefill is on his prefix.

        `RunEngine.active_run_id` is `session.active is not None and not
        finalized` (`engine.py:4108`), which is the same test the floor gate's
        `robot_busy` makes, and `queued_run_id` catches the turn that has been
        admitted behind it. An engine that raises returns 1: the guard's job
        is to keep a warm off a busy engine, so the unreadable case must be
        the busy one.
        """
        own = self.own_session()
        try:
            return sum(1 for s in self._busy_sessions() if own is None or s == own)
        except Exception:  # noqa: BLE001 - see the docstring: unreadable is busy
            log.debug("periodic warm: the engine's run registry could not be read",
                      exc_info=True)
            return 1

    # -- one tick ----------------------------------------------------------

    async def tick(self, now: float | None = None) -> dict[str, Any] | None:
        """One guarded warm, or `None`. Never raises except `CancelledError`.

        Returns the row `warm_prefix` wrote -- the same dict `/health
        .prefix_warm` points at -- with this module's four keys added to it.
        """
        self.ticks += 1
        #: BRIEF 665: THE END OF A BURST. The other sessions' runs (the inner
        #: voice's passes) were in flight at the last tick and are not now:
        #: their prefill is what moved his blocks toward the head of the
        #: engine's LRU queue, so his prefix is warmed now, not at the interval.
        others = self.others_in_flight()
        burst_end = self._others_busy and others == 0
        self._others_busy = others > 0
        reason = self.hold(now, interval=not burst_end)
        if reason is not None:
            self.held[reason] = self.held.get(reason, 0) + 1
            self.last_hold = reason
            if burst_end:
                # Not owed later: a hold here is his own run (its prefill is
                # on his prefix) or his voice (his turn's prefill is).
                self._others_busy = False
            return None
        self.last_hold = None
        return await self._shared(TRIGGER_BURST_END if burst_end else TRIGGER_PERIODIC)

    async def restore(self, trigger: str = TRIGGER_BID) -> dict[str, Any] | None:
        """BRIEF 665: warm his prefix NOW, and return when that warm has finished.

        The decider's bid awaits this before anything goes out, so his answer
        meets a resident prefix and the bid's only wait is this warm's own
        length (p50 256 ms when his prefix is held, the full prefill when it
        is not -- which is then paid before he speaks rather than after).
        `None` without a request when a guard holds: his own run in flight
        (its prefill is on his prefix), his voice, the brain not ready, the
        loop off. A warm already in flight is shared, never doubled.
        """
        reason = self.hold(interval=False)
        if reason is not None:
            self.held[reason] = self.held.get(reason, 0) + 1
            self.last_hold = reason
            return None
        return await self._shared(trigger)

    async def _shared(self, trigger: str) -> dict[str, Any] | None:
        #: BRIEF 900: a landed reply's warm of his rows in flight is the warm
        #: this one would send: share it, never a second beside it.
        landed_of = getattr(self.brain, "landed_warm_in_flight", None)
        landed = landed_of(self.own_session()) if callable(landed_of) else None
        if isinstance(landed, asyncio.Task):
            self.triggers[trigger] = self.triggers.get(trigger, 0) + 1
            try:
                return await asyncio.shield(landed)
            except asyncio.CancelledError:
                if landed.cancelled():  # superseded by a newer head: not ours
                    return None
                raise
        task = self._inflight
        if task is None or task.done():
            task = asyncio.get_running_loop().create_task(self._warm(trigger))
            self._inflight = task
        return await asyncio.shield(task)

    async def _warm(self, trigger: str) -> dict[str, Any] | None:
        """One warm of his prefix, with the probe around it."""
        self.triggers[trigger] = self.triggers.get(trigger, 0) + 1
        before = await self._read_counters()
        #: What the gateway resolved from the provider below, at ledger-row
        #: time. Empty means the row was never built -- a warm that was
        #: deferred or held and therefore made no call at all -- and the
        #: fallback under `after` closes the window here instead.
        seen: dict[str, Any] = {}
        provider = row_provider(self._counters_now, before,
                                periodic=True, seen=seen)
        row: dict[str, Any] | None = None
        try:
            #: BRIEF 665: `audio_ok` -- the robot's audio (a bid's, a reply's)
            #: does not defer this warm. The voice model is on gx10-2; the
            #: reply's own Tier A decode is a run on his session, and
            #: `hold()` already refuses while one is in flight.
            row = await self.brain.warm_prefix(ledger_extra=provider, audio_ok=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - `warm_prefix` swallows its own
            self.errors += 1
            log.warning("periodic warm: the warm raised (%s); the loop continues", exc)
            return None
        if isinstance(row, dict):
            if not seen:
                # No ledger row was built for this warm, so nothing resolved
                # the provider: the window closes here, around the call,
                # exactly as it did before the row carried these fields.
                after = await self._read_counters()
                seen[WARM_PERIODIC] = True
                seen.update(cache_deltas(before, after, row.get("prompt_tokens")))
            row.update(seen)
            row[WARM_TRIGGER] = trigger
            self.last = {
                "at": time.time(),
                "ok": bool(row.get("ok")),
                "ms": row.get("ms"),
                "prompt_tokens": row.get("prompt_tokens"),
                "cached_tokens": row.get("cached_tokens"),
                WARM_UNCACHED: row.get(WARM_UNCACHED),
                WARM_UNCACHED_CLEAN: row.get(WARM_UNCACHED_CLEAN),
                #: TASK 46, the tail item. Which SHAPE the number above was
                #: measured in, beside the number itself. `uncached` is an
                #: eviction signal only on `true`: with the turn tail on it is
                #: `~310 + the eviction` and a resident prefix is
                #: indistinguishable from an evicted one.
                WARM_SEALED_TAIL: row.get(WARM_SEALED_TAIL),
                WARM_TRIGGER: trigger,
            }
        self.warms += 1
        if isinstance(row, dict) and row.get("ok"):
            log.info(
                "periodic warm: %s ms, prompt %s / cached %s, uncached %s%s%s "
                "(every %.0f s while no voice turn is in flight; %d open mic(s))",
                row.get("ms"), row.get("prompt_tokens"), row.get("cached_tokens"),
                row.get(WARM_UNCACHED),
                "" if row.get(WARM_UNCACHED_CLEAN) is not False else " DIRTY",
                "" if row.get(WARM_SEALED_TAIL) is not False else " FULL-TAIL",
                self.period_s, self.open_mics(),
            )
        return row

    def _counters_now(self, timeout: float = ROW_TIME_TIMEOUT_S
                      ) -> tuple[float, float] | None:
        """`(queries_total, hits_total)`, read on THIS thread. Never raises.

        The blocking form, for the one caller that has no `await` available:
        `row_provider`, inside the gateway's `finally`. `ROW_TIME_TIMEOUT_S`
        rather than `METRICS_TIMEOUT_S` because that caller is on the event
        loop -- see the constant.
        """
        if self._counters is not None:
            try:
                return self._counters()
            except Exception:  # noqa: BLE001 - a probe never costs a warm
                return None
        url = getattr(getattr(self.brain, "config", None), "tier_a_url", None)
        if not url:
            return None
        from .align import prefix_cache_totals

        try:
            return prefix_cache_totals(url, timeout=timeout)
        except Exception:  # noqa: BLE001 - a probe never costs a warm
            return None

    async def _read_counters(self) -> tuple[float, float] | None:
        """`(queries_total, hits_total)` from Tier A's `/metrics`, or `None`.

        Off the event loop: it is a synchronous `httpx` GET, and the loop this
        runs on is the one serving the microphone. Called BEFORE the request
        goes out, where a thread hop costs the warm nothing.
        """
        if self._counters is not None:
            return self._counters_now()
        try:
            return await asyncio.to_thread(self._counters_now, METRICS_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - a probe never costs a warm
            return None

    # -- the loop ----------------------------------------------------------

    async def run(self) -> None:
        """Tick for ever. Cancellation is the only way out."""
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - `tick` already swallows
                self.errors += 1
                log.exception("periodic warm: the tick raised; the loop continues")
            await asyncio.sleep(self.tick_s)

    def start(self) -> asyncio.Task[None] | None:
        """Create the loop task on the running loop. Idempotent.

        `None` when the period is 0: a loop that can never fire is not
        started, so `/health` distinguishes "off" from "never due".
        """
        if self.period_s <= 0:
            return None
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="prefix-warm-periodic")
            log.info(
                "periodic warm: every %.0f s while no voice turn is in flight "
                "(tick %.0f s; the microphone guard came off in task 143 item 4)",
                self.period_s, self.tick_s)
        return self._task

    async def stop(self) -> None:
        """Cancel the loop and join it. Always returns."""
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    # -- what a reader sees ------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """`/health.prefix_warm_periodic`."""
        last = getattr(self.brain, "_warm_last_at", None)
        return {
            "running": self._task is not None and not self._task.done(),
            "period_s": self.period_s,
            "tick_s": self.tick_s,
            "ticks": self.ticks,
            "warms": self.warms,
            "errors": self.errors,
            #: Why the ticks that did nothing did nothing, by reason. This is
            #: the field that answers "it has never fired" without a log dive.
            "held": dict(self.held),
            #: BRIEF 665: warms sent, by why (periodic, burst_end, bid).
            "triggers": dict(self.triggers),
            "last_hold": self.last_hold,
            #: TASK 143 ITEM 4: a READING now, not a guard. The loop warms with
            #: this at 0 -- that is the whole of the change -- and a reader
            #: seeing warms in an empty house can tell "nobody is connected"
            #: from "a session is open and quiet" without a log dive.
            "open_mics": self.open_mics(),
            "since_last_warm_s": (
                None if last is None else round(self.clock() - float(last), 1)
            ),
            #: The last periodic warm's own numbers, including what it
            #: measured the eviction to be.
            "last": self.last,
        }
