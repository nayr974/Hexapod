"""TASK 54 PART B: perception's end of the speech-onset channel.

The brain's voice gateway writes `$XDG_RUNTIME_DIR/hexapod/speech-onset.json`
at `vad.py:278`, the instant the VAD opens; this reads it. Both sides spell
every key through `row_keys`, which is hand-mirrored in `brain/row_keys.py`
and held equal by `tests/rules/test_row_keys.py`.

WHY A SECOND READER AND NOT `gist.SpeechProbe`. Three reasons, and the third
is the one that would have bitten.

1. **It is a different question.** `SpeechProbe` asks "is a run live", which
   results 52 Part D stage 1 measured at 2,638 ms p50 behind the first voiced
   frame -- it cannot fire for any turn younger than 2.6 s. This asks "has he
   begun to speak", which is the same instant the VAD opened. They are kept as
   two objects because they are two facts; the old gate is not replaced and
   still runs.
2. **It is a different channel.** `SpeechProbe` does two store queries over
   `store.sock`. This reads one file. The pre-POST read has to be zero round
   trip.
3. **IT IS READ FROM A SECOND THREAD.** `SpeechProbe.busy()` is called only
   from SEV's tick thread and mutates `reads`/`read_errors` with no lock. The
   new read happens on the tick thread AND on the worker thread AND on the
   onset watcher, so its counters are mutated under a lock. Adding the second
   and third caller to `SpeechProbe` instead would have raced its counters
   silently -- the counts would simply have been wrong, which is the quietest
   kind of broken instrument.

WHICH WAY IT FAILS, AND WHY. Busy is a claim; not busy is the absence of one.
Every unknown here resolves to NOT BUSY: no file, an unreadable file, an
unparseable one, an unrecognised schema, a deadline already past, or a file
older than `STALE_S` whose writer PID is gone. Nothing manufactures busy.

That is the opposite of `gist.SpeechProbe`'s "unknown is not quiet"
(`gist.py:273-279`), and deliberately: that probe's unknown is a store socket
that will not answer, which usually means the brain is not running; this one's
unknown is a file that is not there, which is the normal state of a box with
the behaviour switched off or a gateway that has not yet heard a turn.

The costs are not the same size either. Failing open here means one describe
lands in one of Ryan's sentences -- the symptom this task makes rarer, still
caught by the old gate once the turn is 2.6 s old. Failing closed means SEV
goes silent for ever, which is `sev-detector.md` 15.9's silent death: the ego
guard "dropped every head-tracking clip, the feed went silent and nothing
alerted -- it was found by a human noticing the Happening block was empty".
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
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
    ONSET_REPLY_COMING,
    ONSET_REPLY_DEADLINE_WALL,
    ONSET_RUN_ID,
    ONSET_SCHEMA,
    ONSET_SEQ,
    ONSET_SESSION_ID,
    ONSET_VERSION,
    ONSET_WRITTEN_WALL,
    SWALLOWED_SITE_ONSET_VERDICT,
)
from .swallow import no_swallow_recorder

__all__ = [
    "NOT_BUSY_OFF",
    "NOT_BUSY_QUIET",
    "NOT_BUSY_SCHEMA",
    "NOT_BUSY_STALE",
    "NOT_BUSY_TIMEOUT",
    "NOT_BUSY_UNPARSEABLE",
    "NOT_BUSY_UNREADABLE",
    "OnsetReader",
    "OnsetState",
    "STALE_S",
    "default_state_path",
]

#: How old the file may be, with its writer gone, before it reads not busy.
#:
#: The rule is a CONJUNCTION on purpose, and it is the brief's: "a file older
#: than N seconds with the PID gone reads as NOT busy, never as busy". Age
#: alone would be wrong -- a healthy writer rewrites the file only when the
#: state changes, so a busy file is expected to sit untouched for the whole of
#: a turn. The PID alone would be enough in the fail-open direction, and the
#: age term is here so that one `os.kill(pid, 0)` per read is not on the hot
#: path: the check is reached only once the file is older than this.
#:
#: 5.0 s is well under `CEILING_S` (30.0), so the deadline is not what catches
#: a dead writer, and well over any interval at which a live gateway rewrites
#: the file.
STALE_S = 5.0

#: The verdicts. They are written onto `sev_held` and `sev_aborted` rows, so a
#: reader of one row can tell "he is speaking" from "the channel said nothing"
#: without the source.
NOT_BUSY_OFF = "off"
NOT_BUSY_QUIET = "quiet"
NOT_BUSY_UNREADABLE = "no_state"
NOT_BUSY_UNPARSEABLE = "unparseable"
NOT_BUSY_SCHEMA = "schema"
NOT_BUSY_TIMEOUT = "ceiling"
NOT_BUSY_STALE = "stale_writer"


def default_state_path() -> str:
    """The same path `brain.speech_onset.default_state_path` writes.

    Spelled twice because the two packages may not import each other, exactly
    like `row_keys`; the filename itself is the shared constant, so the half
    that can be misspelled is not duplicated.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(os.path.join(runtime, "hexapod", ONSET_FILENAME))
    return str(os.path.expanduser(f"~/.local/state/hexapod/{ONSET_FILENAME}"))


@dataclass(frozen=True)
class OnsetState:
    """One read. `busy` is the answer; everything else is the record."""

    busy: bool
    #: `ONSET_REASON` off the file when busy; one of the `NOT_BUSY_*` verdicts
    #: when not. Never empty, so a row never has to distinguish "" from absent.
    reason: str
    seq: int | None = None
    pid: int | None = None
    first_voiced_wall: float | None = None
    open_wall: float | None = None
    written_wall: float | None = None
    deadline_wall: float | None = None
    session_id: str | None = None
    run_id: str | None = None
    #: What the read itself cost, in microseconds. On every row, because the
    #: whole argument for a file over the store socket is this number.
    read_us: float = 0.0
    #: Wall milliseconds from the FIRST VOICED FRAME to this read. The
    #: onset-to-read latency the task asks for per event; `None` when not busy.
    onset_to_read_ms: float | None = None
    #: BRIEF 600: the run ids whose reply the brain holds as certain (its
    #: reply hold, `ONSET_REPLY_COMING`), `()` when none is or when the claim
    #: is past its leak bound or its writer is gone. Independent of `busy`:
    #: a greeting's reply is coming with nobody speaking.
    reply_coming: tuple[str, ...] = ()
    #: BRIEF 897 (b): the brain ruled the onset under way overheard
    #: (`ONSET_OVERHEARD`): a voice in the room, not a turn of his. `busy` is
    #: unchanged by it; only a reader that asks whose voice it is reads this.
    overheard: bool = False

    @property
    def his_voice(self) -> bool:
        """BRIEF 897 (b): busy, and not ruled overheard."""
        return bool(self.busy and not self.overheard)

    def as_row(self) -> dict[str, Any]:
        """The state as it goes onto a `sev_held` / `sev_aborted` row."""
        return {
            ONSET_BUSY: self.busy,
            ONSET_REASON: self.reason,
            ONSET_SEQ: self.seq,
            ONSET_PID: self.pid,
            ONSET_FIRST_VOICED_WALL: self.first_voiced_wall,
            ONSET_OPEN_WALL: self.open_wall,
            ONSET_DEADLINE_WALL: self.deadline_wall,
            ONSET_SESSION_ID: self.session_id,
            ONSET_RUN_ID: self.run_id,
            "onset_to_read_ms": self.onset_to_read_ms,
            "read_us": round(self.read_us, 1),
            ONSET_REPLY_COMING: list(self.reply_coming),
            ONSET_OVERHEARD: self.overheard,
        }


def _pid_alive(pid: int | None) -> bool:
    """`os.kill(pid, 0)`. EPERM means the process EXISTS and is not ours.

    Reading EPERM as "gone" would fail OPEN, which is the safe direction here,
    but it would also be wrong, and a wrong reading that happens to be safe is
    how a check stops measuring anything.
    """
    if not pid or pid <= 0:
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


class OnsetReader:
    """Zero-round-trip reader of the gateway's voice-busy state.

    One `open`/`read`/`close` of a few hundred bytes on tmpfs, then
    `json.loads`. No socket, no lock the brain holds, nothing to queue behind.
    """

    def __init__(self, path: str | None = None, *, enabled: bool = True,
                 now: Any = time.time, stale_s: float = STALE_S,
                 swallowed: Any = None) -> None:
        #: TASK 113 B.7: injected, defaulting to a no-op. This reader holds no
        #: store, and `_verdict` decides NOT BUSY on a torn read -- the
        #: direction that lets the consumer proceed, which nobody notices.
        self._swallowed = swallowed or no_swallow_recorder
        self.path = path or default_state_path()
        self.enabled = bool(enabled)
        self._now = now
        self.stale_s = float(stale_s)
        #: THE LOCK, and see this module's header for why it is here and not
        #: on `SpeechProbe`: three threads call `read`.
        self._lock = threading.Lock()
        self.reads = 0
        self.read_errors = 0
        self.busy_reads = 0
        self.missing = 0
        self.stale = 0
        self.expired = 0
        self.read_us_max = 0.0
        self.read_us_last = 0.0
        self.last: OnsetState | None = None

    def read(self) -> OnsetState:
        if not self.enabled:
            return OnsetState(False, NOT_BUSY_OFF)
        t0 = time.perf_counter()
        raw: bytes | None = None
        error: str | None = None
        try:
            with open(self.path, "rb") as handle:
                raw = handle.read()
        except FileNotFoundError:
            error = NOT_BUSY_UNREADABLE
        except OSError:
            error = NOT_BUSY_UNREADABLE
        state = self._verdict(raw, error)
        read_us = (time.perf_counter() - t0) * 1e6
        onset_ms = None
        if state.busy and state.first_voiced_wall is not None:
            onset_ms = round((self._now() - state.first_voiced_wall) * 1000.0, 3)
        state = OnsetState(
            state.busy, state.reason, state.seq, state.pid,
            state.first_voiced_wall, state.open_wall, state.written_wall,
            state.deadline_wall, state.session_id, state.run_id,
            read_us, onset_ms, state.reply_coming, state.overheard,
        )
        with self._lock:
            self.reads += 1
            self.read_us_last = read_us
            if read_us > self.read_us_max:
                self.read_us_max = read_us
            if state.busy:
                self.busy_reads += 1
            elif state.reason == NOT_BUSY_UNREADABLE:
                self.missing += 1
            elif state.reason in (NOT_BUSY_UNPARSEABLE, NOT_BUSY_SCHEMA):
                self.read_errors += 1
            elif state.reason == NOT_BUSY_STALE:
                self.stale += 1
            elif state.reason == NOT_BUSY_TIMEOUT:
                self.expired += 1
            self.last = state
        return state

    def _verdict(self, raw: bytes | None, error: str | None) -> OnsetState:
        """Every branch that is not a well-formed live busy returns NOT BUSY."""
        if error is not None or raw is None:
            return OnsetState(False, error or NOT_BUSY_UNREADABLE)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 -- a torn read is not busy
            self._swallowed(SWALLOWED_SITE_ONSET_VERDICT, exc)
            return OnsetState(False, NOT_BUSY_UNPARSEABLE)
        if not isinstance(obj, dict) or obj.get(ONSET_VERSION) != ONSET_SCHEMA:
            return OnsetState(False, NOT_BUSY_SCHEMA)
        seq = obj.get(ONSET_SEQ)
        pid = obj.get(ONSET_PID)
        first = obj.get(ONSET_FIRST_VOICED_WALL)
        opened = obj.get(ONSET_OPEN_WALL)
        written = obj.get(ONSET_WRITTEN_WALL)
        deadline = obj.get(ONSET_DEADLINE_WALL)
        now = float(self._now())
        common = dict(seq=seq, pid=pid, first_voiced_wall=first,
                      open_wall=opened, written_wall=written,
                      deadline_wall=deadline,
                      session_id=obj.get(ONSET_SESSION_ID),
                      run_id=obj.get(ONSET_RUN_ID),
                      reply_coming=self._reply(obj, now, written, pid))
        if not obj.get(ONSET_BUSY):
            return OnsetState(False, NOT_BUSY_QUIET, **common)
        # THE CEILING, enforced here and nowhere else: the writer puts the
        # deadline in the object so a state whose run never terminated -- a
        # turn with no run at all, `turn_null_run` -- cannot park SEV silent.
        # A missing deadline is a malformed busy and is not honoured.
        if deadline is None or now >= float(deadline):
            return OnsetState(False, NOT_BUSY_TIMEOUT, **common)
        # THE STALENESS RULE, ASYMMETRIC BY CONSTRUCTION: old AND the writer
        # gone reads not busy. It can only ever turn busy into not busy.
        if written is not None and (now - float(written)) > self.stale_s:
            if not _pid_alive(pid):
                return OnsetState(False, NOT_BUSY_STALE, **common)
        return OnsetState(True, str(obj.get(ONSET_REASON) or ""),
                          overheard=obj.get(ONSET_OVERHEARD) is True, **common)

    def _reply(self, obj: dict[str, Any], now: float, written: Any,
               pid: Any) -> tuple[str, ...]:
        """BRIEF 600: the reply hold off the object, by `busy`'s own rules: a
        claim, never manufactured. Past `ONSET_REPLY_DEADLINE_WALL` (the
        brain's leak bound), with none, or old with its writer gone, it is
        nothing."""
        ids = obj.get(ONSET_REPLY_COMING)
        if not isinstance(ids, list) or not ids:
            return ()
        deadline = obj.get(ONSET_REPLY_DEADLINE_WALL)
        try:
            if deadline is None or now >= float(deadline):
                return ()
            if written is not None and (now - float(written)) > self.stale_s \
                    and not _pid_alive(pid):
                return ()
        except (TypeError, ValueError):
            return ()
        return tuple(str(i) for i in ids if i)

    def describe(self) -> dict[str, Any]:
        with self._lock:
            last = self.last
            return {
                "enabled": self.enabled,
                "path": self.path,
                "stale_s": self.stale_s,
                "rule": ("busy is a claim and not-busy is the absence of one: "
                         "a missing, unreadable, unparseable, unknown-schema, "
                         "expired or stale-writer state all read NOT BUSY, and "
                         "nothing here ever manufactures busy"),
                "reads": self.reads,
                "busy_reads": self.busy_reads,
                "read_errors": self.read_errors,
                "missing": self.missing,
                "stale": self.stale,
                "expired": self.expired,
                "read_us_last": round(self.read_us_last, 1),
                "read_us_max": round(self.read_us_max, 1),
                "last": None if last is None else last.as_row(),
            }
