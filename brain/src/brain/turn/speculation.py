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

BRIEF 683: THE EARLY START IS ACTUALLY USED. Live, 672 adopted 0 of 23 (13
`prompt_differs`, 9 `changed_final`, 1 `more_speech`). The bodies were not
kept, so the block is named from now on: an abort for a different prompt
carries `differs` (the first assembly input, by `KEY_FIELDS` name, or the
wire field) and `block` (the first assembled block, by slot name, that the
pause's build and the commit's build do not share once the `VOLATILE` lines
are set aside). What the store did keep says why: every one of the 13 had the
same `system_sha` on both sides, and the pause's turn carries no diarizer tag
(the tags ride only the engine's final), so the pause predicted no speaker
label where the commit's was `Ryan` (12) or `speaker_1` (1): the `user` line.
Two also had a kept result riding the commit's late tail.

So: the pause predicts the label the commit will give (the face in view, else
the socket's last tag, both checked); the commit reuses the pause's recall
result when its inputs are unchanged (`recall_reusable`), so a second read's
jitter is not a difference; and the adopted request -- the pause's own
assembled prompt, its volatile lines as the pause had them -- is the one
recorded as the turn's. A request never adopted is marked on its gateway row
(`ledger_mark`) and left out of his turns' cost and latency
(`gateway.ledger.his_turn_calls`). `/health` and the Speed card carry started,
adopted, aborted by cause and the share over the last twenty turns, which is a
fault under one half (`SpeculationStats.health`).
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import logging
import re
import secrets
from typing import Any

from ..gateway.ledger import SPECULATIVE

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
    "FAULT_SHARE",
    "KEY_FIELDS",
    "TTL_S",
    "VOLATILE",
    "Replay",
    "Speculation",
    "SpeculationStats",
    "block_difference",
    "blocks_of",
    "iso_utc",
    "key_difference",
    "ledger_mark",
    "steady",
    "volatile_difference",
    "wire_body",
    "wire_difference",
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

#: BRIEF 683 (4): an adoption share under this, over a full window of turns,
#: is a fault on `/health` and the Speed card.
FAULT_SHARE = 0.5
#: Aborts that are not a turn of their own: his voice went on, or a newer
#: pause replaced it, and the same turn speculates again.
NOT_A_TURN = frozenset({CAUSE_MORE_SPEECH, CAUSE_SUPERSEDED})

#: The request fields that go on the wire, in the order `gateway._body` reads
#: them. Priority, deadline, tags and the ledger hook are the caller's
#: bookkeeping and are not compared.
_WIRE_FIELDS = ("tier", "messages", "tools", "max_tokens", "stop", "temperature",
                "top_p", "top_k", "min_p", "presence_penalty", "seed",
                "continue_final_message", "thinking", "thinking_budget")


def wire_body(request: Any) -> tuple[Any, ...]:
    """What a request puts on the wire, for the byte-identical comparison."""
    return tuple(getattr(request, name, None) for name in _WIRE_FIELDS)


def wire_difference(request: Any, pause: Any) -> str | None:
    """BRIEF 683: the first wire field the two requests do not share, or None."""
    for name in _WIRE_FIELDS:
        if getattr(request, name, None) != getattr(pause, name, None):
            return name
    return None


#: BRIEF 683: what would change the reply, in the order of
#: `RunEngine._speculation_key`'s tuple. Equal on all of them and the commit
#: adopts what the pause sent.
KEY_FIELDS = ("final_words", "directive", "late_tail", "invited_reads", "recall",
              "speaker_label", "trigger", "read_only")


def key_difference(pause: tuple[Any, ...] | None, commit: tuple[Any, ...]) -> str | None:
    """The first assembly input, by name, that the pause and the commit do not
    share; None when they share every one."""
    if pause is None:
        return "unassembled"
    for name, a, b in zip(KEY_FIELDS, pause, commit, strict=False):
        if a != b:
            return name
    return None if len(pause) == len(commit) else "key_shape"


#: BRIEF 683: THE VOLATILE LINES. What differs between the pause's build and
#: the commit's only because half a second passed -- an age in seconds, the
#: clock -- and so is taken as the pause had it, never a reason to abort.
#: (name, what it is, the pattern it is set aside by.)
VOLATILE: tuple[tuple[str, str, str], ...] = (
    ("now", "the `## Now` clock line (to the minute) and the day it names",
     r"^## Now\n.*$"),
    ("seen_ago", "`Seen N s ago.` / `seen N s ago`: the room block's and each "
     "entity's age", r"\b[Ss]een \d+ (?:s|min|h|days) ago"),
    ("observation_ago", "`(vlm, N s ago)`, `(sev, N s ago)`, `(strong|faint, "
     "N s ago)`, `last observation N s ago`, `stale (N s ago`: a line's age",
     r"\b\d+ (?:s|min|h|days) ago\b"),
    ("minutes_ago", "`N minutes ago` / `less than a minute ago`: the thought's "
     "age", r"\b(?:\d+ minutes?|less than a minute) ago\b"),
)
_VOLATILE_RES = tuple((name, re.compile(pattern, re.M)) for name, _what, pattern in VOLATILE)


def steady(text: str) -> str:
    """`text` with every volatile line set aside (replaced by its name)."""
    out = text or ""
    for name, pattern in _VOLATILE_RES:
        out = pattern.sub(f"<{name}>", out)
    return out


def blocks_of(messages: Any, slots: Any = ()) -> tuple[tuple[str, str], ...]:
    """BRIEF 683: a build, as named blocks in assembly order: the tail's slots
    by their own names (`now`, `room`, `self`, `recall`, `user`,
    `late_context`, ...), then the system message and the history between.
    Lengths and text in memory only, never stored: the row carries a name."""
    out: list[tuple[str, str]] = []
    for block in slots or ():
        name = getattr(block, "name", None)
        if name:
            out.append((str(name), str(getattr(block, "text", "") or "")))
    msgs = list(messages or ())
    if msgs:
        out.append(("system", str(msgs[0].get("content") or "")))
        out.append(("history", repr([(m.get("role"), m.get("content")) for m in msgs[1:-1]])))
        if not slots:
            out.append(("user", str(msgs[-1].get("content") or "")))
    return tuple(out)


def block_difference(pause: Any, commit: Any) -> str | None:
    """The first block, by name, the two builds do not share once the volatile
    lines are set aside; None when only volatile lines differ."""
    a, b = dict(pause or ()), dict(commit or ())
    names = [n for n, _t in (pause or ())] + [n for n, _t in (commit or ()) if n not in a]
    for name in names:
        if name not in a or name not in b or steady(a[name]) != steady(b[name]):
            return name
    return None


def volatile_difference(pause: Any, commit: Any) -> list[str]:
    """The blocks whose text differs only in volatile lines."""
    a, b = dict(pause or ()), dict(commit or ())
    return [n for n in a if n in b and a[n] != b[n] and steady(a[n]) == steady(b[n])]


def ledger_mark(spec: Speculation) -> Any:
    """BRIEF 683 (3): the speculative request's `ledger_extra`, resolved at
    the gateway's row time: the row is marked `speculative` with what became
    of it. An adoption replaces it with the run's own (`_claim_speculation`),
    so only a request never adopted carries the mark."""

    def mark(_row: Any) -> dict[str, Any]:
        return {SPECULATIVE: True,
                "speculation": {"spec_id": spec.spec_id,
                                "outcome": "aborted" if spec.ended else "unclaimed",
                                "cause": spec.ended}}

    return mark


def iso_utc(at: float | None) -> str | None:
    """BRIEF 910: an epoch as the store spells its stamps (ms, `Z`); None
    for None."""
    if at is None:
        return None
    import datetime as _dt

    return _dt.datetime.fromtimestamp(float(at), _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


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
        #: BRIEF 683: the pause's build as named blocks (`blocks_of`), and its
        #: recall read whole (the result, and whether it finished inside its
        #: deadline, which is what makes it reusable by the commit).
        self.blocks: tuple[tuple[str, str], ...] = ()
        self.recall: Any = None
        self.recall_block: str = ""
        self.recall_whole = False
        #: Why the commit did not take the pause's base (a `KEY_FIELDS` name).
        self.differs: str | None = None
        self.sent_at: float | None = None
        #: BRIEF 910: the wall instant the request left (`time.time`), the
        #: pause's lookup's id, and the ms waiting for it added to the start.
        self.sent_wall: float | None = None
        self.pause_lookup: str | None = None
        self.pause_lookup_ms: int | None = None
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
        #: BRIEF 683: what the commit and the pause did not share, by name,
        #: on every `prompt_differs` (`differs`) and the block it showed in.
        self.differs: dict[str, int] = {}
        self.blocks: dict[str, int] = {}
        #: BRIEF 683 (4): the last `RECENT` turns a speculation was for, True
        #: when adopted. A `more_speech` or `superseded` abort is not a turn:
        #: the same turn's next pause speculates again.
        self.turns: collections.deque[bool] = collections.deque(maxlen=self.RECENT)
        self.saved_ms_total = 0
        self.saved_ms_recent: collections.deque[int] = collections.deque(
            maxlen=self.RECENT)
        self.last: dict[str, Any] | None = None

    def note_abort(self, cause: str, *, differs: str | None = None,
                   block: str | None = None) -> None:
        self.aborted[cause] = self.aborted.get(cause, 0) + 1
        if differs:
            self.differs[differs] = self.differs.get(differs, 0) + 1
        if block:
            self.blocks[block] = self.blocks.get(block, 0) + 1
        if cause not in NOT_A_TURN:
            self.turns.append(False)

    def note_adopted(self, saved_ms: int | None) -> None:
        self.adopted += 1
        self.turns.append(True)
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
            "differs": dict(self.differs),
            "blocks": dict(self.blocks),
            **self.share(),
            "last": dict(self.last) if self.last else None,
        }

    def share(self) -> dict[str, Any]:
        """BRIEF 683 (4): the adoption share over the last `RECENT` turns, and
        the fault when a full window of them adopted under `FAULT_SHARE`."""
        n = len(self.turns)
        adopted = sum(self.turns)
        share = round(adopted / n, 3) if n else None
        fault = None
        if n >= self.RECENT and adopted < FAULT_SHARE * n:
            fault = (f"the early start was adopted on {adopted} of the last {n} "
                     f"turns, under one half")
        return {"recent_turns": n, "recent_adopted": adopted,
                "adopted_share_recent": share, "fault": fault}
