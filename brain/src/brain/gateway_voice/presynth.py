"""Brief 663: the first clause does not wait for the socket.

HIS WORDS (2026-11-27): "There's about a three second delay from when I see
text generating in the console versus hearing speech". 662 found where part of
it was: on his eight voice turns the engine's first delta reached the console
245 to 445 ms before the Pi's driven socket attached to the run, and the clause
cutter, the first-clause floor and the cancel epoch all began at
`VoiceSession.attach_driven` -- so nothing could be sent to the voice model
until the Pi had seen the first delta itself and asked for it.

**THE CHOICE: a synthesis owner that exists before the attach.** The other
option the brief offered, an attach the brain starts at submit, is a change to
who opens the driven request -- the Pi's `begin_speech` -- and so a wire change
and a body release with its own deploy route and gate. This one changes
nothing on the wire: the Pi still sends one `{tts, driven: true}` and still
gets one `audio.start` ... `audio.end` for it, and nothing at all reaches the
Pi before that request, because the audio is HELD HERE, in this process, until
the socket that will carry it asks. So the body is untouched.

**What it does.** The session's `RunObserver` already sees every delta of
every run from the moment any voice socket on the session is open (that is why
a late attach gets the words before it). For a run that a driven socket is
going to speak and that none has attached to yet, it feeds each delta into a
`FirstClause`: the SAME front end the socket runs (`_on_delta` ->
`_consume_delta` -> `_speak_clause` -> `_enqueue`: the split-tag carry, the
tag/cue strip with `head`, the emotion span, the cutter configured by
`reply_cutter`, `shape_text`), up to and including the first cut. At the cut
it sends clause 0 to the voice model and buffers the PCM as it arrives.

**The hand-over is a match, not a transplant.** At attach the socket gets the
run's text exactly as before and cuts it with its own cutter. When its clause
0 is about to be synthesised (`VoiceSession._clause_stream`), it asks the
observer for a `FirstClause` of ITS run with the SAME text and the SAME
`instruct`; on a match the engine stream is replaced by a replay of the
buffered PCM followed by whatever the engine is still producing, and every
step after the engine -- 662's head hold and onset trim, `audio.start` on the
first released piece, the anchors, the first-tag pull, `first_heard`,
`first_audible` -- runs on it unchanged, because it IS the engine's stream,
only started earlier. A mismatch (a cut the socket made elsewhere, a felt mood
that moved between the two spans) cancels the presynthesis, counts it, and the
socket synthesises its clause 0 exactly as it did before 663. Nothing can be
spoken that the socket's own cutter did not cut.

**What must stay true, and where each is held.**

* A turn cancelled, barged or superseded before the attach is never heard and
  leaves no clip behind: `RunObserver` cancels the `FirstClause` on the run's
  `aborted` / `error` terminal (which is how a barge arrives, `floor.barge`'s
  path), on the next `user_message_ack` (superseded), on any `_cancel_tts` of
  a socket on the session (the Pi's `tts_cancel`, a gateway barge: the cancel
  epoch's reach, extended over the pre-attach span), when the observer closes,
  and after `PRESYNTH_TTL_S` with no adoption. A cancelled `FirstClause` drops
  its buffer and can never be adopted, and adoption is keyed on the run id, so
  the next run cannot take it.
* A reply nothing will speak synthesises nothing: a `FirstClause` is started
  only for a run whose `user_message.via` is `voice` (so never a web turn),
  on a session with an open socket that will speak a driven reply (not
  `?speak=0`, and not a `drive=1` socket that speaks for itself), with no
  socket attached to the run yet and nothing holding or queued on the floor.
  No socket at all means no observer, so nothing.
* 662's head hold, first-tag pull and marks keep their meaning: they all live
  on the socket, after the engine, and run on the adopted stream unchanged.
  `first_delta`, `attach` and `first_audible` are untouched; the new mark
  `voice_request` is the instant clause 0's request left for the voice model,
  on both paths.

**Not built here:** the first-clause floor, `chunk_size`, the prompt, and any
pre-attach release of the decode hold. The hold's `audio_sent` release stays
on the socket's first engine chunk, which on the adopted path is the attach.
The engine's `note_head_end` is not answered before the attach either: under
`first_clause_hold` request 1 is cut by the same `_first_boundary` this cutter
uses, so the head arrives with its boundary and is cut here without it.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from mind.words import at_line_start_after, open_say_at, still_reply_head

from ..context import felt_mood
from ..context.emotion_tags import parse_delta
from ..context.history import head_labels
from .tier_b_yield import TIER_B_YIELD
from .tts import (
    EMIT_END_OF_STREAM,
    ENGINE_TRACE_FIELDS,
    ClauseCutter,
    current_trace,
    open_tag_at,
    shape_text,
    trace_enabled,
)

log = logging.getLogger(__name__)

__all__ = [
    "PRESYNTH_COUNTS",
    "PRESYNTH_ENV",
    "PRESYNTH_TTL_S",
    "FirstClause",
    "Presynth",
    "presynth_counts",
    "reply_cutter",
    "same_clause",
]

#: The back-out: `BRAIN_VOICE_TTS_PRESYNTH=0` and a restart restores 662's
#: attach-bound first clause. On by default (decision 220).
PRESYNTH_ENV = "BRAIN_VOICE_TTS_PRESYNTH"

#: How long a synthesised clause 0 waits for its socket before it is dropped.
#: 662's eight turns attached 245-445 ms after the first delta; ten seconds is
#: a socket that is not coming, and a clip older than that is not this reply's
#: opening any more.
PRESYNTH_TTL_S = 10.0

#: Process-lifetime counts, `/health.voice.first_clause_presynth`. `started`
#: is a request sent to the voice model before an attach; `adopted` is one a
#: socket spoke; `mismatch` is one its socket cut differently; `cancelled:<why>`
#: and `expired` are the ones nothing ever heard; `failed` is an engine error,
#: which the adopting socket re-raises as its own.
PRESYNTH_COUNTS: dict[str, int] = {}


def _count(key: str) -> None:
    PRESYNTH_COUNTS[key] = PRESYNTH_COUNTS.get(key, 0) + 1


def presynth_counts() -> dict[str, int]:
    """The counter, for `/health.voice`. A copy."""
    return dict(PRESYNTH_COUNTS)


class _FloorOf:
    """The two attributes `VoiceSession._first_cut_min_chars` reads."""

    def __init__(self, config: Any, engine: Any) -> None:
        self.config = config
        self.engine = engine


def reply_cutter(config: Any, engine: Any) -> ClauseCutter:
    """A fresh cutter for one driven reply, as `_begin_reply` builds it.

    The floor goes through THE resolver, `VoiceSession._first_cut_min_chars`
    (which knob governs which path is its docstring), called on the two
    values it reads: a second resolution here could drift from the socket's,
    and a drift would make every match fail -- safely, but for nothing.
    """
    from .session import VoiceSession

    return ClauseCutter(
        first_max_chars=config.tts_first_cut_chars,
        later_max_chars=config.tts_later_cut_chars,
        first_min_words=config.tts_first_min_words,
        first_min_chars=VoiceSession._first_cut_min_chars(
            _FloorOf(config, engine), driven=True),
    )


def same_clause(a: str | None, b: str | None) -> bool:
    """The same words, whitespace aside. `shape_text` already collapses runs
    of spaces; a newline or a tab where a delta boundary fell is not a
    different clause to the voice model's listener either."""
    if a is None or b is None:
        return False
    return " ".join(a.split()) == " ".join(b.split())


class _EngineStamps:
    """The TTS trace's engine-side points, taken before there is a trace.

    `BRAIN_TTS_TRACE=1` is set on gx10-1, and the engine adapter reports its
    request, first byte and connect phases to whatever `current_trace` holds
    in the task iterating it -- here the pump, which runs before the socket
    has opened the reply's `TtsTrace`. So they are kept with their monotonic
    instants and written into the clause's mark when the socket binds it:
    the request then reads NEGATIVE against the trace's `t0`, which is the
    truth -- it left before the socket handed the clause over.
    """

    def __init__(self) -> None:
        self.events: list[tuple[str, str | None, float]] = []
        self.target: Any = None

    def engine_request(self) -> None:
        self._note("request", None)

    def engine_first_byte(self, nbytes: int = 0) -> None:
        self._note("first_byte", None)

    def engine_trace(self, name: str) -> None:
        self._note("trace", name)

    def _note(self, kind: str, name: str | None) -> None:
        target = self.target
        if target is None:
            self.events.append((kind, name, time.monotonic()))
            return
        if kind == "request":
            target.engine_request()
        elif kind == "first_byte":
            target.engine_first_byte()
        else:
            target.engine_trace(str(name))

    def bind(self, trace: Any) -> None:
        clause = trace._open() if trace is not None else None
        if clause is None:
            return
        t0 = float(getattr(trace, "t0", 0.0))
        for kind, name, at in self.events:
            ms = round((at - t0) * 1000.0, 3)
            if kind == "request":
                clause.t_request_ms = ms
            elif kind == "first_byte":
                if clause.t_engine_first_byte_ms is None:
                    clause.t_engine_first_byte_ms = ms
            else:
                field = ENGINE_TRACE_FIELDS.get(str(name))
                if field is not None and getattr(clause, field, None) is None:
                    setattr(clause, field, ms)
        self.events.clear()
        self.target = trace


class FirstClause:
    """One run's clause 0, cut and synthesised before any socket attached."""

    def __init__(
        self,
        *,
        run_id: str,
        session_id: str,
        tts_engine: Any,
        cutter: ClauseCutter,
        ttl_s: float = PRESYNTH_TTL_S,
    ) -> None:
        self.run_id = run_id
        self.session_id = session_id
        self.tts_engine = tts_engine
        self.cutter = cutter
        self.ttl_s = ttl_s
        #: The socket's own opening state (`DRIVEN_REPLY_STATE`, `_begin_reply`).
        self._span = felt_mood.reply_span()
        self._carry = ""
        self._at_head = True
        #: BRIEF 792: the reply's head, where the history's labels are dropped.
        self._reply_head = True
        #: Clause 0 as the voice model is asked for it (`_TtsItem.text`), and
        #: the style it is asked in (`_TtsItem.instruct`). None until the cut.
        self.text: str | None = None
        self.instruct: str | None = None
        #: `time.monotonic()` at the cut, and at the request to the engine.
        self.cut_at: float | None = None
        self.request_at: float | None = None
        self.chunks: list[bytes] = []
        self.done = False
        self.error: BaseException | None = None
        #: Why this was dropped, or None while it may still be spoken.
        self.cancelled: str | None = None
        self.adopted = False
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._ttl: asyncio.TimerHandle | None = None
        self._stamps = _EngineStamps() if trace_enabled() else None

    # ------------------------------------------------------------- the cut

    @property
    def live(self) -> bool:
        return self.cancelled is None and not self.adopted

    def feed(self, delta: str) -> None:
        """One delta, through the socket's front end, up to the first cut.

        `VoiceSession._on_delta` + `_consume_delta`, minus everything that is
        not the clause: no `SpeechProgress`, no `BRACKET_COUNTS`, no anchor
        axis -- those are the socket's, and it does them again at attach.
        """
        if not self.live or self.text is not None:
            return
        text = self._carry + (delta or "")
        self._carry = ""
        start = open_tag_at(text)
        if start is None:
            # BRIEF 788 and 792, as the socket
            start = open_say_at(text, self._at_head, self._head_labels())
        if start is not None:
            self._carry, text = text[start:], text[:start]
        self._consume(text)

    def end(self) -> None:
        """The run's `final`: `_on_terminal`'s carry release and flush.

        A reply shorter than the first-cut floor is cut only at its end, which
        is often his first turn's whole answer ("Hi Ryan!").
        """
        if not self.live or self.text is not None:
            return
        carry, self._carry = self._carry, ""
        if carry:
            self._consume(carry)
        if self.text is None:
            for clause in self.cutter.flush(EMIT_END_OF_STREAM):
                self._start(clause)
                break

    def _head_labels(self) -> Any:
        """BRIEF 792: the socket's `_head_labels`."""
        return head_labels(self.session_id) if self._reply_head else None

    def _consume(self, text: str) -> None:
        labels = self._head_labels()
        speech, tags, _brackets = parse_delta(text, head=self._at_head, labels=labels)
        self._at_head = at_line_start_after(text, self._at_head)  # BRIEF 788
        self._reply_head = still_reply_head(text, self._reply_head, labels)  # BRIEF 792
        for tag in tags:
            if tag.is_emotion:
                self._span.arm(tag.param)
        for clause in self.cutter.feed(speech):
            self._start(clause)
            return

    def _start(self, clause: str) -> None:
        if self.text is not None:
            return
        instruct = self._span.instruct()
        shaped = shape_text(clause)
        if not shaped:
            # The socket skips a clause that shapes to nothing and its clause
            # 0 is then the NEXT one -- which this does not try to predict.
            self.cancel("empty")
            return
        self.text, self.instruct = shaped, instruct
        self.cut_at = time.monotonic()
        loop = asyncio.get_running_loop()
        self._task = loop.create_task(
            self._pump(), name=f"voice:presynth:{self.session_id}")
        self._ttl = loop.call_later(self.ttl_s, self._expire)
        _count("started")
        log.info(
            "voice: run %s clause 0 sent to the voice model before any socket "
            "attached (%d chars)", self.run_id, len(shaped))

    async def _pump(self) -> None:
        token = current_trace.set(self._stamps) if self._stamps is not None else None
        try:
            self.request_at = time.monotonic()
            #: BRIEF 673: Tier B yields to clause 0's request until its first byte.
            async for pcm in TIER_B_YIELD.around(
                    self.tts_engine.stream(self.text, self.instruct), run_id=self.run_id):
                if pcm:
                    self.chunks.append(pcm)
                    self._wake.set()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the adopting socket reports it
            self.error = exc
            _count("failed")
        finally:
            self.done = True
            self._wake.set()
            if token is not None:
                current_trace.reset(token)

    # ------------------------------------------------------- the hand-over

    def matches(self, run_id: str | None, text: str, instruct: str | None) -> bool:
        return (self.live and self.text is not None and run_id == self.run_id
                and same_clause(self.text, text) and instruct == self.instruct)

    def adopt(self, trace: Any = None) -> AsyncIterator[bytes]:
        """The socket takes it: a stream of the PCM so far, then the rest."""
        self.adopted = True
        if self._ttl is not None:
            self._ttl.cancel()
            self._ttl = None
        if self._stamps is not None:
            self._stamps.bind(trace)
        _count("adopted")
        return self._replay()

    async def _replay(self) -> AsyncIterator[bytes]:
        index = 0
        try:
            while True:
                if index < len(self.chunks):
                    yield self.chunks[index]
                    index += 1
                    continue
                if self.done:
                    if self.error is not None:
                        raise self.error
                    return
                self._wake.clear()
                if index < len(self.chunks) or self.done:
                    continue
                await self._wake.wait()
        finally:
            self.release()

    def release(self) -> None:
        """The adopting socket is finished with it, however it finished: stop
        the engine if it is still going and let the buffer go."""
        self._stop()
        self.chunks = []

    def cancel(self, why: str) -> bool:
        """Drop it, unless a socket already owns it. True if it was dropped.

        An ADOPTED clause belongs to the reply speaking it, and that reply's
        own cancel path ends it (`_speak`'s `release`); the observer's next
        `user_message_ack` must not cut reply *n*'s opening because run *n+1*
        was acked while it played.
        """
        if not self.live:
            return False
        self.cancelled = why
        self._stop()
        self.chunks = []
        _count(f"cancelled:{why}")
        if self.text is not None:
            log.info("voice: run %s clause 0 presynthesis dropped (%s), never heard",
                     self.run_id, why)
        return True

    def _expire(self) -> None:
        self._ttl = None
        if self.cancel("expired"):
            _count("expired")

    def _stop(self) -> None:
        if self._ttl is not None:
            self._ttl.cancel()
            self._ttl = None
        task = self._task
        if task is not None and not task.done():
            task.cancel()


class Presynth:
    """What `RunObservers` needs to start a `FirstClause`: the engine and the
    two configs the socket's cutter is built from. `mount_voice` builds one
    when `VoiceConfig.tts_presynth` is on; None everywhere else, and then the
    observer behaves exactly as it did before 663."""

    def __init__(self, *, tts_engine: Any, config: Any, engine: Any = None,
                 ttl_s: float = PRESYNTH_TTL_S) -> None:
        self.tts_engine = tts_engine
        self.config = config
        self.engine = engine
        self.ttl_s = ttl_s

    def begin(self, run_id: str, session_id: str) -> FirstClause:
        return FirstClause(
            run_id=run_id,
            session_id=session_id,
            tts_engine=self.tts_engine,
            cutter=reply_cutter(self.config, self.engine),
            ttl_s=self.ttl_s,
        )

