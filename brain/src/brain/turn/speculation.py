"""BRIEF 672: the reply starts being written while it waits to be sure he has
finished.

HIS WORDS (2026-11-28): "Are there any other things we could do to shave that
down or lower the apparent latency". The filmed turns spend their first 1.4 s
in series: half a second of silence to be sure he has finished, then the
model's first token. This module lets the two overlap.

THE SPECULATIVE START. When his speech pauses (`gateway_voice.speculate`'s
`PauseWatch`, a few VAD windows under the threshold, before the turn-end rules
have decided), the gateway hands the engine the turn the transcript so far
would make (`RunEngine.speculate`). The engine assembles it EXACTLY as a
committed turn's first request is assembled -- the same `_build_base`, the same
tool list, the same request shape, recall read the same way -- and sends it to
Tier A. Its deltas go into a buffer (`Speculation.items`) and nowhere else:
nothing is emitted, spoken, persisted or executed. A tool call it asks for is
a delta in the buffer like any other, and only the adopting run's own tool
loop can run it.

KEPT OR THROWN AWAY BY THE COMMIT. At the committed turn's FIRST request
(`RunEngine._claim_speculation`), the running request BECOMES the turn's
request when two things hold, and is aborted otherwise:

1. THE SAME ASSEMBLY INPUTS (`key`): the exact final text (after the second
   listen and the name fix-up), the directive, the resolved speaker label, the
   recall block, the late tail and the invited reads. When they agree, the run
   takes the speculation's assembled messages as its own base
   (`RunEngine._messages_for`), so the live blocks are the ones read at the
   pause -- the clock to the minute, the room up to ~0.6 s older.
2. THE SAME REQUEST (`wire_body`): with the base shared, the run's own request
   1 is built by the same builder, and every field that goes on the wire --
   messages, tools, max_tokens, sampling, thinking, continuation -- must be
   byte-identical to what the speculation sent. A different pacing shape, a
   different tool list, anything: aborted.

The adopted run reads the buffer and then the live stream through `Replay`,
from wherever it has got to.

IT COSTS HIM NOTHING. A speculation is never waited for: a run whose first
request comes before the speculation has one to compare against aborts it
(`not_ready`). Every voice admission on another session aborts it (`yielded`,
the ambient rule of decision 216 applied to it), and so does his own voice
going on (`more_speech`), a changed final (`changed_final`), a refused turn
(`refused`) and a TTL nobody claimed it within (`expired`). An abort cancels
the pump task and does not wait for it. It is sent at the turn's own wire
priority because, once adopted, it IS his request and a running request
cannot be re-prioritised.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import logging
import secrets
from typing import Any

log = logging.getLogger(__name__)

__all__ = [
    "CAUSES",
    "CAUSE_CHANGED",
    "CAUSE_CLOSED",
    "CAUSE_ERROR",
    "CAUSE_EXPIRED",
    "CAUSE_MORE_SPEECH",
    "CAUSE_NOT_READY",
    "CAUSE_PROMPT",
    "CAUSE_REFUSED",
    "CAUSE_SUPERSEDED",
    "CAUSE_UNSUPPORTED",
    "CAUSE_YIELDED",
    "CONSUMER",
    "TTL_S",
    "Replay",
    "Speculation",
    "SpeculationStats",
    "wire_body",
]

#: The final the commit produced is not the text the pause produced.
CAUSE_CHANGED = "changed_final"
#: His voice went on after the pause (the VAD's resume).
CAUSE_MORE_SPEECH = "more_speech"
#: The addressing gates (or the empty-final rule) refused the committed turn.
CAUSE_REFUSED = "refused"
#: Same text, but an assembly input or a wire field of request 1 differs.
CAUSE_PROMPT = "prompt_differs"
#: A voice turn on another session was admitted: his voice wins (decision 216).
CAUSE_YIELDED = "yielded"
#: Nothing claimed it within `TTL_S`.
CAUSE_EXPIRED = "expired"
#: Tier A failed it before any run claimed it.
CAUSE_ERROR = "error"
#: A newer pause with different words replaced it.
CAUSE_SUPERSEDED = "superseded"
#: The committed run reached its first request before this was sent.
CAUSE_NOT_READY = "not_ready"
#: The decode mode in force (`paced`) has a request 1 this does not build.
CAUSE_UNSUPPORTED = "unsupported"
#: The socket or the engine closed.
CAUSE_CLOSED = "closed"

CAUSES = (CAUSE_CHANGED, CAUSE_MORE_SPEECH, CAUSE_REFUSED, CAUSE_PROMPT,
          CAUSE_YIELDED, CAUSE_EXPIRED, CAUSE_ERROR, CAUSE_SUPERSEDED,
          CAUSE_NOT_READY, CAUSE_UNSUPPORTED, CAUSE_CLOSED)

#: Unclaimed this long and it is aborted. The longest honest wait is the
#: incomplete-pause fallback (`TURN_MAX_SILENCE_S`, 2.0 s) plus the second
#: listen, the Pi's round trip and the gates; 5 s is well past all of it.
TTL_S = 5.0

#: The gateway ledger row's `consumer` until a run adopts the request.
CONSUMER = "speculative"

#: The request fields that go on the wire, in the order `gateway._body` reads
#: them. Priority, deadline, tags and the ledger hook are the caller's
#: bookkeeping and are not compared.
_WIRE_FIELDS = ("tier", "messages", "tools", "max_tokens", "stop", "temperature",
                "top_p", "top_k", "min_p", "presence_penalty", "seed",
                "continue_final_message", "thinking", "thinking_budget")


def wire_body(request: Any) -> tuple[Any, ...]:
    """What a request puts on the wire, for the byte-identical comparison."""
    return tuple(getattr(request, name, None) for name in _WIRE_FIELDS)


class Speculation:
    """One speculative first request on one session, and its buffer."""

    def __init__(self, turn: Any, *, started_at: float) -> None:
        self.spec_id = "spec-" + secrets.token_hex(6)
        self.turn = turn
        self.text: str = turn.text or ""
        self.session_id: str = turn.session_id
        self.started_at = started_at
        #: Set by the engine once assembled: the shadow run, the assembly key,
        #: the base messages and the request that was sent.
        self.shadow: Any = None
        self.key: tuple[Any, ...] | None = None
        self.base: list[dict[str, Any]] | None = None
        self.request: Any = None
        self.sent_at: float | None = None
        self.first_delta_at: float | None = None
        self.items: list[Any] = []
        self.done = False
        self.error: BaseException | None = None
        #: The run that adopted it, and when; or the cause it ended on.
        self.adopted_by: str | None = None
        self.adopted_at: float | None = None
        self.ended: str | None = None
        #: The run whose `_messages_for` took `base`; the claim checks it.
        self.base_taken_by: str | None = None
        #: The adopting run's own request 1 object, which `_open_stream`
        #: recognises and serves from the buffer.
        self.claimed: Any = None
        self.task: asyncio.Task[Any] | None = None
        self.expiry: asyncio.TimerHandle | None = None
        self._wake: asyncio.Event | None = None

    @property
    def ready(self) -> bool:
        """Assembled and sent: there is a request to compare and a stream."""
        return self.request is not None and self.sent_at is not None

    @property
    def live(self) -> bool:
        return self.ended is None and self.adopted_by is None

    def wake(self) -> asyncio.Event:
        if self._wake is None:
            self._wake = asyncio.Event()
        return self._wake

    async def pump(self, stream: Any, clock: Any) -> None:
        """Read the request's stream into the buffer until it ends or is
        cancelled. Never emits anything: the buffer is the only reader."""
        wake = self.wake()
        try:
            async for delta in stream:
                if self.first_delta_at is None:
                    self.first_delta_at = clock.now()
                self.items.append(delta)
                wake.set()
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # noqa: BLE001 - handed to the reader
            self.error = exc
        finally:
            self.done = True
            wake.set()
            with contextlib.suppress(BaseException):
                await stream.aclose()

    def stop(self) -> None:
        """Abort the request: cancel the pump (which closes the HTTP stream).
        Never awaited, so an abort costs the caller nothing."""
        handle, self.expiry = self.expiry, None
        if handle is not None:
            handle.cancel()
        task = self.task
        if task is not None and not task.done():
            task.cancel()

    def saved_ms(self) -> int | None:
        """How much sooner the adopted run's first delta is than a request sent
        at the adoption would have had it: the head start, or -- when the first
        delta was already in -- the whole of its first-token time."""
        if self.adopted_at is None or self.sent_at is None:
            return None
        lead = self.adopted_at - self.sent_at
        if self.first_delta_at is not None:
            lead = min(lead, self.first_delta_at - self.sent_at)
        return max(0, int(round(lead * 1000)))

    def lead_ms(self) -> int | None:
        if self.adopted_at is None or self.sent_at is None:
            return None
        return max(0, int(round((self.adopted_at - self.sent_at) * 1000)))


class Replay:
    """The adopted run's stream: the buffer, then the live request.

    A class rather than an async generator on purpose: a generator that is
    closed before its first `__anext__` never runs its `finally`, and an
    abort that lands before the first delta must still stop the request.
    """

    def __init__(self, spec: Speculation) -> None:
        self.spec = spec
        self._i = 0
        self._closed = False

    def __aiter__(self) -> Replay:
        return self

    async def __anext__(self) -> Any:
        spec = self.spec
        wake = spec.wake()
        while True:
            if self._closed:
                raise StopAsyncIteration
            if self._i < len(spec.items):
                item = spec.items[self._i]
                self._i += 1
                return item
            if spec.done:
                error, spec.error = spec.error, None
                if error is not None:
                    raise error
                raise StopAsyncIteration
            wake.clear()
            await wake.wait()

    async def aclose(self) -> None:
        self._closed = True
        self.spec.stop()


class SpeculationStats:
    """The counters the brief asks for, process-lifetime, on `/health`."""

    RECENT = 20

    def __init__(self) -> None:
        self.started = 0
        self.adopted = 0
        self.aborted: dict[str, int] = dict.fromkeys(CAUSES, 0)
        self.saved_ms_total = 0
        self.saved_ms_recent: collections.deque[int] = collections.deque(
            maxlen=self.RECENT)
        self.last: dict[str, Any] | None = None

    def note_abort(self, cause: str) -> None:
        self.aborted[cause] = self.aborted.get(cause, 0) + 1

    def note_adopted(self, saved_ms: int | None) -> None:
        self.adopted += 1
        if saved_ms is not None:
            self.saved_ms_total += saved_ms
            self.saved_ms_recent.append(saved_ms)

    def health(self) -> dict[str, Any]:
        recent = sorted(self.saved_ms_recent)
        return {
            "started": self.started,
            "adopted": self.adopted,
            "aborted": dict(self.aborted),
            "saved_ms_total": self.saved_ms_total,
            "saved_ms_p50_recent": recent[len(recent) // 2] if recent else None,
            "last": dict(self.last) if self.last else None,
        }
