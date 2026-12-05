"""TASK 75 PART B.2: the robot's own speech, published for perception to read.

    gateway_voice/session.py                perception (the scene gist)
    ------------------------                ---------------------------
    _enqueue        -> note(True)  -->  SpeakingWriter.note()
                                          store.set("state", "voice.speaking")
    _finish_turn    -> note(False)      <-- SpeechProbe.busy(), one keyed read
    _cancel_tts     -> note(False)          on the gist's 60 s slot
    aclose          -> note(False)      --> bind_speech_ended's hook, on the
                                            FALLING edge (260 step 2), and
                                            bind_speech_started's on the
                                            RISING one (296 step 2)

260 STEP 2 ADDED THE SECOND READER, and it reads the EDGE rather than the
value. `state.social.addressing`'s reply window is measured from the end of
the robot's speech (RYAN-DECISIONS 103) and nothing in the brain knew when
that was: the only stamp was taken before `perform` ran. The falling edge
here is that instant, it is already deduped by the change test below, and it
is the one place both the robot's self-initiated remark and its reply to Ryan
pass through. See `bind_speech_ended`.

WHAT THIS IS FOR, IN ONE PARAGRAPH. `perception.gist` sends one 306-token
Tier B request a minute to gx10-2, the box the speech engine is on, and for
the 3.9 s p50 of that call the TTS shares its GPU (results 33 A.3.6: RTF p50
**0.9625** under a >= 6 s overlap against **1.2383** without -- below 1.0 the
robot cannot keep its own mouth fed). Task 36 Part B put a yield in front of
the slot so no call STARTS while a reply is being spoken. Its third leg --
the one that covers the AUDIO TAIL, after the run has reached FINAL and while
the clauses are still being synthesised -- asked `turns.speech_outcome`, and
that column is not the speech pipeline's state. This module is the state.

WHY `turns.speech_outcome` COULD NOT ANSWER IT, measured. On the live driven
path the first PCM chunk of a reply arrives **0.41 to 0.59 s AFTER** the run's
terminal (task 75 Part B, the eight calls of Part A, every one of them). So
`driven.RunObserver.on_frame`'s terminal branch runs with `audio_open` False,
calls `RECORDER.note_run_end`, and `_write` takes the `terminal` arm and
writes `speech_outcome = 'silent'` on a reply that has not made a sound yet.
`audio.start` half a second later clears the recorder's in-memory `marked`
flag so `audio.end` will write again -- but the COLUMN stays non-NULL for the
whole of the audio in between, and the probe read that as "already spoken".
Eight gist calls started 0.35 to 3.42 s inside a reply that had 0.7 to 9.7 s
of audio still to produce; `bench/75/gx10-1/` holds the queries and
`docs/results/75-gist-in-flight-at-onset.md` the table.

WHAT IS PUBLISHED, AND IT IS ONE PREDICATE. `VoiceSession._speech_pending()`
(`gateway_voice/session.py:1209`) -- "is any of this reply's speech still
anywhere in the pipeline": a clause task in flight, a producer task not done,
queued text, or PCM made and not yet sent. It is the predicate
`_maybe_finish_turn` itself turns on, so the row and the gateway's own idea of
"the reply is over" cannot disagree. Nothing here recomputes it.

WHICH WAY IT FAILS. A missing row, an unknown schema, a row past its
`deadline_wall`, or a row whose writer PID is gone all read NOT BUSY on the
perception side. A gateway killed mid-reply never writes its falling edge, and
a row that stayed busy for ever would silence the scene gist for ever --
`gist._skip_slot` has no starvation floor by design. The ceiling is the one
thing that makes this channel safe to fail.

NOTHING HERE RAISES INTO THE GATEWAY. A reply is not worth breaking to record
that it is happening, so `note` swallows and counts every failure. And nothing
here awaits: `Store.set` is synchronous under its own lock, which is the same
bargain `body/telemetry.py` already makes from the event loop on every pose
frame.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

from .row_keys import (
    SPEAKING_BUSY,
    SPEAKING_DEADLINE_WALL,
    SPEAKING_PID,
    SPEAKING_REASON,
    SPEAKING_RUN_ID,
    SPEAKING_SCHEMA,
    SPEAKING_SEQ,
    SPEAKING_SESSION_ID,
    SPEAKING_STATE_KEY,
    SPEAKING_VERSION,
    SPEAKING_WRITTEN_WALL,
)

log = logging.getLogger(__name__)

__all__ = ["CEILING_S", "SpeakingWriter", "WRITER", "writer"]

#: How long a busy row is honoured with no further write from its writer.
#:
#: The quantity it must clear is the longest a reply's audio can legitimately
#: take: `gist.py:169` measured audio end minus the run's terminal at p50
#: 9.29 s, p95 30.44 s and **max 123.14 s** over 826 traces on this box, and
#: the reply's own generation sits in front of that. 180 s is that maximum with
#: room, and is deliberately the same number as `gist.GIST_MAX_AGE_S`: past it
#: the fold the gist feeds is stale anyway, so a ceiling that let one call
#: through at 180 s cannot cost more than the staleness already does.
#:
#: The cost of it being too long is bounded and visible -- at most two 60 s
#: slots, each of which writes its own `gist_skipped` row naming this row.
CEILING_S = 180.0

WRITER_NAME = "brain.gateway_voice"


class SpeakingWriter:
    """The process's one publisher of `state.voice.speaking`. Never raises.

    ONE WRITER, AND IT IS THE PROCESS'S, NOT THE SOCKET'S. The Pi opens one
    socket per reply (contract 2.3) and the mic socket runs for the session's
    life, so a per-socket writer would race its own predecessor's falling edge
    onto the next reply's rising one. `speech_onset.OnsetWriter` is
    process-wide for the same reason and says so.

    IT WRITES ONLY ON A CHANGE. `_enqueue` runs once per clause, and a reply
    is two to six clauses; the row is written when `busy` actually moves, so a
    reply costs two writes and not two per clause. `seq` still advances on
    every accepted call, so a reader can tell two reads apart.
    """

    def __init__(self, store: Any = None, *, now: Any = time.time,
                 ceiling_s: float = CEILING_S) -> None:
        self._store = store
        self._now = now
        self.ceiling_s = float(ceiling_s)
        self._lock = threading.Lock()
        self._seq = 0
        self._busy = False
        self.writes = 0
        self.write_errors = 0
        self.skipped_unchanged = 0
        #: BRIEF 328: the run whose RISING edge is the reason this row is busy,
        #: and the subject of every falling edge's refusal below. `None` means
        #: the rising edge named no run -- see `note`.
        self._busy_run: str | None = None
        #: The run the refusal was last logged for, so the line is once per run
        #: and not once per refused edge: a session whose sockets churn would
        #: otherwise write a line per close into `brain.log`.
        #:
        #: IT IS NEVER RESET, AND THE SWEEP IS WHY. It was reset on a rising
        #: edge and on an accepted fall, and neither line could be told from
        #: its absence by any arm (mutation M6) -- because the guard below
        #: compares it with `_busy_run`, which both of those events have
        #: already moved, and the refusal branch is unreachable while
        #: `_busy_run` is None. One statement of the fact, not three.
        self._foreign_logged: str | None = None
        self.skipped_foreign_run = 0
        self.last: dict[str, Any] | None = None
        self._ended: Any = None
        self.ended_fired = 0
        self.ended_errors = 0
        #: 296: the RISING edge's twin of the three above.
        self._started: Any = None
        self.started_fired = 0
        self.started_errors = 0
        #: BRIEF 511: a reply the gateway could not speak at all.
        self._unspoken: Any = None
        self.unspoken_fired = 0
        self.unspoken_errors = 0

    def bind(self, store: Any) -> None:
        """`brain.app` hands the store over at start-up, as it does `RECORDER`."""
        with self._lock:
            self._store = store

    def bind_speech_ended(self, callback: Any) -> None:
        """260 STEP 2: who to tell when the robot's audio STOPS.

        **THE CALLBACK TAKES `(reason, run_id)` SINCE THE 2026-10-24
        AMENDMENT.** The run id has been on `note` since task 75 B.2 and was
        dropped one frame short of the hook; the base the hook stamps is
        superseded by the Pi's `speaker_report`, which is keyed by `run_id`
        and by nothing else, so without it the re-stamp would have to match
        on "the most recent reply" -- the per-session slot `turn/played.py`
        exists to refuse.

        **THE FALLING EDGE IS ALREADY HERE AND IT IS ALREADY DEDUPED**, which
        is the whole reason the hook hangs off this class and not off the
        three call sites in `gateway_voice/session.py`. `note` writes only on
        a CHANGE, so this fires once per reply whichever edge ended it --
        drained, cancelled by a barge-in, or the socket closing -- and a
        fourth edge added to the session later is covered without anybody
        remembering to wire it. It also fires on NO reply at all: a `perform`
        that declines to speak never turns `_busy` True, so there is no
        change for `_finish_turn`'s unconditional `note(False, DRAINED)` to
        make, and the addressing window's provisional base stays put.

        A METHOD SO A TEST CAN DRIVE IT, which is `Brain._bind_social_speech`'s
        reason: a bind buried in the lifespan is asserted by nobody, and an
        unwired producer reads exactly like a state machine with nothing to
        say -- the fault brief 228 step 1b existed to undo.
        """
        with self._lock:
            self._ended = callback

    def bind_speech_started(self, callback: Any) -> None:
        """296 STEP 2: who to tell when the robot's audio STARTS.

        **THE FALLING EDGE WAS NOT ENOUGH, AND THE MEASUREMENT SAYS SO.**
        260 wired `bind_speech_ended` because the reply window is measured
        from the end of the robot's speech. But a window anchored on an end
        has to know a sentence is in progress, or it keeps counting against
        the PREVIOUS end: on 2026-10-29 the addressing state closed the
        conversation `unanswered` 11.189 s before the robot's own last
        audible frame, and Ryan's reply 6.662 s after that frame was stored
        `overheard` (results 296). This edge is what tells it.

        **ONE EDGE, BOTH PATHS, ALREADY DEDUPED** -- `bind_speech_ended`'s
        paragraph, in the other direction: `note` writes only on a CHANGE,
        so this fires once per reply whatever opened it, and a `perform`
        that declines to speak never turns `_busy` True and so fires
        nothing. The callback takes `(reason, run_id)`, the signature the
        falling edge already has, so one hook cannot drift from the other.

        A METHOD SO A TEST CAN DRIVE IT, for `bind_speech_ended`'s reason.
        """
        with self._lock:
            self._started = callback

    def bind_reply_unspoken(self, callback: Any) -> None:
        """BRIEF 511: who to tell when a reply will NOT be spoken at all --
        the TTS engine unreachable at its start, so no edge rises or falls.
        The callback takes `(reason, run_id)`, the edges' signature."""
        with self._lock:
            self._unspoken = callback

    def note_unspoken(self, reason: str, *, session_id: str | None = None,
                      run_id: str | None = None) -> None:
        """BRIEF 511: the voice session could not speak this run's reply.
        Writes nothing; calls the bound hook outside the lock. Never raises."""
        with self._lock:
            callback = self._unspoken
        if callback is None:
            return
        try:
            callback(reason, run_id)
            self.unspoken_fired += 1
        except Exception:  # noqa: BLE001 - the hook never breaks a reply
            self.unspoken_errors += 1
            log.warning("speaking state: the unspoken hook raised (session %s, run %s)",
                        session_id, run_id, exc_info=True)

    def note(self, busy: bool, reason: str, *, session_id: str | None = None,
             run_id: str | None = None) -> None:
        """One edge of one reply. Called from the voice session; never raises."""
        #: 260 step 2. Set only where `_busy` actually moves to False, so the
        #: `finally` below cannot fire on the unchanged path, on an unbound
        #: store, or on a rising edge. It is read after the lock is dropped:
        #: the hook calls into the addressing state machine, which writes a
        #: store row of its own, and this lock is held by every clause of
        #: every reply.
        ended = False
        started = False
        ended_run: str | None = None
        #: BRIEF 328: set under the lock and logged after it is dropped, for
        #: `_note_ended`'s reason -- this lock is held by every clause of every
        #: reply and nothing that can block belongs inside it.
        foreign_of: str | None = None
        try:
            busy = bool(busy)
            with self._lock:
                store = self._store
                if store is None:
                    return
                #: **BRIEF 328: A FALLING EDGE BELONGS TO THE RUN THAT ROSE.**
                #: This writer is ONE PER PROCESS (the class docstring says why)
                #: while `gateway_voice/session.py`'s `_finish_turn` runs PER
                #: SOCKET, so a socket closing while ANOTHER socket of the
                #: session is mid-reply used to write a falling edge for a reply
                #: that is still speaking. Before 327 that edge said
                #: `reply_drained` and OPENED 326's outcome window in the middle
                #: of the robot's own speech; since 327 it says `socket_closed`
                #: and WITHDRAWS the registration -- the conservative wrong
                #: answer, where a real raise earns no outcome row at all and
                #: the scene gist and the gaze read the robot as silent while it
                #: talks.
                #:
                #: **THE REFUSAL NEEDS A SUBJECT.** `_busy_run` is the run the
                #: accepted rising edge named; with nothing remembered there is
                #: no discriminator, and refusing then would be the SAME failure
                #: one direction worse -- the row would stay busy to the ceiling
                #: and the speech-end hook would never fire. So the test is
                #: "this row is busy FOR a named run, and this edge is not it".
                #:
                #: **THE CEILING IS UNTOUCHED AND IS STILL THE WAY BACK.** A run
                #: whose owning socket never writes its edge -- and now a run
                #: whose only falling edge was refused here -- leaves the busy
                #: row standing, and `SPEAKING_DEADLINE_WALL` on that very row
                #: is what the read side bounds it by (`perception/gist.py`).
                #: Nothing here weakens it.
                if not busy and self._busy_run \
                        and str(run_id or "") != self._busy_run:
                    self.skipped_foreign_run += 1
                    if self._foreign_logged != self._busy_run:
                        self._foreign_logged = self._busy_run
                        foreign_of = self._busy_run
                    return
                if busy:
                    #: **THE NEWER REPLY OWNS THE STATE**, whether or not this
                    #: edge is a change: the next reply's first clause is
                    #: enqueued before the last one's socket has finished
                    #: draining, which the gateway's own ordering already
                    #: implies. Taken BEFORE the change test, because a rising
                    #: edge while busy is an UNCHANGED edge and would otherwise
                    #: leave the remembered run naming a reply that is over --
                    #: and the run that is really speaking would then have its
                    #: own ending refused.
                    self._busy_run = str(run_id) if run_id else None
                if busy == self._busy:
                    self.skipped_unchanged += 1
                    return
                self._busy = busy
                if not busy:
                    #: Accepted, so there is no busy run to protect any more: a
                    #: second falling edge after this one is UNCHANGED, which is
                    #: the reading it had before this brief.
                    self._busy_run = None
                ended = not busy
                #: 296: the rising edge, taken inside the lock with the
                #: falling one so the pair cannot be read apart.
                started = busy
                #: Taken INSIDE the lock with the edge, not read off `self`
                #: afterwards: the next clause of the next reply may have
                #: moved on by the time the hook runs, and a hook told the
                #: wrong run would re-stamp the wrong window.
                ended_run = str(run_id) if run_id else None
                self._seq += 1
                now = float(self._now())
                row = {
                    SPEAKING_VERSION: SPEAKING_SCHEMA,
                    SPEAKING_BUSY: busy,
                    SPEAKING_REASON: str(reason or ""),
                    SPEAKING_SEQ: self._seq,
                    SPEAKING_PID: os.getpid(),
                    SPEAKING_WRITTEN_WALL: now,
                    # THE CEILING IS ON EVERY ROW, including a not-busy one, so
                    # that a reader never has to know this module's constant to
                    # decide whether a busy row has expired.
                    SPEAKING_DEADLINE_WALL: now + self.ceiling_s,
                    SPEAKING_SESSION_ID: session_id,
                    SPEAKING_RUN_ID: run_id,
                }
                self.last = row
            #: BRIEF 798b (3): on the store's writer, in the edges' order
            #: (this `set` held his turn 11 times on the loop).
            from .store.read_ahead import write_off_the_loop

            #: Counted when made here (the row is this edge's, in its order);
            #: a write that then fails takes it back (`_publish`).
            with self._lock:
                self.writes += 1
            write_off_the_loop(self._publish, store, row)
        except Exception:  # noqa: BLE001 - publishing never breaks a reply
            with self._lock:
                self.write_errors += 1
            log.exception("voice: publishing %s failed", SPEAKING_STATE_KEY)
        finally:
            #: BRIEF 328: at DEBUG and once per run, outside the lock. It is a
            #: wiring reading and not an incident -- the shape is ordinary on a
            #: session whose sockets churn -- and `skipped_foreign_run` is the
            #: counter a reader censuses.
            if foreign_of is not None:
                log.debug(
                    "voice: a falling edge named run %r while %r is speaking; "
                    "not a change of state (brief 328)",
                    str(run_id or ""), foreign_of)
            #: IN A `finally`, so a publish that raised still tells the hook.
            #: The robot's mouth stopped whether or not the row recording it
            #: reached the store, and the reply window's base is a fact about
            #: the audio, not about the write.
            if ended:
                self._note_ended(str(reason or ""), ended_run)
            #: 296: and the rising edge's hook, in the same `finally` and
            #: for the same reason -- the robot's mouth opened whether or
            #: not the row recording it reached the store.
            if started:
                self._note_started(str(reason or ""), ended_run)

    def _publish(self, store: Any, row: dict[str, Any]) -> None:
        """BRIEF 798b (3): one edge's row, on the store's writer. Never raises."""
        try:
            store.set("state", SPEAKING_STATE_KEY, {"json": row}, writer=WRITER_NAME)
        except Exception:  # noqa: BLE001 - publishing never breaks a reply
            with self._lock:
                self.writes -= 1
                self.write_errors += 1
            log.exception("voice: publishing %s failed", SPEAKING_STATE_KEY)

    def _note_ended(self, reason: str, run_id: str | None = None) -> None:
        """Tell the end-of-speech hook, and never raise into the gateway.

        The same bargain the rest of this module makes: a reply is not worth
        breaking to record that it ended. The failure is counted so
        `/health` can say the hook is wired and silent rather than leaving
        that indistinguishable from a robot that has not spoken.
        """
        with self._lock:
            callback = self._ended
        if callback is None:
            return
        try:
            callback(reason, run_id)
        except Exception:  # noqa: BLE001 - the hook never breaks a reply
            with self._lock:
                self.ended_errors += 1
            log.exception("voice: the end-of-speech hook failed")
        else:
            with self._lock:
                self.ended_fired += 1

    def _note_started(self, reason: str, run_id: str | None = None) -> None:
        """Tell the start-of-speech hook, and never raise into the gateway.

        `_note_ended`'s bargain, in the other direction: a reply is not
        worth breaking to record that it began, and the failure is COUNTED
        so a hook that is wired and silent is not read as a robot that never
        speaks.
        """
        with self._lock:
            callback = self._started
        if callback is None:
            return
        try:
            callback(reason, run_id)
        except Exception:  # noqa: BLE001 - the hook never breaks a reply
            with self._lock:
                self.started_errors += 1
            log.exception("voice: the start-of-speech hook failed")
        else:
            with self._lock:
                self.started_fired += 1

    def describe(self) -> dict[str, Any]:
        with self._lock:
            return {
                "key": SPEAKING_STATE_KEY,
                "bound": self._store is not None,
                "ceiling_s": self.ceiling_s,
                "busy": self._busy,
                "seq": self._seq,
                "writes": self.writes,
                "write_errors": self.write_errors,
                "skipped_unchanged": self.skipped_unchanged,
                #: BRIEF 328: BESIDE `skipped_unchanged` AND DISJOINT FROM IT.
                #: An unchanged edge is a second write of a state the row
                #: already has; this is a falling edge from a socket that does
                #: not own the busy run, which before this brief was taken as
                #: the reply's end. Its unit is the EDGE, as
                #: `skipped_unchanged`'s is: `aclose` writes two (`_finish_turn`
                #: then `_cancel_tts`) and before 328 the second was swallowed
                #: by the change test the first had satisfied.
                "skipped_foreign_run": self.skipped_foreign_run,
                #: The run the busy row belongs to, so a reader can tell "busy
                #: for a named reply" from "busy with no run named" -- the two
                #: the refusal above branches on.
                "busy_run": self._busy_run,
                #: 260 step 2: wired, and how often it has fired. `bound`
                #: above says the same thing for the store, and for the same
                #: reason -- an unwired producer is the fault, not a quiet one.
                "ended_bound": self._ended is not None,
                "ended_fired": self.ended_fired,
                "ended_errors": self.ended_errors,
                #: 296: the rising edge's three, for the same reason.
                "started_bound": self._started is not None,
                "started_fired": self.started_fired,
                "started_errors": self.started_errors,
                "last": self.last,
            }


#: The process's writer. `gateway_voice/session.py` defaults to it exactly as
#: it defaults to `speech_onset.writer()`, so no socket takes a new
#: constructor argument for it and no test has to wire one.
WRITER = SpeakingWriter()


def writer() -> SpeakingWriter:
    return WRITER
