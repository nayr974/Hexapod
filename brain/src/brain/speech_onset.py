"""TASK 54 PART B.1: the speech-onset publisher, and the voice-busy state.

    the gateway                         perception (SEV)
    -----------                         ----------------
    vad.py:278  _triggered = True  -->  OnsetWriter.note_onset()
                                          write temp + os.replace
                                        $XDG_RUNTIME_DIR/hexapod/speech-onset.json
    engine._append_run_row(PENDING) -->  bind the run to the onset
    engine._append_run_row(FINAL)   -->  clear                      <-- read here,
                                                                       zero round trip

WHAT THIS IS FOR, IN ONE PARAGRAPH. A voice turn that arrives while a clip
describe is in flight waits for the describe's prefill step to end: 1,767 ms
median and 2,540 ms worst against 512 ms of clear air, every row over Ryan's
one-second bound (results 53 F.3). The scheduler will not preempt an in-flight
prefill for a priority-0 turn (results 49 Part D), so the only lever that
removes the wait is NOT HAVING THE DESCRIBE THERE -- do not submit a clip once
he has begun to speak, and abort one already running. This module is the half
of that which knows when he has begun.

WHY A NEW MODULE AND NOT `gateway_voice/`. Two callers on opposite sides of
the brain: `gateway_voice/session.py` sets the state and `turn/engine.py`
clears it. `turn/engine.py` already imports `..gateway`; making it import
`..gateway_voice` as well to reach a writer would be a layering inversion for
one attribute. This sits under neither.

WHAT IT DELIBERATELY DOES NOT DO.

* **It does not extend over the robot's own speech tail.** `gist.py:257`
  records the audio running p50 9.3 s and p95 30.4 s past FINAL. TTS is a
  different engine, so a describe during the tail costs the turn nothing, and
  holding for a p95 of 30.4 s would suppress describes for half a minute per
  turn. A barge arriving during the tail is the ABORT path, which fires on the
  next onset; it is not a reason for a longer hold.
* **It exempts no session.** `gist.SpeechProbe`'s own header says why: "The
  TTS engine is one engine on one box; a bench session's reply contends with a
  gist exactly as the robot's does", and results 33 A.3.6 run 8 is what an
  exemption cost. A bench socket that pushes audio sets this state too, and
  the row says which session it was.
* **It never raises into the VAD.** `note_onset` runs inside
  `SileroVad.feed`'s window loop, on the event loop thread, between the frame
  and `speech_start`. Every failure here is counted and swallowed; a robot
  that cannot write a file still has to hear.
"""

from __future__ import annotations

import json
import logging
import os
import pathlib
import tempfile
import threading
import time
from collections import deque
from typing import Any

from .row_keys import (
    ONSET_BUSY,
    ONSET_DEADLINE_WALL,
    ONSET_FILENAME,
    ONSET_FIRST_VOICED_WALL,
    ONSET_OPEN_WALL,
    ONSET_OVERHEARD,
    ONSET_PID,
    ONSET_REASON,
    ONSET_REASON_CEILING,
    ONSET_REASON_FIRST_DELTA,
    ONSET_REASON_RUN_TERMINAL,
    ONSET_REASON_SPEECH,
    ONSET_REASON_START,
    ONSET_REPLY_COMING,
    ONSET_REPLY_DEADLINE_WALL,
    ONSET_RUN_ID,
    ONSET_SCHEMA,
    ONSET_SEQ,
    ONSET_SESSION_ID,
    ONSET_VERSION,
    ONSET_WRITTEN_WALL,
)

log = logging.getLogger(__name__)

__all__ = [
    "CEILING_S",
    "ENABLED_ENV",
    "END_ENV",
    "END_FINAL",
    "END_FIRST_DELTA",
    "END_POINTS",
    "OnsetWriter",
    "PATH_ENV",
    "VOICE_TRIGGERS",
    "default_state_path",
    "set_writer",
    "writer",
]


#: THE CEILING'S DEFAULT, AND THE HONEST STORY OF WHERE 30 CAME FROM.
#:
#: The state must clear even when nothing ever clears it, because the mic
#: session never learns its turn's `run_id` (results 54 A.2) and because a
#: turn can end with NO RUN AT ALL (`turn_null_run`, `marks.py:318-321`). The
#: brief says to size it from `TURN_MAX_SPEECH_S = 12.0` (`turn_end.py:92`)
#: plus the `final` -> FINAL span, and it also says to say plainly that the
#: second term is unmeasured. It is: results 54 Part A, "what Part A does not
#: establish" item 3 -- "the `final` -> FINAL span on Ryan's turns is
#: unmeasured, and B.6's ceiling needs it. The mic rows that carry `final`
#: carry no `run_id`, so the join that would produce it does not exist in
#: today's rows either."
#:
#: So 30.0 = 12.0 + 18.0, where
#:   * 12.0 is `TURN_MAX_SPEECH_S`, a real cap on the speech half, and
#:   * 18.0 is NOT the `final` -> FINAL span. It is the p95 of `total_ms`
#:     over the 889 FINAL `runs` rows since 2026-09-13 (18,254 ms; p50 4,547,
#:     p99 39,159, max 76,679), which is a DIFFERENT quantity -- whole-run
#:     duration, `submit` to FINAL -- standing in for one nobody has
#:     measured. It is chosen as a stand-in because the span the ceiling
#:     needs is a strict part of what follows the onset, and because 95 % of
#:     runs finish inside it.
#:     Query, read-only against `~/.local/share/hexapod/hexapod.db` on
#:     2026-09-20:
#:       SELECT total_ms FROM runs WHERE state='FINAL' AND total_ms IS NOT
#:       NULL AND ts >= '2026-09-13T00:00:00Z' ORDER BY total_ms;
#:
#: IT IS NOT TUNED TO MINIMISE DROPS, and the brief is explicit that it must
#: not be: clips lost to a long answer are Ryan's accepted loss. The ceiling
#: costs nothing at all on a turn that produces a run, because the terminal
#: clears the state first; it costs SEV up to 30 s of describes only in the
#: `turn_null_run` case, and that row has never been written on this box:
#:   SELECT COUNT(*) FROM ledger WHERE json LIKE '%turn_null_run%';  -- 0
#: (read-only, 2026-09-20). One in twenty runs outlives the ceiling (p99 is
#: 39 s), and on those the state clears early and a describe may go out
#: during the tail of a long answer -- which is the fail-open direction, and
#: the direction every other decision in this file takes as well.
CEILING_S = 30.0

#: BRIEF 389: how many recent onsets a ruling may be keyed against. A ruling
#: arrives within a second or two of its utterance's commit (the classifier's
#: ask), and a handful of onsets covers every pause inside that.
ONSET_HISTORY = 16

#: `BRAIN_SPEECH_ONSET=0` restores today's behaviour exactly: nothing is
#: stamped, no file is written, and an existing file is removed at start so a
#: reader cannot be held on a state no writer is maintaining. Perception has
#: its own switch; either one off is off.
ENABLED_ENV = "BRAIN_SPEECH_ONSET"
PATH_ENV = "BRAIN_SPEECH_ONSET_PATH"
CEILING_ENV = "BRAIN_SPEECH_ONSET_CEILING_S"

#: B.6'S END POINT, AS A SETTING, AND THE TWO VALUES ARE THE TWO REACHABLE
#: CANDIDATES OF RESULTS 54 A.2.
#:
#: `final` (the default) clears at the bound run's terminal state -- FINAL,
#: `states.py:26`, in `TERMINAL` at `:47`. It is the conservative choice and
#: A.2 says plainly why it is conservative rather than derived: THE COST OF A
#: DESCRIBE ARRIVING DURING A TURN'S DECODE IS UNMEASURED. The +155 ms of
#: results 52 stage 4 does not bound it -- that arm fires a voice probe into
#: an engine already holding a clip and reports the PROBE's penalty, the
#: mirror image, and the arm has since been renamed mid-decode
#: (`49-prefill-contention.md:417-424`).
#:
#: `first_delta` clears at the bound run's STREAMING row, which `engine.py`
#: appends the moment `ttft_ms` is set -- the turn's first token. It clears
#: seconds earlier and costs SEV far fewer clips, and A.2 says it would be the
#: better end point IF that unmeasured cost is small. The arm that would
#: settle it is named there: a describe fired at a known offset into a live
#: turn's decode, with the instrument on the TURN -- its inter-token gap
#: across the describe's admission, not the describe's own latency. That
#: measurement does not exist on either box.
#:
#: The knob is here so Part D can price the earlier end point without a code
#: change. It is NOT a tuning knob to be turned because clips are being
#: dropped.
END_FINAL = "final"
END_FIRST_DELTA = ONSET_REASON_FIRST_DELTA
END_POINTS = (END_FINAL, END_FIRST_DELTA)
END_ENV = "BRAIN_SPEECH_ONSET_END"

#: Which runs may be bound to an onset. A run with any other trigger is the
#: inner voice, a proactive, a ritual or a presence wake (`states.PRIORITY`)
#: and has nothing to do with Ryan having spoken; binding one would let it
#: clear the busy state in the middle of his sentence.
VOICE_TRIGGERS: frozenset[str] = frozenset({"voice", "web"})


def default_state_path() -> str:
    """`$XDG_RUNTIME_DIR/hexapod/speech-onset.json`, else under the state dir.

    The same choice, for the same reason, as `faces_feed.py:157` and
    `sev.default_keyframe_dir`: tmpfs, so the read is a page-cache hit and
    nothing survives a reboot that should not.

    This one stays in `hexapod` while `sev.default_keyframe_dir` moved to
    `hexapod-perception` (task 111 D.7), and the difference is ownership rather
    than taste: `$XDG_RUNTIME_DIR/hexapod` is THIS unit's `RuntimeDirectory`
    (`deploy/brain.service:234`), so the brain's own onset state being deleted
    when the brain stops is correct -- an onset published by a dead brain is not
    a state anybody should read. Perception's files had no such relationship to
    it, and its pause file was written once and read for ever.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(os.path.join(runtime, "hexapod", ONSET_FILENAME))
    return str(os.path.expanduser(f"~/.local/state/hexapod/{ONSET_FILENAME}"))


def _flag(raw: str | None, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


class OnsetWriter:
    """The one writer. Sets busy at the onset, clears it at the run's terminal.

    THREADING. Every caller is on the brain's event loop thread today -- the
    VAD tap runs inside `session.on_binary` and `_append_run_row` runs inside
    the engine's coroutines -- so the lock is uncontended. It is here anyway
    because the class's contract is "one writer", not "one thread", and a
    half-updated `_state` handed to `os.replace` would be published.

    THE CEILING IS ENFORCED ON THE READ SIDE. `ONSET_DEADLINE_WALL` goes into
    the object and the reader compares it against its own clock, so the
    ceiling needs no timer here, no thread, and no live writer. `expire()` is
    an optimisation that keeps the file honest for a human reading it; it is
    not what makes the ceiling work.
    """

    def __init__(self, path: str | None = None, *, enabled: bool = True,
                 ceiling_s: float = CEILING_S, end_point: str = END_FINAL,
                 clock: Any = time.time, pid: int | None = None) -> None:
        self.path = path or default_state_path()
        self.enabled = bool(enabled)
        self.ceiling_s = float(ceiling_s)
        #: An unrecognised value is the DEFAULT and a warning, never a crash:
        #: a typo in `brain.env` must not stop the gateway mounting.
        if end_point not in END_POINTS:
            log.warning("speech onset: %s=%r is not one of %s; using %s",
                        END_ENV, end_point, END_POINTS, END_FINAL)
            end_point = END_FINAL
        self.end_point = end_point
        self._clock = clock
        self.pid = int(pid if pid is not None else os.getpid())
        self._lock = threading.Lock()
        self._seq = 0
        self._busy = False
        self._session_id: str | None = None
        self._run_id: str | None = None
        self._first_voiced_wall: float | None = None
        self._open_wall: float | None = None
        self._deadline: float | None = None
        self._reason = ONSET_REASON_START
        #: Counters, because a writer that silently failed to write is the
        #: fault this repo keeps finding. They reach `/health`.
        self.writes = 0
        self.write_errors = 0
        self.onsets = 0
        self.cleared_terminal = 0
        self.cleared_first_delta = 0
        self.cleared_ceiling = 0
        self.last_write_us = 0.0
        self.last_error: str | None = None
        #: BRIEF 387: the onset `seq` the addressing classifier ruled OVERHEARD
        #: (a gate drop stored as `turns.source='overheard'`), or None. An
        #: overheard utterance buys no run, so nothing clears the onset before
        #: its 30 s ceiling, and under continuous room speech (the "Fix You"
        #: lyrics, 2026-11-06 18:03-18:51Z) the onset read busy for most of 48
        #: minutes -- his turn, to every reader of it. The ruling is kept
        #: BESIDE the state and never clears it: the file perception reads is
        #: unchanged, and a reader that asks "is this his turn" reads
        #: `overheard` (`snapshot`). The next onset is a new `seq`, so it defers
        #: again until the classifier has spoken on it.
        self._overheard_seq: int | None = None
        self.ruled_overheard = 0
        #: BRIEF 389: ONE RULING PER UTTERANCE. The recent onsets as
        #: `(seq, first_voiced_wall)`, newest last, so a ruling is keyed by
        #: the onset of the utterance it was made on: the classifier rules an
        #: utterance some hundreds of milliseconds after its commit, and a
        #: NEWER onset that began in between is not the one it ruled. Before
        #: 389 the ruling marked whatever onset was current when it arrived.
        self._onsets: deque[tuple[int, float]] = deque(maxlen=ONSET_HISTORY)
        #: Rulings whose utterance's onset is no longer the current one: a
        #: newer onset began after that utterance and keeps its own standing.
        self.ruled_superseded = 0
        #: Rulings with no commit stamp to key them by (387's behaviour: the
        #: current onset is marked).
        self.ruled_unkeyed = 0
        #: BRIEF 390: rulings whose submission's words matched no held commit,
        #: so nothing was marked rather than the newest utterance.
        self.ruled_unmatched = 0
        #: BRIEF 600: THE REPLY HOLD, as `SpeechHold.publish` hands it (run id
        #: -> the wall instant it rose) and its leak bound. Beside the onset,
        #: never part of `busy`: the scene gist reads it to abort a call in
        #: flight when a reply becomes certain, and SEV does not read it.
        self._reply: dict[str, float] = {}
        self._reply_max_s = 0.0
        self.reply_writes = 0
        #: BRIEF 602: called with no argument after each onset is published,
        #: outside the lock, so work sharing gx10-2's GPU with his STT can stop
        #: at his first voiced frame (`Brain._on_speech_onset`: the history
        #: fold on Tier B). None when nothing listens. Never breaks an onset.
        self.on_onset: Any = None

    # ---- the writer's two events ------------------------------------

    def start(self) -> None:
        """Publish the opening object, or remove a stale one when switched off.

        A FRESH GATEWAY PROCESS WITH NO TURN YET READS NOT BUSY, and it reads
        it from a row that says `writer_start` rather than from a missing
        file, so "the writer is up and quiet" and "there is no writer at all"
        are two readings and not one.

        Switched off, this REMOVES the file. Leaving one behind would leave a
        reader holding a state nobody maintains; the staleness rule would
        eventually clear it, but "eventually" is not a restoration of today's
        behaviour and the brief asks for exactly that.
        """
        if not self.enabled:
            self._unlink()
            return
        with self._lock:
            self._busy = False
            self._reason = ONSET_REASON_START
            self._write_locked()

    def note_onset(self, *, first_voiced_wall: float, open_wall: float,
                   session_id: str | None = None) -> None:
        """Ryan has begun to speak. Called from `vad.py:278`, nowhere else.

        Both stamps are WALL CLOCK taken at the moment. Results 54 A.1's
        headline is that neither existed before: the first voiced frame's test
        at `vad.py:274` "stamps, counts and publishes nothing", and every
        `speech_start` landmark downstream is on the VAD's audio clock. The
        96 ms between the two stamps is arithmetic (`vad.py:208,276,277`) and
        Part D measures the wall gap for the first time from these two
        numbers, so neither may be reconstructed from the other.
        """
        if not self.enabled:
            return
        with self._lock:
            self._seq += 1
            self._onsets.append((self._seq, float(first_voiced_wall)))
            self._busy = True
            self._session_id = session_id
            self._run_id = None
            self._first_voiced_wall = float(first_voiced_wall)
            self._open_wall = float(open_wall)
            self._deadline = float(open_wall) + self.ceiling_s
            self._reason = ONSET_REASON_SPEECH
            self.onsets += 1
            self._write_locked()
        listener = self.on_onset
        if callable(listener):
            try:
                listener()
            except Exception:  # noqa: BLE001 - a listener never breaks an onset
                log.exception("speech onset: the onset listener raised")

    def note_run_state(self, *, run_id: str, session_id: str | None,
                       trigger: str, state: Any) -> None:
        """One tap, on `engine._append_run_row`, which is every transition.

        THE BINDING, AND WHY IT IS NOT "ANY TERMINAL CLEARS". A run that was
        already streaming when Ryan opened his mouth reaches FINAL a moment
        later, and letting that terminal clear the state would reopen the
        collision in the middle of his first sentence -- the exact failure
        this module exists to remove. So the state binds to the FIRST run
        whose PENDING row lands after the onset, in the session that heard it,
        with a voice trigger; and only that run's terminal clears it.

        PENDING is what makes "after the onset" free. `_append_run_row(run,
        PENDING)` is the first statement of `_drive`, so a PENDING row seen
        while busy belongs to a run that started after the onset by
        construction. A run already in flight emits STREAMING and terminal
        rows, never a second PENDING.

        Results 54 A.2 chose FINAL over `final`, `first_delta` and first audio:
        `final` lands before `submit` (`marks.py:137` measures that gap on
        purpose), `first_delta` would admit a describe into the turn's own
        decode where its first chunk is 1,600 tokens plus the whole vision
        encode scheduled whole, and first audio is a body-side event that says
        nothing about whether the engine is free. FINAL is the end of
        generation, which is the resource the collision is about. A.2 also
        says plainly that this rests on the cost of a describe landing in a
        turn's decode being UNMEASURED, and is the conservative option under
        that ignorance rather than a conclusion from a number.
        """
        if not self.enabled:
            return
        stored = getattr(state, "stored", None) or str(state)
        terminal = bool(getattr(state, "terminal", False))
        with self._lock:
            if not self._busy:
                return
            if self._expire_locked():
                return
            if terminal:
                if run_id and run_id == self._run_id:
                    self._busy = False
                    self._reason = ONSET_REASON_RUN_TERMINAL
                    self.cleared_terminal += 1
                    self._write_locked()
                return
            if (self.end_point == END_FIRST_DELTA and run_id
                    and run_id == self._run_id and stored == "STREAMING"):
                # The turn's first token. `engine.py` appends this row the
                # moment `ttft_ms` is set, so STREAMING here IS `first_delta`
                # -- the mark results 54 A.2 could not find on any mic-socket
                # row, reached from the engine's side instead.
                self._busy = False
                self._reason = ONSET_REASON_FIRST_DELTA
                self.cleared_first_delta += 1
                self._write_locked()
                return
            if self._run_id is not None or stored != "PENDING":
                return
            if trigger not in VOICE_TRIGGERS:
                return
            if self._session_id is not None and session_id != self._session_id:
                return
            self._run_id = run_id
            self._write_locked()

    def note_overheard(self, *, session_id: str | None = None,
                       heard_at: float | None = None,
                       unmatched: bool = False) -> bool:
        """BRIEF 387: the classifier ruled the utterance under way OVERHEARD.

        Called from the run engine's gate-drop branch when the addressing gate
        stores the turn as `overheard` (`RunEngine.submit`), and from nowhere
        else. Marks the onset as ruled and (BRIEF 897 (b)) writes the file
        with the ruling; it does not clear the onset or touch a bound run.
        Refused (returns False) when no onset is busy, when a run is already
        bound to it (an admitted turn of his owns it), or when the session
        differs from the one that heard it.

        BRIEF 389: `heard_at` is the ruled utterance's COMMIT, wall clock
        (`Turn.committed_at`, else the gateway's `committed.COMMITS` mark, read
        before the classifier was asked). The utterance's onset is the newest
        one that began at or before it; only when that is the CURRENT onset is
        the current onset marked. An onset that began after the ruled
        utterance keeps its own standing until it is ruled itself
        (`ruled_superseded`). With no `heard_at` the current onset is marked,
        387's behaviour, counted as `ruled_unkeyed`.

        BRIEF 390: `unmatched` -- the submission's words matched no commit the
        gateway holds, so the only commit to hand would be another utterance's.
        Nothing is marked (`ruled_unmatched`); the onset keeps its standing
        until its own ruling or its ceiling.
        """
        if not self.enabled:
            return False
        with self._lock:
            if not self._busy or self._run_id is not None:
                return False
            if (self._session_id is not None and session_id is not None
                    and session_id != self._session_id):
                return False
            if unmatched:
                self.ruled_unmatched += 1
                return False
            if heard_at is None:
                self.ruled_unkeyed += 1
            else:
                own = self._onset_of_locked(float(heard_at))
                if own != self._seq:
                    self.ruled_superseded += 1
                    return False
            self._overheard_seq = self._seq
            self.ruled_overheard += 1
            #: BRIEF 897 (b): the ruling is published beside the onset, so the
            #: gist a voice aborted is made again at once (`ONSET_OVERHEARD`).
            self._write_locked()
            return True

    def note_reply_hold(self, coming: Any, max_s: float) -> None:
        """BRIEF 600: the brain's reply hold rose or fell (`SpeechHold.publish`).

        `coming` is the hold's own map, run id -> the wall instant it rose;
        the file carries the sorted ids and the oldest rise plus `max_s`, the
        hold's leak bound, as `ONSET_REPLY_DEADLINE_WALL`. Written only when
        the set of ids changes. Never raises (`_write_locked`)."""
        if not self.enabled:
            return
        try:
            fresh = {str(k): float(v) for k, v in dict(coming or {}).items()}
        except Exception:  # noqa: BLE001 - an unreadable map publishes nothing
            return
        with self._lock:
            if set(fresh) == set(self._reply):
                return
            self._reply = fresh
            self._reply_max_s = float(max_s or 0.0)
            self.reply_writes += 1
            self._write_locked()

    def _reply_deadline_locked(self) -> float | None:
        if not self._reply or self._reply_max_s <= 0:
            return None
        return min(self._reply.values()) + self._reply_max_s

    def _onset_of_locked(self, heard_at: float) -> int | None:
        """BRIEF 389: the seq of the newest onset that began by `heard_at`."""
        own: int | None = None
        for seq, began in self._onsets:
            if began <= heard_at:
                own = seq
        return own

    def expire(self) -> bool:
        """Clear the state if the ceiling has passed. Safe to call at any time.

        NOTHING CALLS THIS TODAY and that is deliberate, recorded here rather
        than left to be discovered: the ceiling is enforced entirely on the
        READ side, from `ONSET_DEADLINE_WALL` inside the object, so the
        behaviour does not depend on anything in this process still running.
        `note_run_state` folds the same check in on its way past. This is the
        affordance for a caller that wants the file on disk to stop saying
        busy -- a human reading it, or a future health poller that is prepared
        to write during a read.
        """
        if not self.enabled:
            return False
        with self._lock:
            return self._expire_locked()

    # ---- what `/health` reads ---------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """No I/O. The brain's `/health` carries the writer's last stamp."""
        with self._lock:
            expired = bool(self._busy and self._deadline is not None
                           and self._clock() >= self._deadline)
            return {
                "enabled": self.enabled,
                "path": self.path,
                # `busy` is what the FILE says; `busy_effective` is what a
                # reader acts on. They differ exactly when the ceiling has
                # passed with no terminal run, because the ceiling is a
                # read-side rule and this process has not rewritten the file.
                # Reporting only the first would show a state as standing that
                # perception has already stopped honouring.
                ONSET_BUSY: self._busy,
                "busy_effective": self._busy and not expired,
                "expired": expired,
                #: BRIEF 387: the onset under way was ruled overheard by the
                #: classifier, so it is not a turn of his (`busy_effective`
                #: still says the room is speaking).
                #: A run bound to the onset since is his turn, ruled or not.
                "overheard": bool(self._busy and not expired
                                  and self._run_id is None
                                  and self._overheard_seq == self._seq),
                "ruled_overheard": self.ruled_overheard,
                #: BRIEF 389: rulings that found a newer onset under way and
                #: left it alone, and rulings with no commit to key them by.
                "ruled_superseded": self.ruled_superseded,
                "ruled_unkeyed": self.ruled_unkeyed,
                "ruled_unmatched": self.ruled_unmatched,
                ONSET_SEQ: self._seq,
                ONSET_PID: self.pid,
                ONSET_REASON: self._reason,
                ONSET_FIRST_VOICED_WALL: self._first_voiced_wall,
                ONSET_OPEN_WALL: self._open_wall,
                ONSET_DEADLINE_WALL: self._deadline,
                ONSET_SESSION_ID: self._session_id,
                ONSET_RUN_ID: self._run_id,
                #: BRIEF 600: the reply hold as last published.
                ONSET_REPLY_COMING: sorted(self._reply),
                ONSET_REPLY_DEADLINE_WALL: self._reply_deadline_locked(),
                "reply_writes": self.reply_writes,
                "ceiling_s": self.ceiling_s,
                "end_point": self.end_point,
                "onsets": self.onsets,
                "cleared_terminal": self.cleared_terminal,
                "cleared_first_delta": self.cleared_first_delta,
                "cleared_ceiling": self.cleared_ceiling,
                "writes": self.writes,
                "write_errors": self.write_errors,
                "last_write_us": round(self.last_write_us, 1),
                "last_error": self.last_error,
                # The floor is ARITHMETIC, not a measurement: results 54 A.1.
                "gap_ms": (None if (self._open_wall is None
                                    or self._first_voiced_wall is None)
                           else round((self._open_wall
                                       - self._first_voiced_wall) * 1000.0, 3)),
            }

    # ---- the file ----------------------------------------------------

    def _expire_locked(self) -> bool:
        if not self._busy or self._deadline is None:
            return False
        if self._clock() < self._deadline:
            return False
        self._busy = False
        self._reason = ONSET_REASON_CEILING
        self.cleared_ceiling += 1
        self._write_locked()
        return True

    def _object_locked(self) -> dict[str, Any]:
        return {
            ONSET_VERSION: ONSET_SCHEMA,
            ONSET_BUSY: self._busy,
            ONSET_SEQ: self._seq,
            ONSET_PID: self.pid,
            ONSET_REASON: self._reason,
            ONSET_FIRST_VOICED_WALL: self._first_voiced_wall,
            ONSET_OPEN_WALL: self._open_wall,
            ONSET_WRITTEN_WALL: float(self._clock()),
            ONSET_DEADLINE_WALL: self._deadline,
            ONSET_SESSION_ID: self._session_id,
            ONSET_RUN_ID: self._run_id,
            ONSET_REPLY_COMING: sorted(self._reply),
            ONSET_REPLY_DEADLINE_WALL: self._reply_deadline_locked(),
            #: BRIEF 897 (b): the onset under way was ruled overheard, by the
            #: snapshot's own rule (a run bound since is his turn).
            ONSET_OVERHEARD: bool(self._busy and self._run_id is None
                                  and self._overheard_seq == self._seq),
        }

    def _write_locked(self) -> None:
        """Whole-object rewrite: temp file in the same directory, then
        `os.replace`, which is atomic on one filesystem. A reader therefore
        sees the old object or the new one, never a torn one, and never takes
        a lock.

        IT NEVER RAISES. This runs inside `SileroVad.feed`, between the frame
        and `speech_start`; an `ENOSPC` on tmpfs must cost a describe gate,
        not the robot's hearing.
        """
        t0 = time.perf_counter()
        payload = json.dumps(self._object_locked(), separators=(",", ":"))
        try:
            directory = os.path.dirname(self.path) or "."
            pathlib.Path(directory).mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=directory, prefix=".onset-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            self.writes += 1
        except Exception as exc:  # noqa: BLE001 -- a file never costs a turn
            self.write_errors += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.warning("speech onset: state not written to %s: %s",
                        self.path, self.last_error)
        finally:
            self.last_write_us = (time.perf_counter() - t0) * 1e6

    def _unlink(self) -> None:
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        except OSError as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"


# =====================================================================
# the process's one writer
# =====================================================================

_WRITER: OnsetWriter | None = None
_WRITER_LOCK = threading.Lock()


def writer() -> OnsetWriter:
    """The process singleton, built from the environment on first use.

    "One writer" is the brief's word and it is a property of the PROCESS, not
    of a socket: the brain runs one voice gateway and one run engine in one
    process, and both of them reach the state through this.

    IT DOES NOT `start()`. Building the object touches no file, so importing
    `turn/engine.py` or constructing a `VoiceSession` in a test cannot publish
    a state. `brain/app.py` calls `start()` once, at the point the voice
    gateway is mounted, which is the only place that knows it is a real
    process and not a fixture. `tests/conftest.py` additionally points
    `BRAIN_SPEECH_ONSET_PATH` at the run's tmp directory, so a suite run on
    gx10-1 beside the live robot cannot write the live state file -- "the
    live session is never a bench" applies to a file as much as to a turn.
    """
    global _WRITER
    with _WRITER_LOCK:
        if _WRITER is None:
            _WRITER = OnsetWriter(
                os.environ.get(PATH_ENV) or None,
                enabled=_flag(os.environ.get(ENABLED_ENV), True),
                ceiling_s=float(os.environ.get(CEILING_ENV) or CEILING_S),
                end_point=(os.environ.get(END_ENV) or END_FINAL).strip().lower(),
            )
        return _WRITER


def set_writer(new: OnsetWriter | None) -> OnsetWriter | None:
    """Swap the singleton; returns the old one. For tests and for `app.py`."""
    global _WRITER
    with _WRITER_LOCK:
        old, _WRITER = _WRITER, new
        return old
