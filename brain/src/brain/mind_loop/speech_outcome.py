"""What happened to a reply's audio, recorded on the turn it belongs to.

Task 20 Part A. Migration 0009 gives every assistant turn `speech_outcome`,
`spoken_ms` and `chunks`; this module is what fills them, and it lives here
rather than in `gateway_voice/` for two reasons. The brief allows this task one
call site in `driven.py` and nothing else under `gateway_voice/`, which belongs
to task 19 while it runs. And the reader is the mind: becoming's corpus, the
daily digest and episodic's beats all ask "was this reply actually heard", so
the writer sits beside them.

WHY IT EXISTS AT ALL. Task 18's first digest read the collapse day of
2026-09-06 as Ryan's -- "repeated loops of identical phrases", "identity
confusion with multiple names" -- when it was the robot's own replies looping,
and most of them were cancelled before they were spoken: 190 of 501 replies in
the four worst sessions reached the speaker (`docs/results/18-mind-slice-2.md`
F.8.3). The digest could not know, because a turn did not carry what became of
its audio.

WHAT THE GATEWAY KNOWS, AND WHAT IT DOES NOT. At `audio.end` or
`audio.cancelled` the observer knows its `run_id`, the reply text, and -- through
the session's `SpeechProgress` -- how many characters were emitted and how many
had their audio handed to the socket. That is enough for `spoken`, `cut` and
`cancelled`, and for `spoken_ms` from this process's own clock. It is not enough
for `silent` or for `chunks`; see "The two call sites this module still needs"
at the bottom of this file.

NOTHING HERE RAISES INTO THE GATEWAY. A reply is not worth breaking to record
what became of it, so every entry point swallows and logs.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Protocol

log = logging.getLogger(__name__)

WRITER = "brain.mind_loop.speech_outcome"

#: Reasons `note_audio(False, why)` carries when the reply was ended rather than
#: finished. `driven.py`'s docstring names `_cancel_tts` as "the barge-in and
#: abort paths that end a reply with `audio.cancelled` and no `audio.end` at
#: all", and `aclose` passes "observer closed", which is the same thing from the
#: other side: the socket went away mid-reply.
CANCEL_MARKERS = ("cancel", "abort", "barge", "closed", "interrupt")

#: Run terminals that mean the reply ended badly rather than simply having
#: nothing to say. `driven.py`'s terminal branch covers four cases at once --
#: "`silent` (no text at all), `aborted` (preempt or stall, before any PCM),
#: `error`, or a `final` on a session with no speaker attached" -- and they are
#: not one outcome: a reply the engine abandoned is `cancelled`, a reply that
#: finished and never needed audio is `silent`.
BROKEN_TERMINALS = ("aborted", "error")


class StoreLike(Protocol):
    def query(self, table: str, where: dict | None = ..., order: str | None = ...,
              limit: int | None = ...) -> list[dict[str, Any]]: ...
    def set_speech_outcome(self, turn_id: int, *, outcome: str, spoken_ms: int | None = ...,
                           chunks: int | None = ..., writer: str) -> bool: ...


def classify(why: str, *, audio_started: bool, spoken_chars: int, emitted_chars: int) -> str:
    """The four outcomes of migration 0009, from what the gateway saw.

    `spoken`    the audio ran to its end
    `cut`       ended early, but some of it had been heard
    `cancelled` ended early with nothing heard
    `silent`    the reply never had audio at all

    The distinction between `cut` and `cancelled` is "was any of it heard", not
    "did audio.start fire": a reply whose `audio.start` went out and whose first
    PCM frame did not is a reply nobody heard, and calling that `cut` would put
    a "heard 0 ms of it" mark in the corpus where `cancelled` belongs.
    """
    if not audio_started and emitted_chars <= 0:
        return "silent"
    ended_early = any(marker in (why or "").lower() for marker in CANCEL_MARKERS)
    if not ended_early:
        return "spoken"
    return "cut" if spoken_chars > 0 else "cancelled"


class SpeechOutcomeRecorder:
    """Per-run audio timing, and the write when the run's audio ends.

    One instance per process. It holds only what is in flight: a start time per
    `run_id`, dropped as soon as the outcome is written, so a session that never
    ends its audio leaks one float and not a row.
    """

    __slots__ = ("_chunks", "_lock", "_started", "_store", "_writer")

    def __init__(self, store: StoreLike | None = None, *, writer: str = WRITER) -> None:
        self._store = store
        self._writer = writer
        self._started: dict[str, float] = {}
        self._chunks: dict[str, int] = {}
        self._lock = threading.Lock()

    def bind(self, store: StoreLike | None) -> None:
        """Give the recorder its store. With none, every call is a no-op."""
        self._store = store

    # -- the gateway's side ------------------------------------------------

    def note_audio(self, observer: Any, open_: bool, why: str = "") -> None:
        """`driven.RunObserver.note_audio`'s one call. Never raises.

        `open_=True` starts the clock for the observer's current run;
        `open_=False` classifies and writes. Both halves are one call site
        because `note_audio` is one method.
        """
        try:
            run_id = getattr(observer, "run_id", None)
            if not run_id:
                return
            if open_:
                with self._lock:
                    self._started.setdefault(str(run_id), time.monotonic())
                return
            with self._lock:
                started = self._started.pop(str(run_id), None)
                chunks = self._chunks.pop(str(run_id), None)
            self._write(observer, str(run_id), why, started, chunks)
        except Exception:  # noqa: BLE001 - recording an outcome never breaks a reply
            log.exception(
                "speech outcome: recording failed for run %r",
                getattr(observer, "run_id", None),
            )

    def note_chunk(self, observer: Any, count: int = 1) -> None:
        """One clause's audio has been handed to the socket. Never raises.

        Called from `gateway_voice/session.py` beside `SpeechProgress.note_spoken`,
        which is credited per clause. The gateway counts characters everywhere
        else; this is the only place a clause boundary is visible, which is why
        `chunks` cannot be derived and has to be counted here.
        """
        try:
            run_id = getattr(observer, "run_id", None)
            if not run_id:
                return
            with self._lock:
                self._chunks[str(run_id)] = self._chunks.get(str(run_id), 0) + max(0, int(count))
        except Exception:  # noqa: BLE001 - counting a chunk never breaks a reply
            log.exception("speech outcome: counting a chunk failed")

    def note_run_end(self, observer: Any, state: str | None) -> None:
        """A run ended having never opened audio. Never raises.

        Called from `driven.RunObserver.on_frame`'s terminal branch, inside the
        `not self.audio_open` arm -- the one place the gateway knows a reply is
        over and nothing ever spoke it. Without this the column stays NULL for
        such replies, which reads as "never reached the gateway" when the truth
        is "reached it and made no sound".

        A run whose audio DID open is not this method's business: `note_audio`
        has already written it, and the `_started` entry is gone, so a late
        terminal here is a no-op rather than a second write.
        """
        try:
            run_id = getattr(observer, "run_id", None)
            if not run_id:
                return
            with self._lock:
                if str(run_id) in self._started:
                    return  # audio opened; note_audio owns this run
                chunks = self._chunks.pop(str(run_id), None)
            self._write(observer, str(run_id), f"terminal {state or ''}", None, chunks,
                        terminal=str(state or ""))
        except Exception:  # noqa: BLE001
            log.exception("speech outcome: recording a terminal failed")

    # -- the write ---------------------------------------------------------

    def _write(self, observer: Any, run_id: str, why: str, started: float | None,
               chunks: int | None = None, *, terminal: str = "") -> None:
        store = self._store
        if store is None:
            return
        progress = getattr(observer, "progress", None)
        spoken = int(getattr(progress, "spoken_chars", 0) or 0)
        emitted = int(getattr(progress, "emitted_chars", 0) or 0)
        if terminal:
            # A terminal with no audio: `aborted`/`error` mean the reply was cut
            # short before any sound, which is `cancelled`; anything else is a
            # reply that finished without needing audio, which is `silent`.
            outcome = ("cancelled" if any(b in terminal.lower() for b in BROKEN_TERMINALS)
                       else "silent")
        else:
            outcome = classify(
                why, audio_started=started is not None, spoken_chars=spoken, emitted_chars=emitted
            )
        spoken_ms = None if started is None else max(0, int((time.monotonic() - started) * 1000))
        turn_id = self._turn_for(store, run_id)
        if turn_id is None:
            # A reply whose turn was never persisted -- a gate dropped it, or the
            # run never reached the store. Not an error: there is no row to mark.
            log.debug("speech outcome: no assistant turn for run %s (%s)", run_id, outcome)
            return
        store.set_speech_outcome(
            turn_id, outcome=outcome, spoken_ms=spoken_ms, chunks=chunks, writer=self._writer
        )

    @staticmethod
    def _turn_for(store: StoreLike, run_id: str) -> int | None:
        """The assistant turn this run produced, newest first.

        `query` never joins (store contract), so this is the one lookup: the
        engine writes the reply with the run's id on it.
        """
        rows = store.query(
            "turns", where={"run_id": run_id, "role": "assistant"}, order="id desc", limit=1
        )
        if not rows:
            return None
        return int(rows[0]["id"])


#: The process-wide recorder. `driven.py` calls this; `brain.app` binds the
#: store to it at start-up (see the note below -- that binding is task 19's
#: file and is recorded, not made here).
RECORDER = SpeechOutcomeRecorder()


# --------------------------------------------------------------------------
# The call sites this module still needs, for whoever owns those files.
#
# Task 20's brief gives this task ONE call site in `brain/gateway_voice/
# driven.py` and nothing else under `gateway_voice/`, `deploy/`, the `Makefile`
# or `brain/app.py`. The one taken is in `RunObserver.note_audio`, at the end of
# the method, covering both halves:
#
#     from ..mind_loop.speech_outcome import RECORDER
#     RECORDER.note_audio(self, open_, why)
#
# Three more are needed and are NOT made here:
#
# 1. `brain/app.py`, at start-up, beside the other store wiring:
#        from .mind_loop.speech_outcome import RECORDER
#        RECORDER.bind(store)
#    Without it every call is a no-op and no outcome is ever written. This is
#    the one that makes the feature live.
#
# 2. `silent`. A tag-only or text-only reply never calls `note_audio` at all,
#    so this module never hears about it and the column stays NULL -- which
#    reads as "never reached the gateway" rather than "reached it and made no
#    sound". The fix is one call where the run's terminal frame is handled in
#    `driven.RunObserver.on_frame`, when the run ends having never opened audio:
#        RECORDER.note_run_end(self, self.done)
#    `note_run_end` is deliberately not written yet: an unused entry point that
#    nothing calls is worse than an absent one, and the classifier already
#    returns `silent` for that state, so the method is three lines when its call
#    site exists.
#
# 3. `chunks`. The gateway counts characters, not clauses: `SpeechProgress`
#    carries `emitted_chars` and `spoken_chars` and no clause counter, and the
#    per-clause credit happens in `gateway_voice/session.py` (`note_spoken`),
#    which this task does not own. Until a per-clause call exists, `chunks` is
#    written as NULL rather than guessed at from character counts. The call
#    would be one line beside that credit:
#        RECORDER.note_chunk(observer)
#
# Recorded in `docs/results/20-mind-slice-3.md` as well, so the live
# verification on gx10-1 picks them up.
# --------------------------------------------------------------------------
