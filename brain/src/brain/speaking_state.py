"""TASK 75 PART B.2: the robot's own speech, published for perception to read.

    gateway_voice/session.py                perception (the scene gist)
    ------------------------                ---------------------------
    _enqueue        -> note(True)  -->  SpeakingWriter.note()
                                          store.set("state", "voice.speaking")
    _finish_turn    -> note(False)      <-- SpeechProbe.busy(), one keyed read
    _cancel_tts     -> note(False)          on the gist's 60 s slot
    aclose          -> note(False)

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
        self.last: dict[str, Any] | None = None

    def bind(self, store: Any) -> None:
        """`brain.app` hands the store over at start-up, as it does `RECORDER`."""
        with self._lock:
            self._store = store

    def note(self, busy: bool, reason: str, *, session_id: str | None = None,
             run_id: str | None = None) -> None:
        """One edge of one reply. Called from the voice session; never raises."""
        try:
            busy = bool(busy)
            with self._lock:
                store = self._store
                if store is None:
                    return
                if busy == self._busy:
                    self.skipped_unchanged += 1
                    return
                self._busy = busy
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
            store.set("state", SPEAKING_STATE_KEY, {"json": row}, writer=WRITER_NAME)
            with self._lock:
                self.writes += 1
        except Exception:  # noqa: BLE001 - publishing never breaks a reply
            with self._lock:
                self.write_errors += 1
            log.exception("voice: publishing %s failed", SPEAKING_STATE_KEY)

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
                "last": self.last,
            }


#: The process's writer. `gateway_voice/session.py` defaults to it exactly as
#: it defaults to `speech_onset.writer()`, so no socket takes a new
#: constructor argument for it and no test has to wire one.
WRITER = SpeakingWriter()


def writer() -> SpeakingWriter:
    return WRITER
