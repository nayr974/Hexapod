"""Driven speech: the gateway speaks a run the *Pi* submitted (contract v1.1).

Task 10 Part C.2, as Ryan amended it on 2026-09-06: "the robot does not
orchestrate TTS chunking; the GX10 does". The Pi keeps submitting the turn
over `/robot` -- nothing about the body protocol changes -- and, when a reply
starts, opens its per-reply TTS socket and sends **one** `tts` request with no
text and `driven: true`. From there the gateway owns the reply: it cuts it, it
synthesises it, it streams it, and it ends it.

**Two modes, two names, one letter apart.** `drive` (`?drive=1`,
`BRAIN_VOICE_DRIVE_TURNS`) means *the gateway submits the turn*: the socket's
own `final` becomes a `chat.send` and the same socket speaks the reply. That
is the single-socket topology body protocol v2 will make the only one, and it
is unchanged by this module. `driven` means *the gateway speaks a run someone
else submitted*: the socket carries no microphone and no turn, only the
attachment. The deployed topology (contract 2.3) uses `driven`; the Part C
smoke and the tests use both.

**Why a per-session observer and not a hub client per driven socket.** The
driven socket is opened *when the reply starts*, which races the reply: the
Pi has to see `user_message_ack` on `/robot`, dial a WebSocket, and send the
request, while Tier A is already decoding. A hub client registered at that
moment sees only what is broadcast after it, so a fast reply would lose its
opening words -- exactly the words the whole task exists to get out early.
`RunObserver` is registered for the *session* as long as any voice socket is
open, so the run's text is already accumulating when the driven socket
arrives; the socket is then handed "the current unspoken text" and every
later delta. `consumed` is the observer's, not the socket's, so a socket that
attaches after a barge-in cancelled the previous one picks up where the
speaking stopped rather than repeating it.

The observer never writes to the hub and registers as kind `"voice"`, whose
overflow is drop-and-count: only a `"robot"` client may abort a run that way
(`body/hub.py:137-143`).

**It also holds the session's `SpeechProgress`** (task 10 Part D,
`brain/turn/pacing.py`). That hook belongs to the *session*, not to a socket,
for exactly the reason the observer does: the Pi opens a socket per reply, so
a per-socket hook is attached after the run it should have paced has already
started and is detached again before the next turn -- which is why `paced`
never engaged on the deployed topology. The observer is up from the first
voice socket on the session to the last, so the hook is too; it is reset at
every `user_message_ack` (one turn, one buffer) and fed by whichever socket is
currently speaking, which `claim` / `release` records: last speaker wins, so a
driven socket that attaches takes the accounting over from a `drive=1` socket
that had it.

**And it is where the 6.1 yield rule is observed** (task 14 Part D). The rule
needs two instants: "the first streamed token" of a spoken reply and "the last
audio chunk is out". Both are visible from here and nowhere else together --
the first is `assistant_delta`, which this pump already reads off the hub; the
last is `audio.end`, which the speaking socket reports through `note_audio`.
The observer is the one object that spans them, because it outlives the
per-reply socket in both directions. Nothing about the wire protocol changes:
`on_speech` is a callback the app hands in (`brain/app.py`), it is called with
`(active, reason, run_id)` and its exceptions are swallowed, and with no
callback this module behaves exactly as it did.

`run_id` is 2026-10-13's third argument and is WHOSE speech this is, so that
`SpeechHold` knows which run it is held for and `ModelGateway` can let that
run's own continuation through instead of killing it (`scheduler/hold.py`'s
module docstring has the fault). It is `None` on every release -- a hold being
let go has no owner to name -- and on any take that cannot name a run. THREE
POSITIONAL ARGUMENTS IS THE CONTRACT, AND IT IS CHECKED WHERE THE CALLBACK IS
WIRED (`_accept_on_speech`), not where it is called. The implementors are
enumerated and closed at three (`brain/app.py:_on_speech` and two doubles in
`tests/rules/test_yield.py`), and a two-argument one would raise `TypeError`
inside `_speech`'s `except Exception` -- the handler that exists so a yield
valve never breaks a reply, swallowing the one error that says the yield valve
is not there. MEASURED on 2026-10-13 before the check was added: a 2-arg
callback wired into a real `RunObserver` left `observer.speaking` True, the
hold at `holds == 0` and `held()` False, with a single ERROR log line as the
only trace. The robot speaks and the appraiser runs straight through it.

So the signature is checked at the wire and a callback that cannot take three
positional arguments is REFUSED THERE, loudly, at process start where
`Restart=on-failure` and the unit's step line both show it -- rather than
degrading a live robot's yield rule into nothing. An UNINSPECTABLE callable (a
C function, an odd partial) is ACCEPTED with a warning and a count, never
refused: refusing a working callback would be a new outage, and an
accepted-but-unverified one must be countable rather than invisible
(`ON_SPEECH_UNVERIFIED`, `/health.voice.on_speech_unverified`).
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

from ..mind_loop.speech_outcome import RECORDER, is_broken_terminal
from . import floor
from .offline import OFFLINE, OFFLINE_LINE, engine_down

log = logging.getLogger(__name__)

__all__ = [
    "ON_SPEECH_ARITY",
    "ON_SPEECH_UNVERIFIED",
    "RunObserver",
    "RunObservers",
    "SpeechSink",
    "on_speech_unverified",
]

#: How many positional arguments an `on_speech` callback must take:
#: `(active, reason, run_id)`. Spelled once, so the check and the probe below
#: cannot drift from the call at `RunObserver._speech`.
ON_SPEECH_ARITY = 3

#: Callbacks ACCEPTED WITHOUT a verified signature, by name, process-lifetime.
#:
#: `inspect.signature` does not work on everything -- a C function, some
#: `functools.partial` shapes, an object whose `__call__` is a builtin -- and an
#: uninspectable callable is accepted rather than refused, because refusing a
#: working callback would be a new outage in place of a prevented one. That
#: decision is a fail-open path, so it moves a counter a census can read
#: (`note_self_exempt`'s idiom, one module over): `/health.voice
#: .on_speech_unverified`. Empty is the ordinary state and means every callback
#: wired in this process had its signature checked. The key is the callable's
#: `__qualname__` or its type's name -- ours, never anything of Ryan's.
ON_SPEECH_UNVERIFIED: dict[str, int] = {}

#: BRIEF 893: replies handed to the socket that replaced a closed one, and
#: replies recorded lost because none came while they were his turn's answer.
#: Process-lifetime; read by the tests and the log, not on `/health`.
HANDED_OVER: dict[str, int] = {"handed": 0, "lost": 0}

#: BRIEF 893: the `reply.lost` causes this module writes (reason `fault`).
LOST_NO_SUCCESSOR = "socket closed, no successor"
LOST_NEWER_TURN = "socket closed, his newer turn came first"
LOST_NEVER_ATTACHED = "no socket attached"


def on_speech_unverified() -> dict[str, int]:
    """The counter, for `/health.voice`. A copy, so a reader cannot edit it."""
    return dict(ON_SPEECH_UNVERIFIED)


def _accept_on_speech(callback: Any, *, where: str) -> Any:
    """Accept an `on_speech` callback, or REFUSE IT HERE. Raises `TypeError`.

    THE GUARD THAT MUST BE SEEN, moved past the handler it guards. `_speech`
    calls `on_speech(active, reason, run_id)` inside `except Exception`, which
    is there so a yield valve never breaks a reply -- and which therefore eats
    the `TypeError` from a callback of the wrong arity, leaving a robot that
    speaks with the yield rule silently gone (module docstring; measured
    2026-10-13). A startup `TypeError` is loud, costs no reply, and is the one
    place this can be noticed.

    `None` is accepted: no callback is a supported wiring and means this module
    behaves as it did before task 14 Part D.

    THE `try` COVERS THE INSPECTION ONLY. `signature()` failing means "this
    callable cannot be read", which is accepted with a warning and a count;
    `bind()` failing means "this callable cannot be called the way we call it",
    which is the refusal. Collapsing the two would turn every uninspectable
    callable into a startup crash.
    """
    if callback is None:
        return None
    if not callable(callback):
        raise TypeError(
            f"{where}: on_speech must be callable or None, "
            f"not {type(callback).__name__}")
    name = getattr(callback, "__qualname__", None) or type(callback).__name__
    try:
        sig = inspect.signature(callback)
    except (TypeError, ValueError):  # uninspectable: ACCEPT, warn, count
        ON_SPEECH_UNVERIFIED[name] = ON_SPEECH_UNVERIFIED.get(name, 0) + 1
        log.warning(
            "voice: %s: on_speech %s has no readable signature, accepted "
            "UNVERIFIED -- it must take %d positional arguments "
            "(active, reason, run_id) or the 6.1 yield rule stops",
            where, name, ON_SPEECH_ARITY)
        return callback
    try:
        sig.bind(*([None] * ON_SPEECH_ARITY))
    except TypeError as exc:
        raise TypeError(
            f"{where}: on_speech {name}{sig} cannot take the "
            f"{ON_SPEECH_ARITY} positional arguments it is called with "
            f"(active, reason, run_id) -- a callback of the wrong arity raises "
            f"into RunObserver._speech's except Exception and the speech hold "
            f"is NEVER TAKEN, so this is refused at the wire instead ({exc})"
        ) from exc
    return callback


class SpeechSink(Protocol):
    """What a driven socket offers the observer. Both are awaited in order."""

    async def on_run_text(self, text: str) -> None:
        """More of the reply. The first call may carry several deltas at once
        (the unspoken text at attach); the cutter does not care."""
        ...

    async def on_run_end(self, state: str) -> None:
        """The run's one terminal frame (`run_state`), by its wire name."""
        ...


class RunObserver:
    """One hub subscription per session; the current run's text, as it lands.

    Not a general run mirror: it keeps only what a speaker needs -- the run
    id, the text so far, how much of it has been handed to a speaker, and the
    terminal state once it arrives.
    """

    def __init__(
        self, hub: Any, session_id: str,
        on_speech: Callable[[bool, str, str | None], None] | None = None,
        presynth: Any = None,
    ) -> None:
        self.hub = hub
        self.session_id = session_id
        #: BRIEF 663: `presynth.Presynth`, or None (and then nothing below
        #: about `first_clause` ever happens). `first_clause` is the current
        #: run's clause 0 on its way to the voice model before any socket
        #: attached; `_first_clause_tried` is "the run's first delta has been
        #: looked at", so the decision is taken once per run. `_sockets` is
        #: every open voice socket on the session, for the one question the
        #: decision needs: will a driven socket speak this run?
        self.presynth = presynth
        self.first_clause: Any = None
        self._first_clause_tried = False
        self._sockets: list[Any] = []
        #: Task 14 Part D: `(active, reason, run_id)`, called on the first
        #: streamed token of a reply and again when its last audio chunk is
        #: out. None on every path that does not want the 6.1 yield rule.
        #: The third argument is 2026-10-13's and is the module docstring's.
        #:
        #: ONE OF THE TWO PLACES THE ATTRIBUTE IS BOUND, and so one of the two
        #: places the arity is checked. `RunObservers.acquire` passes its own
        #: through here, so the registry's callback is checked twice and a
        #: direct `RunObserver(...)` is checked once.
        self.on_speech = _accept_on_speech(on_speech, where="RunObserver")
        #: True between those two calls. Not "is a run streaming": a run whose
        #: audio is still draining is still speaking, and a run that produced
        #: no text never was.
        self.speaking = False
        #: An `audio.start` is out and its `audio.end` is not. It is what keeps
        #: the run's terminal frame from releasing a hold the audio still owns
        #: -- `run_state: final` lands seconds before the last PCM frame does.
        self.audio_open = False
        self.run_id: str | None = None
        self.text = ""
        #: Characters already handed to some sink. The attach point.
        self.consumed = 0
        #: BRIEF 662: `time.monotonic()` at the current run's first non-empty
        #: `assistant_delta` -- the engine's first delta, the run's STREAMING
        #: row, seen off the hub. A driven socket that attaches late stamps
        #: its `first_delta` mark with THIS, not with its own attach. None
        #: until the run has streamed; reset by `_begin`.
        self.first_delta_at: float | None = None
        #: The run's terminal state, or None while it is still streaming.
        self.done: str | None = None
        #: BRIEF 423: the current run's `user_message.via`, and the task
        #: speaking the offline line (held so it is not collected mid-line).
        self.via: str | None = None
        self.offline_task: asyncio.Task[None] | None = None
        self.refs = 0
        #: Task 10 Part D: the session's unspoken-text buffer, attached to
        #: `pacing.PROGRESS` for as long as this observer lives.
        self.progress: Any = None
        #: The socket currently speaking this session's replies, or None. Only
        #: it feeds `progress` (`session.py:_progress_if_speaker`).
        self.speaker: Any = None
        self._client: Any = None
        self._pump: asyncio.Task[None] | None = None
        self._sinks: list[SpeechSink] = []
        #: The sinks that have been handed text of the **current** run. A
        #: driven socket speaks one reply per attachment (contract 10.1 as task
        #: 39 Part F.1 amended it), so these are dropped when the next run
        #: begins -- see `_begin`. A socket that speaks again asks for it, with
        #: another driven `tts` request, and is attached afresh; nothing here
        #: keeps a sink across two runs.
        self._bound: list[SpeechSink] = []
        #: BRIEF 388: was ANY sink ever handed text of the current run?
        #: `_bound` cannot answer that at the next `_begin`, because every
        #: cancel path detaches its socket from it. Set by `_bind`, cleared at
        #: `_begin`.
        self._run_bound = False
        #: BRIEF 893: THE HAND-OVER. Live 2026-12-08 06:43:50Z the shell's one
        #: socket closed, the ack of his turn's run came 103 ms later, and the
        #: socket that replaced it attached 2.9 s after that -- to a fresh
        #: observer that had never seen the ack, so the reply was neither
        #: spoken nor recorded. `orphaned`: the last socket closed and this
        #: observer is kept, because a reply of his turn may still be handed
        #: to the socket that replaces it. `_held_run`: the run whose reply
        #: is waiting for that socket (nothing of it heard). `_handed`: the
        #: one sink it was handed to, so two sockets never both speak it.
        #: `_final_out`: his final went out on a drive-0 socket and its run
        #: has not been acked yet. THE BOUND on "still his turn's answer" is
        #: an EVENT, not a duration: the session's next `user_message_ack`
        #: (his newer turn), or the run's broken terminal (a barge, an abort,
        #: an error). `on_orphan_over` is the registry's, called once nothing
        #: is held any more.
        self.orphaned = False
        self._held_run: str | None = None
        self._handed: Any = None
        self._final_out = False
        self._lost_run: str | None = None
        self.on_orphan_over: Callable[[RunObserver], None] | None = None

    # ------------------------------------------------------------ lifecycle

    def start(self) -> None:
        if self._client is not None:
            return
        self._client = self.hub.register(self.session_id, "voice")
        # Task 10 Part D: `brain.turn` pulls in the run engine, which is this
        # gateway's peer and not its dependency, so the import is here rather
        # than at the module top -- the same rule `session.py` follows.
        from ..turn.pacing import PROGRESS, SpeechProgress

        self.progress = PROGRESS.attach(self.session_id, SpeechProgress())
        self._pump = asyncio.get_running_loop().create_task(
            self._run(), name=f"voice:observer:{self.session_id}"
        )

    async def aclose(self) -> None:
        self.cancel_first_clause("observer closed")
        self._sockets.clear()
        self._sinks.clear()
        self._bound.clear()
        self.speaker = None
        # Task 30 Part C: the last voice socket on this session is going away,
        # so nothing on it is speaking and nothing is waiting to. The sockets
        # released their own places as they closed; this is the same leak-stop
        # the `_speech(False)` below is, one registry over.
        floor.FLOOR.forget(self.session_id)
        # Task 14 Part D: the last voice socket on this session is going away,
        # so nothing is left to send the `audio.end` that would have released
        # the hold. A hold that outlives its observer is the leak `SpeechHold`'s
        # expiry exists for; this closes it at the source.
        self._speech(False, "observer closed")
        if self.progress is not None:
            from ..turn.pacing import PROGRESS

            PROGRESS.detach(self.session_id, self.progress)
            self.progress = None
        if self._client is not None and self.hub is not None:
            self.hub.unregister(self._client)
            self._client = None
        if self._pump is not None:
            self._pump.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._pump
            self._pump = None

    # -------------------------------------------------------------- sinks

    async def attach(self, sink: SpeechSink) -> None:
        """Bind a driven socket. It gets the unspoken text at once.

        A run that already finished is handed its tail and its terminal in one
        go, so a socket that arrives late still speaks the reply and still
        ends it -- the client is waiting for exactly one `audio.end` per driven
        request it sent.

        **The same socket may attach again, for the next reply** (task 39 Part
        F.1): body protocol v2's shell keeps one socket and sends one driven
        request per reply. Every terminal path on the session detaches it
        first, so the guard below is belt and braces -- but a sink listed twice
        would be handed every delta twice, and that is a reply spoken double.
        """
        if any(s is sink for s in self._sinks):
            return
        self._sinks.append(sink)
        if self.first_clause is not None and self.first_clause.text is None:
            # BRIEF 663: the socket came before clause 0 was cut, so the
            # socket cuts it, exactly as an attach-first reply always has.
            self.cancel_first_clause("attached before the cut")
        if self.run_id is None:
            return
        if self._held_run is not None and self._held_run == self.run_id:
            # BRIEF 893: the reply whose socket closed before a word of it was
            # heard goes to this socket, whole, and to this socket only.
            self._held_run = None
            self._handed = sink
            self.consumed = 0
            HANDED_OVER["handed"] += 1
            log.info("voice: run %s on %s handed to the socket that replaced the "
                     "closed one (%d chars, done=%s)", self.run_id, self.session_id,
                     len(self.text), self.done)
        elif self._handed is not None and self._handed is not sink:
            # Handed to another socket already: this one waits for the next run.
            return
        tail = self.text[self.consumed :]
        if self.done is not None and not tail:
            # The last run is over and every word of it was spoken by somebody
            # else. Handing this socket that run's terminal would end it before
            # it said anything; it waits for the next run instead, which is
            # what "the session's current *or next* run" means.
            return
        self.consumed = len(self.text)
        if tail:
            self._bind(sink)
            await sink.on_run_text(tail)
        if self.done is not None:
            await sink.on_run_end(self.done)

    # ------------------------------------- brief 663: clause 0 before attach

    def note_socket(self, socket: Any) -> None:
        """A voice socket on this session opened (`VoiceSession.start`)."""
        if not any(s is socket for s in self._sockets):
            self._sockets.append(socket)

    def forget_socket(self, socket: Any) -> None:
        self._sockets = [s for s in self._sockets if s is not socket]
        if getattr(socket, "_speaks", True):
            # BRIEF 893: a speaking socket went; a reply nothing has voiced is
            # kept for the socket that replaces it.
            self._hold_unspoken()

    # ------------------------------------------- brief 893: the hand-over

    def note_final_out(self) -> None:
        """His final went to the client on a drive-0 socket: its run's ack is
        coming over `/robot`, and may land after that socket has closed."""
        self._final_out = True

    def _unspoken(self) -> bool:
        """Is the current run a reply no sink has made a sound of, that could
        still be spoken? A broken terminal, or a terminal with no words, is
        not; a run whose audio opened anywhere is not (never twice)."""
        if self.run_id is None or is_broken_terminal(self.done):
            return False
        if self.done is not None and not self.text.strip():
            return False
        return not RECORDER.audio_opened(self.run_id)

    def _hold_unspoken(self) -> None:
        if self._held_run is None and not self._bound and self._unspoken():
            self._held_run = self.run_id
            self._handed = None
            log.info("voice: run %s on %s held for the socket that replaces the "
                     "closed one (%d chars so far, done=%s)", self.run_id,
                     self.session_id, len(self.text), self.done)

    def orphan(self) -> bool:
        """The last voice socket on the session closed. True: keep watching,
        because a reply of his turn -- streaming now, or acked next -- may be
        handed to the socket that replaces it."""
        self._hold_unspoken()
        if self._held_run is None and not self._final_out:
            return False
        self.orphaned = True
        log.info("voice: the last socket on %s closed; its watcher stays for the "
                 "socket that replaces it (held %s, final out %s)", self.session_id,
                 self._held_run, self._final_out)
        return True

    def adopt(self) -> None:
        """A socket opened on an orphaned session: it is the successor."""
        if self.orphaned:
            self.orphaned = False
            log.info("voice: a new socket on %s took over the watcher (held %s)",
                     self.session_id, self._held_run)

    def _orphan_done(self) -> None:
        if not self.orphaned or self._held_run is not None or self._final_out:
            return
        callback = self.on_orphan_over
        if callback is None:
            return
        try:
            callback(self)
        except Exception:  # noqa: BLE001 - closing a watcher never breaks a frame
            log.exception("voice: closing the orphaned watcher of %s failed",
                          self.session_id)

    def _lose_held(self) -> None:
        """THE BOUND PASSED: his newer turn was acked with the reply still held.
        A finished reply with words is recorded lost; any other is the run's
        own terminal's business."""
        rid, self._held_run = self._held_run, None
        if rid is None or rid != self.run_id:
            return
        if self.done != "final" or not self.text.strip():
            return
        cause = LOST_NO_SUCCESSOR if self.orphaned else LOST_NEWER_TURN
        RECORDER.note_cancelled(self, run_id=rid, why=cause, over_mark=True)
        self._note_lost(rid, cause)

    def _note_lost(self, run_id: str, cause: str) -> None:
        """One `reply.lost` (via the speaking writer's unspoken hook, which
        `Brain._addressing_reply_unspoken` writes). Never raises."""
        if self._lost_run == run_id:
            return
        self._lost_run = run_id
        HANDED_OVER["lost"] += 1
        log.warning("voice: run %s on %s reached final with %d chars and was "
                    "never spoken -- %s", run_id, self.session_id, len(self.text),
                    cause)
        try:
            from ..speaking_state import writer

            writer().note_unspoken(cause, session_id=self.session_id, run_id=run_id)
        except Exception:  # noqa: BLE001 - a record never breaks the pump
            log.exception("voice: recording run %s lost failed", run_id)

    def _driven_speaker_expected(self) -> bool:
        """Is a driven socket going to ask for this session's runs?

        Yes when an open socket on the session speaks by attaching -- the
        Pi's microphone or the shell's one socket: `drive` off and `speak` on
        -- and no socket speaks the reply for itself (`drive=1` with `speak`
        on, which never sends a driven request). A `drive=1&speak=0`
        measurement socket alone is "nothing will speak", and so is no socket.
        """
        sockets = [s for s in self._sockets if not getattr(s, "closed", False)]
        if any(getattr(s, "drive", False) and getattr(s, "speak", True)
               for s in sockets):
            return False
        return any(not getattr(s, "drive", False) and getattr(s, "speak", True)
                   for s in sockets)

    def _wants_first_clause(self) -> bool:
        """Start clause 0 before the attach? Every guard is "something else
        will, or nothing will" -- `presynth.py`'s must-stay-true list."""
        if self.presynth is None or self.run_id is None:
            return False
        #: BRIEF 660 (planning's ruling): an afterthought CORRECTION's remark
        #: run is voiced ahead while the reply it follows still holds the
        #: floor, so it follows the reply's last audio by the hand-over (the
        #: body asks for it at that reply's `audio.end`, 0.8.17). Every other
        #: run keeps 663's guards.
        from ..turn.afterthought import is_correction_run

        ahead = is_correction_run(self.run_id)
        if self.via != "voice" and not ahead:
            return False  # a web turn, an initiative: not his voice turn
        if self._sinks or self._run_bound:
            return False  # attached first: the socket cuts it, unchanged
        if not ahead and floor.FLOOR.holder(self.session_id) is not None:
            return False  # another reply is speaking; this one will queue
        if not ahead and floor.FLOOR.depth(self.session_id):
            return False
        return self._driven_speaker_expected()

    def _first_clause_delta(self, text: str) -> None:
        if not self._first_clause_tried:
            self._first_clause_tried = True
            if self._wants_first_clause():
                try:
                    self.first_clause = self.presynth.begin(
                        str(self.run_id), self.session_id)
                except Exception:  # noqa: BLE001 - never worth a reply
                    log.exception("voice: starting clause 0 before attach failed")
                    self.first_clause = None
        if self.first_clause is not None:
            try:
                self.first_clause.feed(text)
            except Exception:  # noqa: BLE001 - the socket cuts it instead
                log.exception("voice: feeding clause 0 before attach failed")
                self.cancel_first_clause("error")

    def cancel_first_clause(self, why: str) -> None:
        """Drop the pre-attach clause 0, if one is waiting. Never raises.

        The cancel epoch's reach over the span before the attach: the run's
        broken terminal, the next ack, a socket's cancel, the observer's close.
        A clause a socket has already ADOPTED is not touched here.
        """
        first, self.first_clause = self.first_clause, None
        if first is None:
            return
        try:
            first.cancel(why)
        except Exception:  # noqa: BLE001
            log.exception("voice: dropping clause 0 before attach failed")

    def take_first_clause(self, run_id: str | None, text: str,
                          instruct: str | None, trace: Any = None) -> Any:
        """A socket's clause 0 is about to go to the voice model: is it here
        already? The engine stream to use, or None (synthesise it yourself).

        A clause that is waiting but is NOT this one -- another cut, another
        style -- is dropped: the socket's own cut is what is spoken.
        """
        first = self.first_clause
        if first is None:
            return None
        if not first.matches(run_id, text, instruct):
            if first.live and run_id == first.run_id:
                from .presynth import _count

                _count("mismatch")
                log.info("voice: run %s clause 0 cut differently at the socket "
                         "(%r != %r); synthesised afresh", run_id, first.text, text)
                self.cancel_first_clause("mismatch")
            return None
        self.first_clause = None
        return first

    def detach(self, sink: SpeechSink) -> None:
        self._sinks = [s for s in self._sinks if s is not sink]
        self._bound = [s for s in self._bound if s is not sink]

    def _bind(self, sink: SpeechSink) -> None:
        """Record that this sink has been given text of the current run."""
        self._run_bound = True
        if not any(s is sink for s in self._bound):
            self._bound.append(sink)

    # ---------------------------------------------------------- the speaker

    def claim(self, sink: Any) -> None:
        """This socket is now the session's speaker (last speaker wins).

        The driven socket the Pi opens for a reply takes the accounting from
        whatever held it -- a `drive=1` socket, or the driven socket of the
        previous reply -- so `note_emitted` / `note_spoken` are fed by the one
        socket whose PCM is actually going out.
        """
        self.speaker = sink

    def release(self, sink: Any) -> None:
        """Give the accounting up, if this socket still holds it.

        A stale release is a no-op, so a socket that was replaced cannot
        unhook the socket that replaced it. With no speaker the hook is fed by
        any socket that speaks, which is what a lone `drive=1` socket is.
        """
        if self.speaker is sink:
            self.speaker = None

    # ------------------------------------------------- the 6.1 yield signals

    def _speech(self, active: bool, why: str, run_id: str | None = None) -> None:
        """Tell the app the robot started or stopped speaking. Never raises.

        `run_id` is whose speech it is, and is passed on only to be the hold's
        owner (module docstring). `None` on every release: a hold being let go
        names no run, and `SpeechHold.release` clears the owner anyway.
        """
        if active == self.speaking:
            return
        self.speaking = active
        if self.on_speech is None:
            return
        try:
            self.on_speech(active, why, run_id)
        except Exception:  # noqa: BLE001 - a yield valve never breaks a reply
            log.exception("voice: the speech-hold callback failed (%s)", why)

    def note_audio(self, open_: bool, why: str = "", *, run_id: str | None = None,
                   spoken_ms: int | None = None, hold: bool = True) -> None:
        """The speaking socket's `audio.start` / `audio.end` (`session.py`).

        `open_=False` is 6.1's "the last audio chunk is out": `_end_audio`
        sends it after the last PCM frame of the reply, and `_cancel_tts`
        reports the barge-in and abort paths that end a reply with
        `audio.cancelled` and no `audio.end` at all.

        `open_=True` also *takes* the hold if nothing else has. The ordinary
        order is first token then audio, but a driven socket that attaches to
        a run whose terminal already landed speaks a reply this observer has
        already released -- and audio going out is the robot speaking whatever
        the frame order was.

        `run_id` and `spoken_ms` are the speaking socket's, and belong to the
        reply whose audio this is -- NOT to `self.run_id`, which is the
        *session's current* run and has already moved on when reply *n* is
        still draining after run *n+1* was acked (see `_begin` below; task 21
        Part B, rulings 1 and 4). The 6.1 hold above is the session's and is
        unaffected; only the recorder's write is keyed per reply.

        `hold=False` is that sentence made true (task 21 B.7). It says "this is
        a reply's audio, but the socket sending it is no longer the session's
        speaker": the Pi opens one socket per reply, so reply *n*'s socket is
        still draining when reply *n+1*'s socket attaches and `claim`s the
        speaker, and *n*'s `audio.end` must not be what closes a hold *n+1*'s
        audio still owns, nor clear `audio_open` and let *n+1*'s terminal
        release it early and mark *n+1* `silent`. Those two fields are the
        SESSION's, single-valued, and stay with the speaker. The recorder's
        write below is the reply's, keyed on `run_id`, and is made either way
        -- which is the whole point of ruling 1.
        """
        if hold:
            self.audio_open = bool(open_)
            if open_:
                #: The owner is the REPLY'S run, the same `run_id or
                #: self.run_id` the recorder below writes on -- not the
                #: session's current run, which has already moved on when
                #: reply *n* is still draining after *n+1* was acked. The hold
                #: itself stays the session's (see above); only the name of
                #: whose audio it protects is per reply, and the continuation
                #: the gateway exempts is that reply's. `hold()` is idempotent
                #: and the first token ordinarily gets here first, so this is
                #: the owner only for a socket that attached late.
                self._speech(True, why or "audio.start", run_id or self.run_id)
            else:
                self._speech(False, why or "audio.end")
        # Task 20 Part A, and the ONE call site that task takes in this file.
        # What became of this reply's audio goes on its turn (migration 0009);
        # the recorder owns the classification, the timing and the write, and
        # never raises back into here. `brain.app` binds its store.
        RECORDER.note_audio(
            self,
            open_,
            why or ("audio.start" if open_ else "audio.end"),
            run_id=run_id or self.run_id,
            spoken_ms=spoken_ms,
        )

    # ------------------------------------------------------------- the pump

    async def _run(self) -> None:
        client = self._client
        while True:
            frame = await client.get()
            if not isinstance(frame, dict):
                return  # the hub's close sentinel
            try:
                await self.on_frame(frame)
            except Exception:  # noqa: BLE001 - a bad frame never stops the pump
                log.exception("voice: observing a %s frame failed", frame.get("type"))

    async def on_frame(self, frame: dict[str, Any]) -> None:
        """The three frames of a run that speech cares about (body contract 4)."""
        kind = frame.get("type")
        if kind == "user_message_ack":
            run_id = frame.get("run_id")
            if self._held_run is not None and str(run_id or "") != self._held_run:
                # BRIEF 893: the bound. A newer turn of his was acked before any
                # socket took the held reply: it is no longer his answer.
                self._lose_held()
            waiting, self._final_out = self._final_out, False
            if run_id:  # null exactly when a gate dropped the turn
                self._begin(str(run_id))
                if self.orphaned and waiting:
                    # His turn's run, acked after its socket closed: held for
                    # the socket that replaces it (the 06:43:50Z ordering).
                    self._held_run = str(run_id)
            self._orphan_done()
            return
        run_id = frame.get("run_id")
        if not run_id or run_id != self.run_id:
            return
        if kind == "user_message":
            self.via = str(frame.get("via") or "") or None
            return
        if kind == "assistant_delta":
            text = str(frame.get("text") or "")
            if not text:
                return
            # `REWRITE-PLAN.md` 6.1: "from the first streamed token". This is
            # it -- the first non-empty delta of a run on a session a voice
            # socket is open on, which is the only session this observer
            # exists for.
            self._speech(True, f"first token of {run_id}", str(run_id))
            if self.first_delta_at is None:
                self.first_delta_at = time.monotonic()
            self.text += text
            if self._sinks:
                self.consumed = len(self.text)
                for sink in list(self._sinks):
                    if self._handed is not None and sink is not self._handed:
                        continue  # BRIEF 893: handed to one socket only
                    self._bind(sink)
                    await sink.on_run_text(text)
            elif self.presynth is not None:
                # BRIEF 663: nobody has attached; clause 0 need not wait.
                self._first_clause_delta(text)
        elif kind == "run_state":
            self.done = str(frame.get("state") or "")
            # `aborted` / `error`: the reply ended badly rather than having
            # nothing to say. The recorder owns the word and this reads its
            # predicate, so the two files cannot drift on which terminals are
            # broken (`speech_outcome.is_broken_terminal`, over
            # `BROKEN_TERMINALS` -- task 81 made it a function because
            # `classify` became its third reader and the test was spelled out
            # three times).
            broken = is_broken_terminal(self.done)
            # BRIEF 663: a run that ended badly is never heard, and its
            # clause 0 goes with it; a run that ended well and was never cut
            # (shorter than the floor) is cut at its end, as the socket would.
            if broken or self.done != "final":
                self.cancel_first_clause(self.done or "terminal")
            elif self.first_clause is not None and not self._sinks:
                try:
                    self.first_clause.end()
                except Exception:  # noqa: BLE001
                    log.exception("voice: cutting clause 0 at the run's end failed")
                    self.cancel_first_clause("error")
            # TASK 81: the run reached a terminal, recorded against the run it
            # belongs to (ruling 1) and WITHOUT writing an outcome. Both
            # `note_run_end` calls below are inside `if not self.audio_open`,
            # so a reply already speaking reaches its terminal with no write
            # from here at all and the socket's own `_cancel_tts(reason=state)`
            # is the only writer -- and that path ends in `classify`, which
            # could not tell an `error` from a reply that finished until it was
            # given the terminal as a fact rather than as a word in the reason.
            RECORDER.note_terminal(self, self.done, run_id=str(run_id))
            if self.done == "aborted" and self._is_barge(frame.get("reason")):
                # **Task 30 Part C item 2, and the one barge path.** The Pi's
                # barge-in, as it delivers it today, is `chat.abort` followed by
                # `chat.send` (`docs/rules/voice-gateway.md` 4, "Final during
                # TTS disposition": speaking and allowed -> turn + clobber), and
                # this terminal is that abort arriving. It is read HERE rather
                # than on the speaking socket because the run the Pi aborts is
                # usually not the one that is audible: reply *n* is still
                # draining when run *n+1* is acked, so the abort lands on *n+1*
                # -- which may have no socket at all. The observer is the one
                # object that sees every run's terminal for the session.
                await floor.barge(self.session_id, run_id=str(run_id))
            if not self.audio_open:
                # Task 14 Part D. A terminal with no audio open is a reply
                # nothing will speak: `silent` (no text at all), `aborted`
                # (preempt or stall, before any PCM), `error`, or a `final`
                # on a session with no speaker attached -- the measurement
                # harness's `?speak=0` socket when the Pi is not there. With
                # audio open the hold is the audio's to release, because
                # `final` lands seconds before the last frame does.
                self._speech(False, f"terminal {self.done}")
                if broken:
                    # TASK 79 keeps this case exactly where it was: BEFORE the
                    # sinks. A reply the engine abandoned is not "audio not
                    # yet" -- the socket's `on_run_end` cancels it on the next
                    # line and nothing of it will ever be spoken -- and the
                    # write has to be this one, because the socket's own path
                    # ends with `classify`, whose `CANCEL_MARKERS` do not
                    # contain "error": a reply that made no sound at all would
                    # come out `'spoken'`. Seen, not reasoned -- it is what the
                    # `error` half of the broken-terminal test caught when this
                    # call was deferred with the rest.
                    RECORDER.note_run_end(self, self.done, run_id=str(run_id))
            held = self._held_run == str(run_id)
            if held and (broken or not self.text.strip()):
                # BRIEF 893: nothing left to hand over; the writes below are
                # the run's own, exactly as without a hand-over.
                self._held_run = None
                held = False
            for sink in list(self._sinks):
                if self._handed is not None and sink is not self._handed:
                    continue  # BRIEF 893: handed to one socket only
                await sink.on_run_end(self.done)
            # TASK 79: for every other terminal the outcome write comes AFTER
            # the sinks have been given it, and only when no speech is pending.
            #
            # **`audio_open` could not tell "no audio" from "audio NOT YET".**
            # On the live driven path the reply's first PCM arrives 0.41 to
            # 0.59 s after this frame (task 75 Part B, all eight of Part A's
            # calls), so this arm fired on a reply about to speak for seconds
            # and `_write`'s terminal branch wrote `'silent'` -- overwritten by
            # `audio.end` 0.7 to 9.7 s later, and never overwritten at all if
            # the audio was cut off. That is the lie task 18's digest exists to
            # remove, told about the reply while it was being spoken.
            #
            # **Why below the sink loop.** `on_run_end` is where a driven
            # socket flushes its cutter (`session.py:_on_terminal`), so a short
            # reply whose text never reached the cutter's first-cut floor has
            # NOTHING pending until this loop has run -- and then has a clause
            # in flight. Asked above the loop the predicate would answer "no
            # speech pending" on exactly the replies that are about to speak.
            # The call itself is unchanged, and so is its run keying (ruling 1).
            #
            # Task 20 Part A still holds for what is left: a reply nothing ever
            # spoke must not stay NULL, which reads as "never reached the
            # gateway" rather than "reached it and made no sound". A run whose
            # audio opened is `note_audio`'s, and this is a no-op for it -- as
            # it is for a reply whose socket has already written the mark on
            # this very pass (`_cancel_tts`'s `note_cancelled` for a broken
            # terminal, `_end_audio`'s `audio.end` for a reply with nothing to
            # say).
            #
            # **FAIL TO NULL, NEVER TO SILENT** -- `is False`, not `not`. An
            # unreadable predicate (a sink that raises, a sink that cannot be
            # asked, a writer gone) returns None and nothing is written. This
            # is the OPPOSITE default from task 75's `speaking_verdict`, which
            # treats a missing row as NOT busy, and the asymmetry is
            # deliberate: there a missing row costs a gist call, here it costs
            # the truth about a reply -- and costs it permanently, because a
            # `'silent'` written over a reply whose `audio.end` never arrives
            # is never corrected.
            # BRIEF 893: a reply held for a successor socket is not `silent`;
            # it is spoken when one attaches, or recorded lost at the bound.
            if (not held and not self.audio_open and not broken
                    and self._pending_speech() is False):
                RECORDER.note_run_end(self, self.done, run_id=str(run_id))
            # BRIEF 423: AFTER every write above, so the run's rows are what
            # they were; the line is extra audio, not part of the run.
            # BRIEF 534: and only for a run none of whose text came: a failure
            # after his reply began adds nothing. (His voice turn that failed
            # before any text no longer ends `error` -- the engine speaks
            # `LOST_LINE` as its reply -- so this is the backstop for the rest.)
            if not self.text and engine_down(self.done, frame.get("reason"), self.via):
                self._offline_line()
            self._orphan_done()

    def _offline_line(self) -> None:
        """BRIEF 423: speak `OFFLINE_LINE` on the session's speaker, once per
        five minutes. A task, so the pump is not held while TTS speaks."""
        speaker = self.speaker
        speak = getattr(speaker, "speak_fixed", None)
        if speak is None or not OFFLINE.admit():
            return

        async def _go() -> None:
            try:
                if await speak(OFFLINE_LINE):
                    OFFLINE.note_spoken()
            except Exception:  # noqa: BLE001 - a fixed line never breaks the pump
                log.exception("voice: the offline line failed")

        self.offline_task = asyncio.get_running_loop().create_task(
            _go(), name=f"voice:offline:{self.session_id}")

    def _pending_speech(self) -> bool | None:
        """**Is any of this reply's speech still anywhere in the pipeline?**

        True yes, False no, **None the question could not be asked** -- and the
        three are not two. Task 79.

        ONE SOURCE OF TRUTH, READ AND NOT REIMPLEMENTED.
        `VoiceSession._speech_pending` (`gateway_voice/session.py:2952`) is the
        predicate `_maybe_finish_turn` itself turns on: a clause task in
        flight, a producer task not done, queued text, or PCM made and not yet
        sent. Spelling it a second time here is the two-readings fault
        CLAUDE.md names (task 34's `pcm_sec` against `pcm_seconds`), so the
        sockets are ASKED. It is a plain read of four attributes, takes no lock
        and awaits nothing -- the rule every probe in this gateway keeps -- so
        it is safe to call from this frame handler.

        **The in-process predicate and not `state.voice.speaking`.** Task 75
        Part B publishes the same predicate to that row for the OTHER process
        (`brain/speaking_state.py`), and three things make the row the wrong
        instrument here. It is written only on a CHANGE, by a process-wide
        writer, so mid-reply it may name an earlier run than this terminal's.
        Its documented reading rule is the opposite of the one below -- a
        missing row reads NOT busy, which is precisely the `silent` this fix
        removes. And it cannot separate "no socket is attached" from "the row
        is not there", which is the difference between a reply that must be
        recorded `silent` and one that must be left NULL. The sink list
        separates them by construction.

        WITH NO SINK ATTACHED THIS IS FALSE, NOT UNKNOWN. Nothing on this
        session can speak the reply -- only `attach_driven` attaches a sink,
        and the `?speak=0` harness socket never sends a driven `tts` request --
        so the terminal is the only word there will ever be on it, and `silent`
        is that word. A sink that is attached but cannot answer is the other
        case, and it is None.

        EVERY SINK, NOT ONLY THIS RUN'S. Reply *n*'s socket is still draining
        when run *n+1* is acked (`_begin`), and its `_speech_pending` is True
        while it drains; that reads as "speech is pending on this session", so
        *n+1*'s terminal writes nothing and its turn stays NULL until its own
        audio ends. NULL is "not yet known", which is exactly right for a run
        whose reply has not been spoken yet.
        """
        sinks = list(self._sinks)
        if not sinks:
            return False
        unknown = False
        for sink in sinks:
            ask = getattr(sink, "_speech_pending", None)
            if not callable(ask):
                unknown = True
                continue
            try:
                if ask():
                    return True
            except Exception:  # noqa: BLE001 - a sink that raises is unreadable
                log.exception("voice: asking a sink whether speech is pending failed")
                unknown = True
        return None if unknown else False

    @staticmethod
    def _is_barge(reason: Any) -> bool:
        """Was this abort the body's? `turn/why.py` owns the judgement.

        Imported inside the call for the reason the pacing import is: `brain.turn`
        pulls in the run engine, which is this gateway's peer and not its
        dependency. Never raises -- a reason string that cannot be read is not
        a barge, and a reply is not worth breaking over one.
        """
        try:
            from ..turn.why import is_body_barge

            return is_body_barge(None if reason is None else str(reason))
        except Exception:  # noqa: BLE001
            log.debug("voice: classifying an abort reason failed", exc_info=True)
            return False

    def _begin(self, run_id: str) -> None:
        # BRIEF 663: superseded. The last run's clause 0, if nobody took it,
        # is never heard and is not this run's.
        self.cancel_first_clause("superseded")
        self._first_clause_tried = False
        if (self.run_id is not None and not self._run_bound
                and self.done == "final" and self.text.strip()):
            # BRIEF 388: THE REPLY NEVER SPOKEN, SEEN FROM HERE. A run with
            # words reached `final` and the session has moved on with no
            # socket ever handed its text -- the body did not ask for it
            # (`body/shell/audio.py:_on_assistant_delta` before 0.8.17 kept it
            # as text whenever another reply was still speaking). Counted
            # here because this is the one object that sees every run of the
            # session; `/health.voice.barges.never_spoken.never_attached`.
            floor.SPEECH_COUNTS.note_never_attached(
                self.run_id, self.session_id, len(self.text))
            log.warning(
                "voice: run %s on %s reached final with %d chars and no socket "
                "ever spoke it", self.run_id, self.session_id, len(self.text))
            # BRIEF 893 (b): unspoken and recorded -- its outcome was written
            # at the terminal; the `reply.lost` row is this one.
            self._note_lost(self.run_id, LOST_NEVER_ATTACHED)
        self._run_bound = False
        self._handed = None
        if self.run_id is not None and self._bound:
            # The sockets that were speaking the run that just ended do not
            # speak this one: reply *n*'s socket is still draining its audio
            # when run *n+1* is acked. While they stayed attached they were
            # handed the new run's text -- which marked it `consumed`, so the
            # socket that WAS opened for it lost the opening words, and stamped
            # their `turn_marks` row with the wrong run
            # (`bench/10/runs/c3-continuous/NOTES.md`).
            #
            # Task 39 Part F.1 did not change this and needs it unchanged: a
            # socket that will speak run *n+1* asks for it with another driven
            # `tts` request and is attached then, with `consumed` still where
            # reply *n* left it, so it gets the new run's opening words. Being
            # dropped here is what makes that attach a fresh one.
            self._sinks = [
                s for s in self._sinks if not any(b is s for b in self._bound)
            ]
            self._bound.clear()
        # Task 14 Part D: the next turn was acked, so the previous reply is
        # over -- unless its audio is still going out, which is exactly what
        # the comment above describes (reply n's socket drains while run n+1 is
        # acked). With audio open the hold stays until `audio.end`; with none
        # open this is the release a reply that ended without one ever gets.
        if not self.audio_open:
            self._speech(False, "next turn acked")
        if self.progress is not None:
            # One turn, one buffer (task 10 Part D). Resetting here rather
            # than only at the speaker's attach is what keeps a reply that is
            # never spoken -- a socket that fails to attach, a barge-in that
            # cancelled the last one -- from leaving a full buffer behind for
            # the next turn's paced decode to wait on forever.
            self.progress.reset()
        self.run_id = run_id
        self.text = ""
        self.consumed = 0
        self.first_delta_at = None
        self.done = None
        self.via = None


class RunObservers:
    """One observer per session, reference-counted by open voice sockets.

    `mount_voice` owns the registry; `VoiceSession.start` acquires and
    `aclose` releases. The microphone socket is long-lived, so in service the
    observer is up from the robot's connect and every driven socket that
    follows finds the run already being watched.
    """

    def __init__(
        self, hub: Any,
        on_speech: Callable[[bool, str, str | None], None] | None = None,
        presynth: Any = None,
    ) -> None:
        self.hub = hub
        #: BRIEF 663: handed to every observer (`presynth.Presynth` or None).
        self.presynth = presynth
        #: Task 14 Part D: handed to every observer this registry makes, so
        #: the 6.1 hold is wired once at `mount_voice` rather than per socket.
        #:
        #: THE OTHER BINDING SITE, and the one the app's wire goes through:
        #: `server.py:add_voice` builds exactly this object with the callback
        #: `brain/app.py` hands it, at BUILD TIME, so a bad arity is a startup
        #: failure and not a quiet reply with the yield rule missing.
        self.on_speech = _accept_on_speech(on_speech, where="RunObservers")
        self._by_session: dict[str, RunObserver] = {}
        self._closing: set[asyncio.Task[None]] = set()

    def acquire(self, session_id: str) -> RunObserver | None:
        if self.hub is None:
            return None
        observer = self._by_session.get(session_id)
        if observer is None:
            observer = RunObserver(self.hub, session_id, on_speech=self.on_speech,
                                   presynth=self.presynth)
            self._by_session[session_id] = observer
            observer.start()
        observer.refs += 1
        adopt = getattr(observer, "adopt", None)
        if adopt is not None:
            adopt()  # BRIEF 893: the successor of a closed socket
        return observer

    async def release(self, observer: RunObserver | None) -> None:
        if observer is None:
            return
        observer.refs -= 1
        if observer.refs > 0:
            return
        orphan = getattr(observer, "orphan", None)
        if orphan is not None and orphan():
            # BRIEF 893: kept until a successor socket acquires it or nothing
            # is held any more (`RunObserver._orphan_done`).
            observer.on_orphan_over = self._orphan_over
            return
        self._by_session.pop(observer.session_id, None)
        await observer.aclose()

    def _orphan_over(self, observer: RunObserver) -> None:
        """An orphaned watcher holds nothing more: close it as the last
        release would have. A task, because this is called from its pump."""
        if observer.refs > 0 or self._by_session.get(observer.session_id) is not observer:
            return
        self._by_session.pop(observer.session_id, None)
        task = asyncio.get_running_loop().create_task(
            observer.aclose(), name=f"voice:observer-close:{observer.session_id}")
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)
