"""What the Pi's speaker actually played, per run.

TASK 135 PART B, results 118 8.5. `run_aborted` carried `speaking_audio_ms`
as its answer to "did the robot finish saying it", and that field is the
GATEWAY's own count -- PCM handed to the speaking socket, "what the Pi could
have played" (`heard.Speaking`, ruling 4). It is a true number about this
process and it is not the audible one. Results 118 8.5 read `0` on the row
while **0.32 s was audible**: 0.64 s synthesised, `cleared_samples: 5120` at
16 kHz discarded, and the figure published as "reached the room" had been
built by subtracting a DISCARD counter from the synthesis length.

**A discard counter is not a playback counter**, and `buffered_max` is a
high-water mark rather than a total, so neither of the two numbers the row
already had could answer the question. The only count of what the DEVICE was
given is the Pi's own: `samples_out` and `played_s` on `speaker_report`, which
body 0.8.7 puts on every speech row including an aborted one
(`body/src/body/frames.py:513-514`, `:543`). This module is where that number
waits between the socket that receives it and the rows that carry it.

WHY A REGISTRY AND NOT AN ARGUMENT. The two objects involved are two
different sockets on the deployed topology: `speaker_report` arrives on the
BODY socket (`brain/body/server.py` -> `body/telemetry.py:speaker_report`) and
the `run_aborted` row is written by the run engine. Neither holds the other,
and this is the shape the tree already uses four times for exactly this
problem -- `turn/heard.HEARD`, `turn/committed.COMMITS`,
`gateway_voice/speech_end_registry.SPEECH_ENDS` and
`mind_loop/speech_outcome.RECORDER`: one process-wide registry, one slot per
key, written by whoever saw the fact.

THE `turn_marks` READER IS GONE (2026-10-03), AND WITH IT THE ONLY READER ON
THE NORMAL PATH. `gateway_voice/session.py` read this registry when it wrote
the per-reply `turn_marks` row, and that row is written **1.5 to 2.0 s before**
the `speaker_report` the registry waits for: the body reports once the device
has drained, the gateway writes when it stops sending. `peek` there answered
`None` on every reply, not on an exceptional one -- non-null on 0 of 12
`turn_marks` rows since the 04:42:22Z restart, `r97fd202e8351`'s row at
11:10:07.288Z against its frame at 11:10:08.821Z. So the only rows that read
this registry are the two `run_aborted` sites in `turn/engine.py`, and the
console reads what reached the room off the `body.speaker` row instead
(`console/mind_views.py:_played_by_run`), joined by `run_id`. **The abort
ordering is argued and unmeasured:** 0 `run_aborted` rows carry the field
all-time, because no run has aborted since it landed.

KEYED BY `run_id`, WHICH IS WHY IT CANNOT LIE BY A NEAR MISS. A per-session
slot would hand a reply the previous reply's playback figure whenever the
report for its own run had not arrived -- the silent, cumulative failure
`speech_end_registry` was written about. `peek` answers for one run or it
answers `None`, and there is no nearest-in-time arm to fall into.

**`None` IS THE ANSWER WHEN NOTHING WAS REPORTED, AND IT IS NOT ZERO.** Three
zeros meaning "not measured" is a recorded fault of this repo and this field
is the one that was bitten by it: `0` says "nothing reached the room", which
is a measurement, and the absence of a report says nothing at all. The cases
that legitimately read `None` are worth naming, because the first live census
will be mostly these:

* **body 0.8.6 and earlier, and the 0.8.2 rollback.** No `samples_out` on the
  frame, or no frame at all. Additive by declaration (contract 3.11).
* **A run the body never spoke** -- a gate drop, a queue age-out, a reply
  aborted before a clause was synthesised. There is no device count because
  there was no audio.
* **A report that has not landed yet.** `chat.abort` and the cancelled
  `speaker_report` are two frames and the abort row is written first
  (`engine.py:_record_aborted` runs inside `_finalize`), so at a barge the
  abort row will often carry `None` while the `body.speaker` row written a
  moment later carries the count. That is a limit of the row's instant, not a
  gap in the measurement, and `None` is what says so.

BOUNDED, BECAUSE THE BRAIN OUTLIVES ITS RUNS. One slot per run and the
process has run thousands; `MAX_RUNS` keeps the oldest from accumulating for
ever. The eviction is by insertion order and not by age: a run id is never
re-read once its rows are written, and a cap in runs is a cap a reader can
check against the store's own run count.
"""

from __future__ import annotations

import logging
import math
import threading
from collections import OrderedDict
from typing import Any

log = logging.getLogger(__name__)

#: How many runs' figures are kept. A turn writes at most one row that reads
#: this (`run_aborted`, on an abort) and it is written within seconds of the
#: report when it is written at all, so the depth is slack and not a window.
#: It is deliberately NOT cut to match that single reader: the console joins
#: the `body.speaker` row for the normal path and a future reader on a row
#: written after the drain is the obvious place this field goes next. 512
#: is three days of Ryan's heaviest measured hour (187 turns in 26 minutes,
#: results 30 Part B.3) at the rate a single conversation sustains, and it is
#: an object count rather than a time bound so nothing here reads a clock.
MAX_RUNS = 512


def played_ms(played_s: Any) -> float | None:
    """`played_s` from a `speaker_report`, as milliseconds, or `None`.

    Pure, and the ONE place the conversion lives, so the abort row and the
    marks row cannot round differently. `None` for anything that is not a
    finite, non-negative number -- including a bool, which is an `int` in
    Python and is not a duration, and including a negative, which no count of
    samples can produce and which would read as a measurement if it were let
    through.

    The seconds come from the body already divided by `device_rate`
    (`body/src/body/frames.py:543`), so this does no arithmetic on a rate: the
    device axis is fixed on the frame and a second division here would be a
    second definition of the quantity.
    """
    if isinstance(played_s, bool) or not isinstance(played_s, (int, float)):
        return None
    value = float(played_s)
    if not math.isfinite(value) or value < 0.0:
        return None
    return round(value * 1000.0, 1)


class PlayedRegistry:
    """run id -> milliseconds the Pi's speaker handed the device."""

    __slots__ = ("_lock", "_runs")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: OrderedDict[str, float] = OrderedDict()

    def note(self, run_id: Any, played_s: Any) -> None:
        """One `speaker_report`'s `played_s`, for the run it names.

        A report with no `run_id` is dropped: invariant 11 says "the body will
        see runs it did not start", and a record about one is joinable to
        nothing. Storing it under a placeholder would be the per-session slot
        this module exists to refuse.

        A report whose `played_s` is unreadable is ALSO dropped rather than
        stored as `None`, so a later report for the same run can still fill
        the slot and a reader cannot tell "stored as unknown" from "never
        reported" -- there is only one absence.

        The newest report for a run wins. The cancel path and the drain path
        each emit one -- `body/src/body/shell/audio.py:_emit_speaker_report`
        has exactly those two callers since body 0.8.4 (task 83 Part B) -- and
        a run reaches only one of them, but a body that sent both would mean
        the device kept playing after the first, and the later count is then
        the larger.
        """
        if not run_id:
            return
        value = played_ms(played_s)
        if value is None:
            return
        key = str(run_id)
        with self._lock:
            self._runs[key] = value
            self._runs.move_to_end(key)
            while len(self._runs) > MAX_RUNS:
                self._runs.popitem(last=False)

    def peek(self, run_id: Any) -> float | None:
        """This run's figure in milliseconds, or `None`.

        NOT `take`, although only `run_aborted` reads it since 2026-10-03.
        Two sites write that row -- `_record_aborted` for an aborted run and
        `_drop_queued` for a turn that aged out of the slot -- and a reader
        that consumed the slot would make any second reading of the same run
        say "not measured" about a run that was measured. A read that mutates
        is also the wrong shape for a figure the body may report before OR
        after the row that wants it: `speech_end_registry.peek`'s rule, for
        its reason.
        """
        if not run_id:
            return None
        with self._lock:
            return self._runs.get(str(run_id))

    def forget(self, run_id: Any) -> None:
        """Drop one run's slot. Nothing in the brain calls this today; it is
        here so a caller that knows a run is finished with has a way to say so
        without reaching into the dict."""
        if not run_id:
            return
        with self._lock:
            self._runs.pop(str(run_id), None)

    def clear(self) -> None:
        """Empty the registry. Tests, and nothing else."""
        with self._lock:
            self._runs.clear()


#: The process-wide registry. `brain/body/telemetry.py` writes it;
#: `turn/engine.py` and `gateway_voice/session.py` read it. Nothing
#: constructs a second one but a test.
PLAYED = PlayedRegistry()


__all__ = ["MAX_RUNS", "PLAYED", "PlayedRegistry", "played_ms"]
