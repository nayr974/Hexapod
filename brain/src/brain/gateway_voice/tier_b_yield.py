"""Brief 673: the early judgement yields to the voice.

THE EVIDENCE (213 replies since 645, read on gx10-1). Clause 0's voice first
byte with a Tier B call in flight at its request: n=41, p50 892 ms, p95 2,017;
with none: n=172, p50 587, p95 791. Tier B (the 35B-A3B container) decodes on
gx10-2's GPU beside the voice (TTS), so a call already out when clause 0's
request leaves is prefilling or decoding in front of it. 38 of the 41 were the
commit-time judgement (645's `late_context`).

THE RULE. When clause 0's voice request is about to leave, every Tier B call
the brain has in flight that may yield is aborted, and each is re-issued ONCE
when the voice's first byte has arrived. A call that answered before the cut
is untouched (it is not in flight). What re-issues is the caller's own call,
unchanged: the judgement by `LateContext.yield_to_voice`, every other one by
`ModelGateway.yield_to_voice`. A result that comes back too late for the reply
is simply too late (645's rules route it: kept, for 646).

WHAT CAN BE IN FLIGHT AT THAT INSTANT, read off the same 42 replies (a call
whose span held clause 0's request instant): `late_context` 38 (priority 0,
the turn's path, started at his commit); `exchange_appraisal` 15 and
`curiosity_answer` 14 (priority 1, started at this reply's last token, which on
a short reply or a voice behind its text comes before clause 0 leaves);
`mind.intent` 3 and `subconscious` 1 (priority 1, the mind's). Each of those
yields. Not yielded, by rule: the floor classifier (`TURN_PATH_KINDS`: it
decides whether his next words are to the robot) and any priority-0 call that
is not the judgement (the reply's own camera look: his answer waits on it);
a STREAM on Tier B (the history fold) is deferrable work that the reply
becoming certain already aborted (598); the afterthought (646) is stopped by
the reply becoming certain; perception's scene gist is its own process and
reads the published reply hold (600).

WHERE IT HOOKS IN. `around()` wraps clause 0's engine stream, on both routes
clause 0 can leave by: `presynth.FirstClause._pump` (before the socket
attached, 663) and `VoiceSession._clause_stream` (the socket's own request).
An ADOPTED presynthesis is not a request; it left at the cut, so it is not
wrapped a second time. The window opens on the stream's first iteration,
which is the instant the engine is asked, and closes on its first non-empty
chunk -- the voice's first byte. A stream that ends, fails or is cancelled
before any byte closes it as well, and `YIELD_MAX_S` bounds it whatever
happens, so a yielded call is never parked for longer.

His onset cancels a yielded judgement as it cancels any (decision 216: his
voice cancels anything that delays it): `LateContext.on_onset` reaches the
judgement's own task, the wait for the first byte included.

675b PART 4: THE EXCHANGE'S CONSUMERS WAIT FOR THE VOICE. 675b's read (23
replies): the one Tier B call over clause 1+ synthesis was the reply's own
afterthought (646), on 21 of 23 clause 1s, ~1.24 s long, and the voice's
chunk gaps under it were a median 904 ms against 458 (0.72x real time against
1.25x): the mid-clause dropouts. So the exchange_done chain (`exchange_chain`:
the afterthought first, then the appraisal and the answer judgement) starts
when the reply's LAST clause synthesis has finished -- the voice's last chunk
received (`voice_done`, from `VoiceSession`) -- not when its text is final. A
reply with no speaking socket starts them at text-final as before. His onset
before that drops the afterthought (it would have been cancelled) and starts
the rest, which wait out his turn on 598's hold as they always have. A reply
whose voice never reports its end starts them at `AFTER_VOICE_MAX_S`. The
reply's own fold is not an exchange consumer and is untouched. A correction
is therefore spoken about 1.2 s later (planning accepted).

BRIEF 694 (3): THE JUDGEMENT GOES AGAIN AT CLAUSE 0'S LAST CHUNK. A Tier B
call overlapping a clause's synthesis made it dry on 61% of clauses against
22% without (11-28 22:08Z on), and the re-issued judgement at the first byte
lands on clause 0's own synthesis. So a window also ENDS: `end` at clause 0's
last engine chunk (the stream exhausted), or as it fails or is cancelled, or
at `YIELD_LAST_MAX_S` from the request whatever happens; `wait_last` waits for
that. `LateContext` re-issues on it; every other consumer still goes at the
first byte (`ModelGateway.yield_to_voice`, unchanged).
`BRAIN_VOICE_YIELD_TO_LAST_CHUNK=0` is 673's first byte exactly (220: on).

BRIEF 749: TIER B WORKS WHILE THE VOICE SYNTHESISES. 744's fast mask and
748's collision change free gx10-2's GPU for the second model beside the
voice, so 675b's hold and 673's yield are a console setting read live,
`voice.tier_b` (`MODE_KNOB`): `share` (the default) or `hold` (today's, the
way back). Under SHARE (`sharing`): clause 0 aborts nothing (`leaving` opens
no window: the late context and the gateway's yielding calls run on); the
exchange's consumers -- the afterthought, the after-exchange judgement, the
appraisal -- start at text-final (`after_voice`); a deferrable Tier B call is
neither held by the audio hold nor aborted by a reply becoming certain
(`gateway._check_ambient_hold`, `_register_ambient`, `abort_deferrable`), and
the Tier B callers' `wait_to_start(tier_b=True)` (the judgement, the
appraisal, the follower's note, the subconscious; not the afterthought's
offer, which waits for the audio's end in either mode) and the
history fold on Tier B (`app._speech_deferring`) wait only while his own turn
is in flight. HIS SPEECH ONSET cancels what it cancels today under either
mode (decision 216: what delays HIS turn): every `on_onset` is untouched.
The knob's applier sets `TIER_B_YIELD.mode`; the brain reads the row at
start. Under HOLD everything above is as before.

THE SWITCH (decision 220: lands on). `BRAIN_VOICE_TIER_B_YIELD=0` in the
brain's environment and a restart restores 645's judgement running beside the
voice, and the exchange's consumers to text-final; read per use, so a test
can set it.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

log = logging.getLogger(__name__)

__all__ = [
    "AFTER_VOICE_MAX_S",
    "BOUND",
    "ENDED",
    "FIRST_BYTE",
    "LAST_CHUNK",
    "LAST_ENV",
    "YIELD_LAST_MAX_S",
    "last_enabled",
    "TIER_B_YIELD",
    "YIELD_ENV",
    "YIELD_MAX_S",
    "TierBYield",
    "Window",
    "enabled",
    "exchange_chain",
]

#: The back-out. On by default (decision 220).
YIELD_ENV = "BRAIN_VOICE_TIER_B_YIELD"
#: BRIEF 749: the console setting and its two values.
MODE_KNOB = "voice.tier_b"
SHARE = "share"
HOLD = "hold"
MODES = (SHARE, HOLD)
_OFF = ("0", "false", "no", "off")

#: The longest a yielded call waits for the voice's first byte. The overlap
#: p95 was 2,017 ms; with nothing in flight it was 791. Two seconds is a voice
#: that is not coming soon, and the call goes again then.
YIELD_MAX_S = 2.0

#: BRIEF 694 (3): the longest a judgement waits for clause 0's LAST chunk,
#: from the request. 11-28 22:08Z on (99 replies), clause 0's request to its
#: last chunk was a median 1.8 s, p95 3.8 s, at most 5.1 s; past this the
#: voice is not ending soon and the judgement goes.
YIELD_LAST_MAX_S = 8.0
#: The back-out for (3): off is 673's first byte.
LAST_ENV = "BRAIN_VOICE_YIELD_TO_LAST_CHUNK"

#: The longest the exchange's consumers wait for a reply's last chunk: past
#: it the voice is not going to report one (a socket gone mid-reply), and
#: they start.
AFTER_VOICE_MAX_S = 120.0
#: How many finished replies the hub remembers, for a chain registered after
#: its voice already ended (a barge's cancel reaches the socket first).
_DONE_KEPT = 64

#: How a window closed.
FIRST_BYTE = "first byte"
ENDED = "ended without a byte"
BOUND = "bound"
#: BRIEF 694 (3): how a window ENDED -- clause 0's stream gave its last chunk.
LAST_CHUNK = "last chunk"


def enabled(env: Any = None) -> bool:
    value = (env if env is not None else os.environ).get(YIELD_ENV, "")
    return str(value).strip().lower() not in _OFF


def sharing() -> bool:
    """BRIEF 749: does Tier B share gx10-2's GPU with the voice (`share`)?
    The process hub's mode, set live by the knob's applier."""
    return TIER_B_YIELD.mode != HOLD


def set_mode(value: Any) -> str:
    """BRIEF 749: the knob's applier. An unknown value is `share`, the
    default. Returns the mode set."""
    mode = str(value or "").strip().strip('"').lower()
    TIER_B_YIELD.mode = mode if mode in MODES else SHARE
    return TIER_B_YIELD.mode


def last_enabled(env: Any = None) -> bool:
    """`BRAIN_VOICE_YIELD_TO_LAST_CHUNK`. **On** unless told otherwise (694)."""
    value = (env if env is not None else os.environ).get(LAST_ENV, "")
    return str(value).strip().lower() not in _OFF


class Window:
    """One clause 0's request, from the instant it leaves to its first byte."""

    def __init__(self, hub: TierBYield, run_id: str | None, bound_s: float,
                 last_bound_s: float = YIELD_LAST_MAX_S) -> None:
        self.hub = hub
        self.run_id = run_id
        self.opened_at = time.monotonic()
        self.closed_by: str | None = None
        #: BRIEF 694 (3): how clause 0's stream ended; `None` while it runs.
        self.ended_by: str | None = None
        self.ended_at: float | None = None
        #: The calls that yielded to it, by consumer.
        self.yielded: list[str] = []
        self._done = asyncio.Event()
        self._ended = asyncio.Event()
        self._timer: asyncio.TimerHandle | None = None
        self._last_timer: asyncio.TimerHandle | None = None
        with contextlib.suppress(RuntimeError):
            loop = asyncio.get_running_loop()
            self._timer = loop.call_later(bound_s, self.close, BOUND)
            self._last_timer = loop.call_later(
                max(bound_s, last_bound_s), self.end, BOUND)

    @property
    def open(self) -> bool:
        return self.closed_by is None

    def close(self, why: str) -> None:
        """Idempotent; the first reason wins."""
        if self.closed_by is not None:
            return
        self.closed_by = why
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._done.set()
        self.hub._closed(self, why)

    async def wait(self) -> None:
        """Until the voice's first byte (or the window's end, or its bound)."""
        await self._done.wait()

    def end(self, why: str) -> None:
        """BRIEF 694 (3): clause 0's stream is over. Idempotent; first wins.
        It closes the first-byte window too, if a byte never came."""
        if self.ended_by is not None:
            return
        self.close(ENDED if why != BOUND else BOUND)
        self.ended_by = why
        self.ended_at = time.monotonic()
        if self._last_timer is not None:
            self._last_timer.cancel()
            self._last_timer = None
        self._ended.set()

    async def wait_last(self) -> None:
        """BRIEF 694 (3): until clause 0's LAST chunk (or the stream's end,
        or `YIELD_LAST_MAX_S`). With the switch off, the first byte."""
        if not last_enabled():
            await self.wait()
            return
        await self._ended.wait()

    def took(self, consumer: str) -> None:
        """A call of `consumer` was aborted for this window."""
        self.yielded.append(consumer)
        self.hub._count("yielded", consumer)

    def reissued(self, consumer: str) -> None:
        """That call went again, once."""
        self.hub._count("reissued", consumer)

    def held(self, consumer: str) -> None:
        """That call was due again, but the audio hold (6.1) refused it: the
        robot was speaking by then, and its owner asks after the reply."""
        self.hub._count("held", consumer)


Listener = Callable[[Window], int]


class TierBYield:
    """The process's one hub: who yields, and what it cost."""

    def __init__(self, *, bound_s: float = YIELD_MAX_S) -> None:
        self.bound_s = float(bound_s)
        #: BRIEF 749: `share` or `hold` (`voice.tier_b`); the process hub's
        #: is the setting (`sharing`), whichever hub asks.
        self.mode = SHARE
        self._listeners: dict[Any, Listener] = {}
        self.counts: dict[str, Any] = {
            "windows": 0, "yielded": 0, "reissued": 0, "held": 0, "in_time": 0,
            "too_late": 0,
            "closed": {}, "by_consumer": {},
            "after_voice": {"deferred": 0, "last_chunk": 0, "text_final": 0, "onset": 0,
                            "bound": 0}}
        #: 675b part 4: run id -> (start, its bound timer), and the runs whose
        #: voice has ended.
        self._after: dict[str, tuple[Callable[[bool], None], Any]] = {}
        self._voiced: dict[str, None] = {}

    def listen(self, listener: Listener, *, key: Any = None) -> None:
        """`listener(window)` aborts what it has in flight and returns how
        many; it never raises into the voice (and is guarded if it does).
        One listener per `key` (default: the listener itself); the last wins."""
        self._listeners[listener if key is None else key] = listener

    def unlisten(self, key: Any) -> None:
        self._listeners.pop(key, None)

    def leaving(self, run_id: str | None = None) -> Window | None:
        """Clause 0's request is about to leave. None when the switch is off.
        Synchronous: every abort is a cancel, made before the request."""
        if not enabled() or sharing():
            #: BRIEF 749: under share nothing yields to clause 0.
            return None
        window = Window(self, run_id, self.bound_s)
        self.counts["windows"] += 1
        for listener in list(self._listeners.values()):
            try:
                listener(window)
            except Exception:  # noqa: BLE001 - a yield never costs the voice
                log.exception("voice: a Tier B yield failed")
        if window.yielded:
            log.info("voice: clause 0 of %s leaving; Tier B yielded: %s",
                     run_id, ", ".join(window.yielded))
        return window

    async def around(self, stream: Any, *, run_id: str | None = None) -> AsyncIterator[bytes]:
        """Clause 0's engine stream, with the window around its request."""
        window = self.leaving(run_id)
        opened = window
        ended = ENDED
        try:
            if window is not None and window.yielded:
                #: Let the cancelled calls take their cancel (and close their
                #: connections) before the voice's request is built.
                await asyncio.sleep(0)
            async for pcm in stream:
                if pcm and window is not None:
                    window.close(FIRST_BYTE)
                    window = None
                yield pcm
            # BRIEF 694 (3): the engine gave its last chunk of clause 0.
            ended = LAST_CHUNK
        finally:
            if window is not None:
                window.close(ENDED)
            if opened is not None:
                opened.end(ended)

    # -- 675b part 4: the exchange's consumers wait for the last chunk ------

    def after_voice(self, run_id: str, start: Callable[[bool], None], *,
                    speaking: bool) -> None:
        """Run `start(by_onset)` when `run_id`'s voice has received its last
        chunk; at once when nothing speaks it, the switch is off, or its voice
        has already ended. Never raises."""
        try:
            av = self.counts["after_voice"]
            #: BRIEF 749: under share the exchange starts when it is due.
            if not speaking or not enabled() or sharing() or not run_id:
                av["text_final"] += 1
                start(False)
                return
            if run_id in self._voiced:
                av["last_chunk"] += 1
                start(False)
                return
            timer = None
            with contextlib.suppress(RuntimeError):
                timer = asyncio.get_running_loop().call_later(
                    AFTER_VOICE_MAX_S, self._release, run_id, "bound", False)
            self._after[run_id] = (start, timer)
            av["deferred"] += 1
        except Exception:  # noqa: BLE001 - an exchange never costs the turn
            log.exception("voice: the exchange of %s was not deferred", run_id)

    def voice_done(self, run_id: str | None) -> None:
        """`run_id`'s last clause synthesis has finished (its last chunk is
        in), or its reply ended without one. Idempotent; never raises."""
        if not run_id:
            return
        self._voiced[run_id] = None
        while len(self._voiced) > _DONE_KEPT:
            self._voiced.pop(next(iter(self._voiced)))
        self._release(run_id, "last_chunk", False)

    def on_onset(self) -> int:
        """His onset: every chain still waiting starts now, without its
        afterthought. The number released."""
        released = 0
        for run_id in list(self._after):
            self._release(run_id, "onset", True)
            released += 1
        return released

    def _release(self, run_id: str, why: str, by_onset: bool) -> None:
        entry = self._after.pop(run_id, None)
        if entry is None:
            return
        start, timer = entry
        if timer is not None:
            timer.cancel()
        self.counts["after_voice"][why] += 1
        try:
            start(by_onset)
        except Exception:  # noqa: BLE001 - an exchange never costs the voice
            log.exception("voice: the exchange of %s did not start", run_id)

    def outcome(self, in_time: bool) -> None:
        """A re-issued judgement answered while the reply was still being
        written (`in_time`), or after its last token (too late)."""
        self.counts["in_time" if in_time else "too_late"] += 1

    def _count(self, key: str, consumer: str) -> None:
        self.counts[key] += 1
        by = self.counts["by_consumer"].setdefault(
            consumer, {"yielded": 0, "reissued": 0, "held": 0})
        by[key] += 1

    def _closed(self, window: Window, why: str) -> None:
        closed = self.counts["closed"]
        closed[why] = closed.get(why, 0) + 1

    def health(self) -> dict[str, Any]:
        """A copy, for `/health.voice.tier_b_yield`."""
        counts = {k: (dict(v) if isinstance(v, dict) else v) for k, v in self.counts.items()}
        return {"enabled": enabled(), "mode": TIER_B_YIELD.mode, **counts}


def exchange_chain(hooks: list[Callable[..., Any]], *, afterthought: Any,
                   speaking: Callable[[str], bool],
                   hub: TierBYield | None = None) -> Callable[..., None]:
    """675b part 4: the engine's `exchange_done`, whose `hooks` (the
    afterthought first) start at the reply's last chunk under `hub`, or at
    text-final when `speaking(session_id)` says no socket speaks it. Released
    by his onset, the `afterthought` hook is skipped."""

    def exchange_done(**exchange: Any) -> None:
        def start(by_onset: bool) -> None:
            for hook in hooks:
                if by_onset and hook == afterthought:
                    continue
                try:
                    hook(**exchange)
                except Exception:  # noqa: BLE001 - one consumer never costs the other
                    log.exception("the exchange could not be handed to %r", hook)

        try:
            spoken = bool(speaking(str(exchange.get("session_id") or "")))
        except Exception:  # noqa: BLE001 - unknown is unspoken: start now
            spoken = False
        (hub or TIER_B_YIELD).after_voice(str(exchange.get("run_id") or ""), start,
                                          speaking=spoken)

    return exchange_done


#: The process's hub. `brain.app` makes the late context and the gateway
#: listen; clause 0's two request sites open its windows.
TIER_B_YIELD = TierBYield()
