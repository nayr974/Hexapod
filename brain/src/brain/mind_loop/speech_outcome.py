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
`audio.cancelled` the speaking socket knows which run's audio it is ending, the
reply text, and -- through the session's `SpeechProgress` -- how many characters
were emitted and how many had their audio handed to the socket. That is enough
for `spoken`, `cut` and `cancelled`, and, with the PCM byte count the socket
carries, for `spoken_ms`. It is not enough for `silent` or for `chunks`, which
is why `note_run_end` and `note_chunk` exist.

THE FOUR RULINGS OF 2026-09-07 (task 21 Part B, live: 8 of 12 replies wrongly
marked). The planning session's words, and where each one lives:

1. *"Key every mark on the run id the audio belongs to, never the observer's
   current run; a reply still draining after the next ack writes onto its own
   turn."* Every entry point takes `run_id=` and the caller passes the run its
   audio belongs to (`gateway_voice/session.py:_speech_run_id`, which is task
   19's own per-reply binding). `observer.run_id` is only the fallback for a
   caller that does not know, because it is the *session's current* run: the Pi
   opens one socket per reply and reply *n* is still draining when run *n+1* is
   acked (`driven.py:_begin`).
2. *"Session.aclose must not re-mark a reply whose audio already ended; a mark
   is written once per run and a later cancel on a finished run is a no-op."*
   `_Audio.marked` says the run's mark stands; a later `note_audio(False, ...)`
   on it returns without writing. A fresh `audio.start` on the same run clears
   the flag, because v1 (undriven) sends one `audio.start`/`audio.end` pair per
   *clause*, and the reply's later clauses are still that reply's audio.
3. *"A mark that arrives before the turn row exists is held and applied when the
   row is persisted."* `_write` keeps it on `_Audio.pending` instead of dropping
   it, and `brain/turn/engine.py:_persist_assistant_turn` calls `apply_pending`
   with the row it just wrote. The common live case is a barge-in: the interrupt
   lands seconds before the run terminates and the row is written.
4. *"spoken_ms is audio, not wall clock: the PCM seconds sent to the Pi before
   audio.end or the cancel, at the sample rate, which is what the Pi could have
   played."* The caller measures it -- it is the socket that counts bytes -- and
   passes `spoken_ms=`. Nothing here reads a clock any more. The Pi's actual
   playback is still not the brain's to know (voice protocol v1 carries no
   `behind`/`underruns` back).

NOTHING HERE RAISES INTO THE GATEWAY. A reply is not worth breaking to record
what became of it, so every entry point swallows and logs.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Protocol

log = logging.getLogger(__name__)

WRITER = "brain.mind_loop.speech_outcome"

#: How many runs' audio state is kept. One entry is four small fields and it
#: lives from `audio.start` to the write (plus the persist, for a held mark), so
#: this is minutes of speech on a session that never stops talking. A bound
#: rather than a lifetime because the process is long-lived and nothing else
#: would ever evict a run whose socket died mid-reply.
MAX_RUNS = 64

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


def is_broken_terminal(state: str | None) -> bool:
    """Did this run's terminal end the reply badly, rather than finish it?

    **TASK 81: one predicate, three readers.** `driven.py:on_frame` asks it to
    decide whether to write above the sink loop, `_write` asks it to decide
    `cancelled` against `silent`, and `classify` asks it to decide whether the
    reply ended early at all. Spelling the test a fourth time is the fault
    CLAUDE.md names as `pcm_sec` against `pcm_seconds`: a reader and a writer
    share a fact as one constant, never as two strings.

    Substring, not equality, because that is what `driven.py:361` has always
    done and the terminal vocabulary is the body contract's closed set
    (`final`, `aborted`, `error`, `silent`); nothing else in it contains either
    word. It is NOT how `why` is read -- see `classify`.
    """
    return any(b in (state or "").lower() for b in BROKEN_TERMINALS)


#: TASK 75 PART B.2: the event on the stamp row below.
LEDGER_EVENT = "speech_outcome_set"

#: The `ledger.source` it goes under. `gateway`, because that is what the
#: writer IS -- the gateway's own knowledge of what became of a reply's audio
#: -- and because `recall.LEDGER_SOURCES` does not include it, so these rows
#: can never be retrieved into the model's context as a memory.
LEDGER_SOURCE = "gateway"

#: BRIEF 577: the stamp's cut point, read by `context.history.HistorySource.
#: tail` so a line his barge-in cut reaches his turn as cut.
SPOKEN_CHARS_KEY = "spoken_chars"

#: BRIEF 960 (A): `listener(turn_id, run_id, outcome, spoken_chars)` for EVERY
#: reply that reached him (`heard_final`), registered once at start-up
#: (`brain.app`). On 12-11 a reply read the briefing out of its context with
#: no tool call, and nothing that waited on the tool could see it.
HEARD_LISTENERS: list[Any] = []


class StoreLike(Protocol):
    def query(self, table: str, where: dict | None = ..., order: str | None = ...,
              limit: int | None = ...) -> list[dict[str, Any]]: ...
    def set_speech_outcome(self, turn_id: int, *, outcome: str, spoken_ms: int | None = ...,
                           chunks: int | None = ..., writer: str) -> bool: ...


def classify(why: str, *, audio_started: bool, spoken_chars: int, emitted_chars: int,
             terminal: str = "") -> str:
    """The four outcomes of migration 0009, from what the gateway saw.

    `spoken`    the audio ran to its end
    `cut`       ended early, but some of it had been heard
    `cancelled` ended early with nothing heard
    `silent`    the reply never had audio at all

    The distinction between `cut` and `cancelled` is "was any of it heard", not
    "did audio.start fire": a reply whose `audio.start` went out and whose first
    PCM frame did not is a reply nobody heard, and calling that `cut` would put
    a "heard 0 ms of it" mark in the corpus where `cancelled` belongs.

    **TASK 81: `terminal` is the run's terminal state, and it is a FACT, not a
    word in `why`.** A reply whose run ended `error` while a socket was
    speaking it reaches here as `why="error"` -- `session.py:_on_terminal` ->
    `_cancel_tts(reason=state)` -> `_note_audio(False, reason)` -- and
    `CANCEL_MARKERS` contains no `"error"`, so it came out `'spoken'` on a
    reply that made no sound. `"aborted"` escaped only because `"abort"` is a
    substring of it.

    **WHY NOT A SIXTH MARKER.** `CANCEL_MARKERS` is matched as a SUBSTRING
    against a free-text `why` written by six call sites (`audio.start`,
    `audio.end`, `tts_cancel`, `barge_in`, the floor's `DROP_*` reasons,
    "observer closed"), so `"error"` in that tuple would fire on any reason
    that merely contains the word. The terminal comes in keyed on the run it
    belongs to (ruling 1, `SpeechOutcomeRecorder.note_terminal`) and is read
    with `is_broken_terminal`, which is `BROKEN_TERMINALS` and nothing else.

    A broken terminal is never `silent` either: `BROKEN_TERMINALS`' own
    docstring says so ("a reply the engine abandoned is `cancelled`, a reply
    that finished and never needed audio is `silent`"), and it is what
    `_write`'s no-audio branch has always written. The two agree now.

    The default is `""`, which is every caller that does not know a terminal,
    and with it this function behaves exactly as it did.
    """
    broken = is_broken_terminal(terminal)
    if not broken and not audio_started and emitted_chars <= 0:
        return "silent"
    ended_early = broken or any(marker in (why or "").lower() for marker in CANCEL_MARKERS)
    if not ended_early:
        return "spoken"
    return "cut" if spoken_chars > 0 else "cancelled"


def heard_chars(observer: Any, run_id: str) -> int | None:
    """BRIEF 718 (5): the characters of `run_id`'s reply the body reported as
    PLAYED (`playback` frame, `text_played`, contract 3.8), or None.

    The review found the cut point was the clauses SENT (`SpeechProgress.
    spoken_chars`, credited when a clause's frames go to the socket), up to
    about two seconds ahead of what he heard, so the line he barged was kept
    longer than he heard it. The body's last position frame for THIS run is
    what was played; a frame of another run (the reply before), or none,
    says nothing about this one and the caller keeps the sent count."""
    session = getattr(observer, "session_id", None)
    if not session or not run_id:
        return None
    try:
        from ..context.emotion_tags import spoken_len
        from ..gateway_voice.playback import PLAYBACK

        window = PLAYBACK.window(str(session))
    except Exception:  # noqa: BLE001 - a position unread is the sent count
        log.debug("speech outcome: no playback window for %s", session, exc_info=True)
        return None
    if not window.seen or str(window.run_id or "") != str(run_id) or not window.text_played:
        return None
    heard = spoken_len(window.text_played)
    return heard if heard > 0 else None


class _Audio:
    """One run's audio, as this process saw it."""

    __slots__ = ("audio_ms", "chunks", "heard_waiters", "marked", "opened", "opened_at",
                 "over", "over_waiters", "pending", "producing", "progress_at", "terminal")

    def __init__(self) -> None:
        #: An `audio.start` has been seen for this run. Sticky: it is the
        #: classifier's `audio_started`, and a reply whose audio opened is never
        #: `silent` afterwards.
        self.opened = False
        #: Clauses whose PCM went to the socket. Not popped at the write: v1
        #: ends the audio once per clause, and the second end must still carry
        #: the whole reply's count.
        self.chunks = 0
        #: This run's mark stands (ruling 2). Cleared by a new `audio.start`.
        self.marked = False
        #: `(outcome, spoken_ms, chunks, spoken_chars, why, terminal)` waiting
        #: for the turn row (ruling 3). BRIEF 577: the cut point and the stamp's
        #: fields travel with it, so a held mark is stamped like any other.
        self.pending: tuple[str, int | None, int | None, int | None, str, str] | None = None
        #: TASK 81: this RUN's terminal state, or "" while it is still
        #: streaming. Per run and never the observer's current one, for
        #: ruling 1's reason: reply *n* is still draining when run *n+1* is
        #: acked, and *n*'s outcome is not *n+1*'s terminal's business.
        self.terminal = ""
        #: BRIEF 598: this reply's last audio has gone, or it will never be
        #: spoken: an audio end AFTER the run's terminal (an end before it is
        #: a tool turn's opening line, with the answer still to come), a
        #: dropped reply, or a terminal with nothing pending. Cleared by more
        #: audio. `over_waiters` are `when_over`'s one-shot callbacks.
        self.over = False
        self.over_waiters: list[Any] = []
        #: BRIEF 960: `when_heard`'s one-shot callbacks, called at the stamp
        #: that says this reply reached him (`heard_final`).
        self.heard_waiters: list[Any] = []
        #: BRIEF 693 (b): when this run's audio first opened (monotonic), and
        #: the PCM sent for it so far, as milliseconds (`note_audio_ms`): the
        #: audio's expected end (`expected_end`).
        self.opened_at: float | None = None
        self.audio_ms = 0
        #: A HEARD LINE IS NOT CALLED UNHEARD: the gateway is producing this
        #: run's audio (a clause requested and not yet ended, `note_producing`),
        #: and when it last produced (a clause's start or end, or audio counted),
        #: monotonic. Turns 46268 and 47117 were given up 3 s after their first
        #: PCM with clause 0 still going out; 47287 and 47306 2 s after the
        #: terminal's `silent` with clause 0 requested and its first chunk 3.2
        #: and 4.0 s away. No deadline runs while this is set.
        self.producing = False
        self.progress_at: float | None = None


class SpeechOutcomeRecorder:
    """Per-run audio state, and the write when that run's audio ends.

    One instance per process, keyed by run id -- never by "the observer's
    current run", which is the session's and moves on at the next ack while the
    reply before it is still draining (ruling 1).
    """

    __slots__ = ("_lock", "_runs", "_store", "_writer")

    def __init__(self, store: StoreLike | None = None, *, writer: str = WRITER) -> None:
        self._store = store
        self._writer = writer
        self._runs: OrderedDict[str, _Audio] = OrderedDict()
        self._lock = threading.Lock()

    def bind(self, store: StoreLike | None) -> None:
        """Give the recorder its store. With none, every call is a no-op."""
        self._store = store

    def follows(self, store: Any) -> bool:
        """BRIEF 693: does this recorder write the audio outcomes of `store`'s
        turns (bound to it, or to the store a `ReadAhead` wraps)? False with no
        store bound: nothing in this process records what became of audio."""
        bound = self._store
        if bound is None or store is None:
            return False
        return bound is store or bound is getattr(store, "_store", None)

    def note_audio_ms(self, observer: Any, ms: int, *, run_id: str | None = None) -> None:
        """BRIEF 693 (b): the PCM sent for this run so far, as milliseconds
        (`VoiceSession._audio_ms`, at each clause's hand-off). Never raises."""
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                state = self._state(rid)
                state.audio_ms = max(state.audio_ms, int(ms or 0))
                state.progress_at = time.monotonic()
        except Exception:  # noqa: BLE001 - a count never breaks a reply
            log.exception("speech outcome: counting audio failed")

    def note_producing(self, observer: Any, on: bool, *, run_id: str | None = None) -> None:
        """A heard line is not called unheard: one of this run's clauses is
        being produced (`on`, `VoiceSession._speak`'s start) or has ended
        however it ended (its `finally`). Writes nothing. Never raises."""
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                state = self._state(rid)
                state.producing = bool(on)
                state.progress_at = time.monotonic()
        except Exception:  # noqa: BLE001 - a note never breaks a reply
            log.exception("speech outcome: noting production failed")

    def producing(self, run_id: str | None) -> bool:
        """Is the gateway producing this run's audio now? Never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id or ""))
                return bool(state is not None and state.producing)
        except Exception:  # noqa: BLE001
            return False

    def last_progress(self, run_id: str | None) -> float | None:
        """When the gateway last produced this run's audio (monotonic), or
        None. Never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id or ""))
                return None if state is None else state.progress_at
        except Exception:  # noqa: BLE001
            return None

    def expected_end(self, run_id: str | None) -> float | None:
        """BRIEF 693 (b): when this run's audio should end (monotonic): its
        first audio plus the clauses' audio sent so far, and never before the
        gateway last produced it (`progress_at`: a voice slower than real
        time, 47306's 0.42 audio s per wall s, sends its end later than its
        first audio plus its length). None before it opens. Never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id or ""))
                if state is None or state.opened_at is None:
                    return None
                return max(state.opened_at + state.audio_ms / 1000.0,
                           state.progress_at or 0.0)
        except Exception:  # noqa: BLE001
            return None

    def audio_s(self, run_id: str | None) -> float | None:
        """BRIEF 693b (2): the seconds of PCM sent for this run's reply so far
        (`note_audio_ms`), or None when none was. Never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id or ""))
                if state is None or not state.audio_ms:
                    return None
                return state.audio_ms / 1000.0
        except Exception:  # noqa: BLE001
            return None

    def audio_opened(self, run_id: str | None) -> bool:
        """BRIEF 693: has an `audio.start` been seen for this run? Never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id or ""))
                return bool(state is not None and state.opened)
        except Exception:  # noqa: BLE001
            return False

    # -- the gateway's side ------------------------------------------------

    def note_audio(self, observer: Any, open_: bool, why: str = "", *,
                   run_id: str | None = None, spoken_ms: int | None = None) -> None:
        """`driven.RunObserver.note_audio`'s one call. Never raises.

        `run_id` is the run whose audio this is (ruling 1); with none given the
        observer's current run is used, which is right only when the two cannot
        have diverged. `open_=True` opens the run's audio; `open_=False`
        classifies and writes, with `spoken_ms` the PCM already sent (ruling 4).
        """
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                state = self._state(rid)
                if open_:
                    state.opened = True
                    if state.opened_at is None:
                        state.opened_at = time.monotonic()
                    state.over = False
                    # v1 sends a pair per clause, so more audio for a run whose
                    # mark was already written re-opens it; the end of THIS
                    # audio writes again, with the reply's whole PCM.
                    state.marked = False
                    return
                over = self._over(state) if state.terminal else []
                if state.marked:
                    # Ruling 2: `Session.aclose` cancels unconditionally when
                    # the Pi closes the per-reply socket, seconds after
                    # `audio.end`. That is not a second outcome.
                    _fire(over, rid)
                    return
                state.marked = True
                opened, chunks, terminal = state.opened, state.chunks, state.terminal
            _fire(over, rid)
            self._write(observer, rid, why, audio_started=opened, spoken_ms=spoken_ms,
                        chunks=chunks or None, terminal=terminal)
        except Exception:  # noqa: BLE001 - recording an outcome never breaks a reply
            log.exception("speech outcome: recording failed for run %r",
                          run_id or getattr(observer, "run_id", None))

    def note_chunk(self, observer: Any, count: int = 1, *, run_id: str | None = None) -> None:
        """One clause's audio has been handed to the socket. Never raises.

        Called from `gateway_voice/session.py` beside `SpeechProgress.note_spoken`,
        which is credited per clause. The gateway counts characters everywhere
        else; this is the only place a clause boundary is visible, which is why
        `chunks` cannot be derived and has to be counted here.

        `run_id` for ruling 1's reason again, and this is where it showed as a
        wrong *number* rather than a missing row: a reply still draining after
        the next ack credited its last clauses to the next run, so one turn's
        `chunks` came out short and the next one's inflated (task 21 B.1,
        `r04e274e95845`'s 25 for 21 clauses).
        """
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                self._state(rid).chunks += max(0, int(count))
        except Exception:  # noqa: BLE001 - counting a chunk never breaks a reply
            log.exception("speech outcome: counting a chunk failed")

    def note_cancelled(self, observer: Any, *, run_id: str | None = None,
                       why: str = "", over_mark: bool = False) -> None:
        """**This reply will never be spoken.** Task 30 Part C. Never raises.

        `gateway_voice/floor.py`'s queue calls it for a reply a barge dropped
        or a third arrival displaced: a reply that was admitted, accumulated
        its text, and was ended before one PCM frame of it went out.

        It writes `cancelled` -- one of the four existing outcomes of migration
        0009, and the one whose definition this is -- WITHOUT classifying,
        which is the whole reason it exists rather than a `note_audio(False,
        "barge")`. `classify` reads `spoken_chars` and `emitted_chars` off the
        observer's `SpeechProgress`, and that hook is the SESSION's, not the
        reply's: while a queued reply waits, those counters belong to the reply
        that holds the floor and is being heard. Classifying against them would
        mark a reply nobody heard a word of `cut`, which is precisely the lie
        task 21 Part B removed from this column.

        Ruling 2 still governs: a run whose mark is already written is not
        re-marked, so a drop that races the socket's own close writes once.
        BRIEF 893: `over_mark` is the hand-over's bound -- a reply whose closed
        socket marked it and that no successor spoke is `cancelled`, whatever
        the close wrote, unless audio of it ever opened.
        """
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                state = self._state(rid)
                over = self._over(state)
                marked, state.marked = state.marked, True
                chunks = state.chunks
                if over_mark and not state.opened:
                    marked = False
            _fire(over, rid)
            if marked:
                return
            self._write(observer, rid, why or "cancelled", audio_started=False,
                        spoken_ms=None, chunks=chunks or None, outcome="cancelled")
        except Exception:  # noqa: BLE001 - recording an outcome never breaks a reply
            log.exception("speech outcome: recording a dropped reply failed for run %r",
                          run_id or getattr(observer, "run_id", None))

    def note_terminal(self, observer: Any, state: str | None, *,
                      run_id: str | None = None) -> None:
        """**This run has reached `state`.** Task 81. Writes nothing. Never raises.

        Called from `driven.RunObserver.on_frame`'s `run_state` arm for every
        terminal, before the sinks are told. It records the fact on the RUN
        (ruling 1, not on the observer, whose `done` is the *session's* current
        run and has moved on while reply *n* is still draining), so that the
        socket's own `note_audio(False, state)` a moment later can be
        classified by what the run did rather than by whether the reason string
        happens to contain one of `CANCEL_MARKERS`.

        WHY IT IS NEEDED AT ALL, given `note_run_end` beside it: both of
        `driven.py`'s `note_run_end` calls are inside `if not self.audio_open`,
        so a reply whose `audio.start` is already out reaches its terminal with
        NO write from the observer, and the speaking socket's `_cancel_tts` is
        the only writer. That is the arm `error` was `'spoken'` on.

        It does not mark, does not write and does not touch `pending`: a
        terminal is not an outcome, and ruling 2 still belongs to whoever
        writes one.
        """
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                self._state(rid).terminal = str(state or "")
        except Exception:  # noqa: BLE001 - recording a terminal never breaks a reply
            log.exception("speech outcome: recording a terminal state failed")

    def note_run_end(self, observer: Any, state: str | None, *,
                     run_id: str | None = None) -> None:
        """A run ended having never opened audio. Never raises.

        Called from `driven.RunObserver.on_frame`'s terminal branch, inside the
        `not self.audio_open` arm -- the one place the gateway knows a reply is
        over and nothing ever spoke it. Without this the column stays NULL for
        such replies, which reads as "never reached the gateway" when the truth
        is "reached it and made no sound".

        A run whose audio DID open is not this method's business: `note_audio`
        owns it, so this is a no-op rather than a second write.

        **TASK 79: the caller's guard is no longer `audio_open` alone.** That
        flag cannot tell "no audio" from "audio not yet", and the live driven
        path is exactly "not yet": the reply's first PCM arrives 0.41 to 0.59 s
        AFTER the terminal, so this method was called on replies about to speak
        for seconds and wrote `'silent'` over them until `audio.end` corrected
        it -- or for ever, if it never came. The call site now asks the sockets
        themselves whether any of the reply's speech is still pending
        (`driven.RunObserver._pending_speech`, which reads
        `VoiceSession._speech_pending`) and calls this only when the answer is
        a definite no. Nothing in this method changed, and nothing in it should
        have: it was right about the case it was given and wrong about which
        cases it was given.
        """
        try:
            rid = self._run_id(observer, run_id)
            if not rid:
                return
            with self._lock:
                audio = self._state(rid)
                # Task 81: the terminal is the run's whether or not this method
                # goes on to write one, so an `audio.end` that arrives after it
                # is classified against it too.
                audio.terminal = str(state or "")
                #: BRIEF 598: the caller has found nothing of this reply still
                #: pending (or the run ended broken): it is over either way.
                over = self._over(audio)
                if audio.opened or audio.marked:
                    _fire(over, rid)
                    return  # audio opened, or the mark is already written
                audio.marked = True
                chunks = audio.chunks
            _fire(over, rid)
            self._write(observer, rid, f"terminal {state or ''}", audio_started=False,
                        spoken_ms=None, chunks=chunks or None, terminal=str(state or ""),
                        no_audio=True)
        except Exception:  # noqa: BLE001
            log.exception("speech outcome: recording a terminal failed")

    # -- the reply hold's side (brief 598) ---------------------------------

    def when_over(self, run_id: str | None, callback: Any) -> None:
        """BRIEF 598: call `callback()` once, when this run's reply is over
        (`_Audio.over`), or now if it already is. `RunEngine._reply_coming`
        is the one caller, and the callback lowers that run's reply hold.
        Never raises: a callback that cannot be registered is called now, so
        the hold is lowered early rather than left up."""
        try:
            rid = str(run_id or "")
            with self._lock:
                state = self._state(rid)
                if not state.over:
                    state.over_waiters.append(callback)
                    return
        except Exception:  # noqa: BLE001 - the hold is lowered rather than leaked
            log.exception("speech outcome: could not wait on run %r's reply", run_id)
        _fire([callback], str(run_id or ""))

    def when_heard(self, run_id: str | None, callback: Any) -> None:
        """BRIEF 960: call `callback(turn_id, outcome, spoken_chars)` once, at
        the stamp that says this run's reply REACHED HIM (`heard_final`): its
        audio ran to its end after the run's terminal (`spoken`, the reply
        over), or his barge-in cut it with some of it heard (`cut`). A run
        never spoken (an inner pass, a dropped reply) never calls it. The
        briefing tool is the caller: a read is given only when it was said.
        Never raises."""
        try:
            rid = str(run_id or "")
            if not rid:
                return
            with self._lock:
                self._state(rid).heard_waiters.append(callback)
        except Exception:  # noqa: BLE001 - a lost waiter never breaks a reply
            log.exception("speech outcome: could not wait on run %r being heard", run_id)

    @staticmethod
    def heard_final(outcome: str, *, over: bool) -> bool:
        """BRIEF 960: does this stamp say the reply reached him, for good? A
        `cut` is final (his barge-in ended it, some of it heard); a `spoken`
        is final only once the reply is over -- an audio end before the run's
        terminal is a tool turn's opening line, the answer still to come.
        PURE."""
        return outcome == "cut" or (outcome == "spoken" and over)

    def _heard(self, turn_id: int, run_id: str, outcome: str,
               spoken_chars: int | None) -> None:
        """BRIEF 960: fire `when_heard`'s waiters on a final heard stamp.
        Outside the lock; never raises."""
        try:
            with self._lock:
                state = self._runs.get(str(run_id))
                if state is None or not self.heard_final(outcome, over=state.over):
                    return
                waiters, state.heard_waiters = state.heard_waiters, []
                listeners = list(HEARD_LISTENERS)
        except Exception:  # noqa: BLE001
            log.exception("speech outcome: reading run %r's heard waiters failed", run_id)
            return
        for callback in waiters:
            try:
                callback(int(turn_id), outcome, spoken_chars)
            except Exception:  # noqa: BLE001 - a waiter never breaks a reply
                log.exception("speech outcome: a heard waiter raised for run %r", run_id)
        #: BRIEF 960 (A): every reply heard, whatever it read from.
        for listener in listeners:
            try:
                listener(int(turn_id), str(run_id), outcome, spoken_chars)
            except Exception:  # noqa: BLE001 - a listener never breaks a reply
                log.exception("speech outcome: a heard listener raised for run %r", run_id)

    @staticmethod
    def _over(state: _Audio) -> list[Any]:
        """Mark the reply over and take its waiters. Under `_lock`."""
        state.over = True
        waiters, state.over_waiters = state.over_waiters, []
        return waiters

    # -- the turn row's side -----------------------------------------------

    def apply_pending(self, run_id: str | None, turn_id: int | None, *,
                      store: StoreLike | None = None) -> bool:
        """Ruling 3: the row this run's mark was waiting for now exists.

        Called by `brain/turn/engine.py:_persist_assistant_turn` with the row it
        just appended. Returns whether a held mark was applied. Never raises:
        a lost annotation must not cost the reply its turn row.
        """
        try:
            if not run_id or not turn_id:
                return False
            with self._lock:
                audio = self._runs.get(str(run_id))
                held = audio.pending if audio is not None else None
                if audio is not None:
                    audio.pending = None
            if held is None:
                return False
            target = store if store is not None else self._store
            if target is None:
                return False
            outcome, spoken_ms, chunks, spoken_chars, why, terminal = held
            target.set_speech_outcome(int(turn_id), outcome=outcome, spoken_ms=spoken_ms,
                                      chunks=chunks, writer=self._writer)
            #: BRIEF 577: a held mark is the barge-in's, the one whose cut
            #: point the next turn's message list needs, so it is stamped too.
            self._stamp(target, int(turn_id), str(run_id), outcome, spoken_ms, chunks,
                        why, terminal, spoken_chars=spoken_chars)
            log.debug("speech outcome: held %s for run %s applied to turn %s",
                      outcome, run_id, turn_id)
            return True
        except Exception:  # noqa: BLE001 - a held mark never breaks a persist
            log.exception("speech outcome: applying a held mark for run %r failed", run_id)
            return False

    # -- the write ---------------------------------------------------------

    @staticmethod
    def _run_id(observer: Any, run_id: str | None) -> str:
        """The run the audio belongs to; the observer's only as a fallback."""
        rid = run_id if run_id else getattr(observer, "run_id", None)
        return str(rid) if rid else ""

    def _state(self, run_id: str) -> _Audio:
        """This run's audio state, newest last, oldest evicted. Under `_lock`."""
        audio = self._runs.get(run_id)
        if audio is None:
            audio = _Audio()
            self._runs[run_id] = audio
            while len(self._runs) > MAX_RUNS:
                self._runs.popitem(last=False)
        else:
            self._runs.move_to_end(run_id)
        return audio

    def _write(self, observer: Any, run_id: str, why: str, *, audio_started: bool,
               spoken_ms: int | None, chunks: int | None = None, terminal: str = "",
               no_audio: bool = False, outcome: str | None = None) -> None:
        """`terminal` is the run's terminal state, whoever supplies it.

        TASK 81: it used also to be the branch selector, which is why it could
        only ever reach `classify` as the word "error" inside `why`. `no_audio`
        is the selector now -- `note_run_end`'s "this run ended and its audio
        never opened at all" -- and `terminal` means one thing on every path.
        """
        store = self._store
        if store is None:
            return
        progress = getattr(observer, "progress", None)
        spoken = int(getattr(progress, "spoken_chars", 0) or 0)
        emitted = int(getattr(progress, "emitted_chars", 0) or 0)
        if outcome is not None:
            # `note_cancelled`'s: the caller KNOWS what became of this reply and
            # the session's shared counters cannot tell it. One of the four
            # existing outcomes; no new outcome is introduced by task 30.
            pass
        elif no_audio:
            # A terminal with no audio: `aborted`/`error` mean the reply was cut
            # short before any sound, which is `cancelled`; anything else is a
            # reply that finished without needing audio, which is `silent`.
            outcome = "cancelled" if is_broken_terminal(terminal) else "silent"
        else:
            outcome = classify(
                why, audio_started=audio_started, spoken_chars=spoken,
                emitted_chars=emitted, terminal=terminal,
            )
        #: BRIEF 718 (5): a cut's point is what the LISTENER heard -- the
        #: body's own `text_played` for this run -- and only failing that the
        #: clauses sent, which run up to two seconds ahead of the sound.
        cut_at = (heard_chars(observer, run_id) or spoken) if outcome == "cut" else None
        turn_id = self._turn_for(store, run_id)
        if turn_id is None:
            # Ruling 3: the row is not there YET. The reply's row is written
            # when the run terminates and an interrupt lands before that, which
            # is the common case in service (task 21 B.2: two barge-ins 3 s and
            # 6 s before their rows, both dropped). Hold it; the persist applies
            # it. A reply a gate dropped never persists a row, and its held mark
            # falls out of `_runs` with the run.
            with self._lock:
                self._state(run_id).pending = (outcome, spoken_ms, chunks, cut_at,
                                               why, terminal)
            log.debug("speech outcome: %s held for run %s until its turn is written",
                      outcome, run_id)
            return
        store.set_speech_outcome(
            turn_id, outcome=outcome, spoken_ms=spoken_ms, chunks=chunks, writer=self._writer
        )
        self._stamp(store, turn_id, run_id, outcome, spoken_ms, chunks, why, terminal,
                    spoken_chars=cut_at)

    def _stamp(self, store: Any, turn_id: int, run_id: str, outcome: str,
               spoken_ms: int | None, chunks: int | None, why: str,
               terminal: str, *, spoken_chars: int | None = None) -> None:
        """TASK 75 PART B.2: every write to the column, as a ledger row.

        WHY IT EXISTS. `set_speech_outcome` is a bare UPDATE and `turns` has no
        `updated_at`, so the column records its LAST value and nothing else --
        not when it was written, not how many times, and not by which of the
        recorder's three entry points. Task 75 Part A could not decide from the
        store whether `gist.SpeechProbe`'s third leg had failed or the outcome
        had legitimately already been set, because the row could not tell it;
        the answer had to be reconstructed from `tts_trace` stamps.

        It is the fault this row makes impossible, and it is a real one: a
        driven reply's first PCM chunk arrives 0.41 to 0.59 s AFTER the run's
        terminal, so `note_run_end` fires with `audio_open` False and writes
        `silent` on a reply that has not made a sound -- and then `audio.end`
        overwrites it with `spoken` seconds later. One column, two writes,
        and until now the first one left no trace at all. Both are rows here.

        A LEDGER ROW AND NOT AN `updated_at` COLUMN. A column is a migration
        on `turns`, which every view, the console and the corpus read, and it
        would still record only the LAST write -- which is exactly the thing
        that was missing. Two rows for two writes is the smaller change and
        the bigger answer.

        NEVER RAISES, and never the reply's text: the row carries ids, the
        outcome and the milliseconds, in the same discipline as every other
        row in this gateway.
        """
        try:
            append = getattr(store, "append", None)
            if not callable(append):
                return
            append("ledger", {"source": LEDGER_SOURCE, "json": {
                "event": LEDGER_EVENT,
                "turn_id": int(turn_id),
                "run_id": run_id,
                "outcome": outcome,
                "spoken_ms": spoken_ms,
                "chunks": chunks,
                # Which entry point wrote it, so "a reply that finished" and
                # "a terminal with no audio open" are distinguishable without
                # reading this file.
                "why": why,
                "terminal": terminal or None,
                #: BRIEF 577: on a `cut` reply, how many characters of its
                #: speech (tags and cues stripped) had their audio handed to
                #: the socket -- where his barge-in cut it. A count, never
                #: text; None on every other outcome.
                SPOKEN_CHARS_KEY: spoken_chars,
            }}, writer=self._writer)
        except Exception:  # noqa: BLE001 - a stamp never breaks a reply
            log.exception("speech outcome: stamping turn %s failed", turn_id)
        #: BRIEF 960: what this reply carried is GIVEN at its last spoken token.
        self._heard(turn_id, run_id, outcome, spoken_chars)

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


#: The process-wide recorder. `driven.py` and `gateway_voice/session.py` call
#: it, `brain/turn/engine.py` hands it the row a held mark was waiting for, and
#: `brain.app` binds the store at start-up.
def _fire(waiters: list[Any], run_id: str) -> None:
    """`when_over`'s callbacks, outside the lock. Never raises."""
    for callback in waiters:
        try:
            callback()
        except Exception:  # noqa: BLE001 - a waiter never breaks a reply
            log.exception("speech outcome: a reply-over waiter raised for run %r", run_id)


RECORDER = SpeechOutcomeRecorder()
