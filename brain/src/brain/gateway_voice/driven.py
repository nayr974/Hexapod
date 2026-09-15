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
`(active, reason)` and its exceptions are swallowed, and with no callback this
module behaves exactly as it did.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any, Protocol

from ..mind_loop.speech_outcome import RECORDER
from . import floor

log = logging.getLogger(__name__)

__all__ = ["RunObserver", "RunObservers", "SpeechSink"]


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
        self, hub: Any, session_id: str, on_speech: Callable[[bool, str], None] | None = None
    ) -> None:
        self.hub = hub
        self.session_id = session_id
        #: Task 14 Part D: `(active, reason)`, called on the first streamed
        #: token of a reply and again when its last audio chunk is out. None
        #: on every path that does not want the 6.1 yield rule.
        self.on_speech = on_speech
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
        #: The run's terminal state, or None while it is still streaming.
        self.done: str | None = None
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
        if self.run_id is None:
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

    def detach(self, sink: SpeechSink) -> None:
        self._sinks = [s for s in self._sinks if s is not sink]
        self._bound = [s for s in self._bound if s is not sink]

    def _bind(self, sink: SpeechSink) -> None:
        """Record that this sink has been given text of the current run."""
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

    def _speech(self, active: bool, why: str) -> None:
        """Tell the app the robot started or stopped speaking. Never raises."""
        if active == self.speaking:
            return
        self.speaking = active
        if self.on_speech is None:
            return
        try:
            self.on_speech(active, why)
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
                self._speech(True, why or "audio.start")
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
            if run_id:  # null exactly when a gate dropped the turn
                self._begin(str(run_id))
            return
        run_id = frame.get("run_id")
        if not run_id or run_id != self.run_id:
            return
        if kind == "assistant_delta":
            text = str(frame.get("text") or "")
            if not text:
                return
            # `REWRITE-PLAN.md` 6.1: "from the first streamed token". This is
            # it -- the first non-empty delta of a run on a session a voice
            # socket is open on, which is the only session this observer
            # exists for.
            self._speech(True, f"first token of {run_id}")
            self.text += text
            if self._sinks:
                self.consumed = len(self.text)
                for sink in list(self._sinks):
                    self._bind(sink)
                    await sink.on_run_text(text)
        elif kind == "run_state":
            self.done = str(frame.get("state") or "")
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
                # Task 20 Part A: a reply nothing ever spoke. Without this the
                # turn's `speech_outcome` stays NULL, which reads as "never
                # reached the gateway" rather than "reached it and made no
                # sound". A run whose audio opened is `note_audio`'s and this
                # is a no-op for it.
                # Ruling 1: keyed on the run this terminal is for, which
                # `on_frame` has already checked is this observer's current one.
                RECORDER.note_run_end(self, self.done, run_id=str(run_id))
            for sink in list(self._sinks):
                await sink.on_run_end(self.done)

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
        self.done = None


class RunObservers:
    """One observer per session, reference-counted by open voice sockets.

    `mount_voice` owns the registry; `VoiceSession.start` acquires and
    `aclose` releases. The microphone socket is long-lived, so in service the
    observer is up from the robot's connect and every driven socket that
    follows finds the run already being watched.
    """

    def __init__(
        self, hub: Any, on_speech: Callable[[bool, str], None] | None = None
    ) -> None:
        self.hub = hub
        #: Task 14 Part D: handed to every observer this registry makes, so
        #: the 6.1 hold is wired once at `mount_voice` rather than per socket.
        self.on_speech = on_speech
        self._by_session: dict[str, RunObserver] = {}

    def acquire(self, session_id: str) -> RunObserver | None:
        if self.hub is None:
            return None
        observer = self._by_session.get(session_id)
        if observer is None:
            observer = RunObserver(self.hub, session_id, on_speech=self.on_speech)
            self._by_session[session_id] = observer
            observer.start()
        observer.refs += 1
        return observer

    async def release(self, observer: RunObserver | None) -> None:
        if observer is None:
            return
        observer.refs -= 1
        if observer.refs > 0:
            return
        self._by_session.pop(observer.session_id, None)
        await observer.aclose()
