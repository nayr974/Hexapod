"""When the endpointer committed the turn, carried across the submit boundary.

TASK 48 PART B, instrument 3. Results 48 Part A: **"a user turn row's `ts` is
its admission time, not its commit time": 31 of 147 user rows sit >150 ms from
any final**, so the sequences under study could not be ordered from turn rows
at all and the pair population had to be built on `reason=final` `turn_marks`
instead.

WHY A REGISTRY AND NOT A FIELD ON THE FRAME. On the deployed topology the
microphone socket is `drive=0`: the gateway session runs the endpointer, emits
the `final` frame, and then the **Pi** submits that transcript back as
`chat.send` over `/robot` (`brain/body/server.py`). The commit time is known
in this process and the turn that carries it is not the object that reaches
the engine, so the two have to be joined somewhere. `chat.send` has no
`committed_at` field on the wire today, and adding one is a body-protocol
change on a box this task may not touch.

So this is the same shape the same problem already has twice in this tree --
`brain/turn/heard.py`'s `HEARD` (the gateway writes what it was hearing, the
engine reads it onto the abort row) and
`mind_loop/speech_outcome.RECORDER.apply_pending` (a mark that arrives before
the turn row exists is held and applied when the row is persisted). One
process-wide registry, one slot per session, written by whoever saw the
commit and taken by the next turn admitted on that session.

**IT IS A FALLBACK AND IT SAYS SO ON THE ROW.** `Turn.committed_at`, set
directly by a submitter that knows, always wins; `commit_source` on
`turn_admitted` records which of the two answered, or `none`. A stale slot
cannot be mistaken for a fresh one: `take` refuses anything older than
`MAX_AGE_S` and a taken slot is cleared, so one commit is claimed by one turn
and never by the next.
"""

from __future__ import annotations

import threading
import time

#: How long a commit mark may wait for its turn before it is not that turn's.
#: `eos -> commit` is 352 ms and the final lands ~470 ms after eos (results
#: 47, n=66 turns), and the Pi's round trip adds its own; 5 s is far outside
#: every one of those and far inside the 11.4 s p25 gap between one commit and
#: the next speech start (results 48 Part A, n=135 pairs). It is a staleness
#: guard, not a matching window.
#:
#: **(2026-09-24: the 352 ms is history and the bound is untouched by its
#: replacement.** Ryan raised `BRAIN_VOICE_MIN_SILENCE_S` from 0.35 to 0.5
#: that day, and `eos -> commit` now measures **511.977 ms** -- one reading,
#: on the `turn_marks` row stamped 2026-09-24T05:57:48.708Z, n = 1, the VAD's
#: 512-sample window rounding 0.5 s up to 8,192 samples. The `commit -> final`
#: term has moved too: **46.5 ms p50 / 93.6 p90 over n = 5,093** of Ryan's own
#: turns, `bench/82/gx10-1/a1_distributions.txt:130-145`, against the ~118 ms
#: the results-47 figure implied. Both corrections make the sum ~0.6 s, still
#: an order inside 5 s, so the argument for the bound is unchanged.**
MAX_AGE_S: float = 5.0


class CommitRegistry:
    """Session id -> the wall-clock second the endpointer committed."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._at: dict[str, float] = {}

    def note(self, session_id: str, at: float) -> None:
        """The gateway saw the commit. Overwrites: the newest wins, which is
        the ruling this whole task implements."""
        if not session_id:
            return
        with self._lock:
            self._at[session_id] = float(at)

    def take(self, session_id: str, *, now: float | None = None) -> float | None:
        """Claim this session's commit mark, once. None if absent or stale."""
        now = time.time() if now is None else now
        with self._lock:
            at = self._at.pop(session_id, None)
        if at is None or (now - at) > MAX_AGE_S or at > now + 1.0:
            return None
        return at

    def peek(self, session_id: str) -> float | None:
        with self._lock:
            return self._at.get(session_id)

    def forget(self, session_id: str) -> None:
        with self._lock:
            self._at.pop(session_id, None)

    def clear(self) -> None:
        """Tests, and nothing else."""
        with self._lock:
            self._at.clear()


#: The one registry. `gateway_voice/session.py` notes, `turn/engine.py` takes.
COMMITS = CommitRegistry()

__all__ = ["COMMITS", "MAX_AGE_S", "CommitRegistry"]
