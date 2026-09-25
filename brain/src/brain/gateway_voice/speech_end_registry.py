"""The `speech_end` mark's identity, carried to the socket that answers it.

TASK 95 B.5. The microphone socket writes the row that carries the true
`speech_end`; the socket that speaks the reply writes the row that carries the
RUN. On the deployed topology those are two sockets and two rows, and gx10-1's
live reader pairs them on `socket_id` plus time.

**That pairing fails silently and cumulatively.** One socket writes many rows
(24 over 20 minutes, gx10-1's read). An utterance that is never answered has a
`speech_end` row and no reply row, and a slow reply is overtaken by the next
utterance -- either way a nearest-in-time join hands a reply the wrong anchor,
every later reading on that socket is measured from the wrong end of speech,
and nothing in the output says so.

So the reply names the mark it answers. This is the same shape the tree already
uses three times for exactly this problem -- `turn/committed.COMMITS`,
`turn/heard.HEARD`, and `mind_loop/speech_outcome.RECORDER` -- one
process-wide registry, one slot per session, written by whoever saw the mark.

**It is a HINT and the reader says so.** `marks.join_speech_end` labels every
pairing `key` or `time`, so a column mixing the two is still readable. A slot
older than `MAX_AGE_S` is refused rather than returned, because a stale anchor
is worse than no anchor: it would be labelled `key` and be wrong.
"""

from __future__ import annotations

import threading
import time

#: A `speech_end` older than this cannot be the one the reply in hand answers.
#: The longest chain measured on this stack is eos -> first sound at p50
#: 3,134.6 ms (results 95 Part A, gx10-1), and Tier B's slowest production
#: shape is the describe at ~3.2 s e2e (results 102 Part B). 30 s is an order
#: outside both and still far inside the 11.4 s p25 gap between one commit and
#: the next speech start (results 48 Part A). It is a staleness guard, not a
#: matching window: the key either matches a row exactly or it is not used.
MAX_AGE_S: float = 30.0


class SpeechEndRegistry:
    """session id -> the wall-clock ISO stamp of its last `speech_end`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._slots: dict[str, tuple[str, float]] = {}

    def note(self, session_id: str, anchor_ts: str, *, now: float | None = None) -> None:
        """Record the stamp the microphone socket's row will carry."""
        if not session_id or not anchor_ts:
            return
        with self._lock:
            self._slots[str(session_id)] = (str(anchor_ts),
                                            time.time() if now is None else now)

    def peek(self, session_id: str, *, now: float | None = None) -> str | None:
        """The stamp, or `None` when there is none or it is too old to be this one.

        NOT `take`: the slot is left in place. A turn can write more than one
        row (a cut, a null run, the reply) and each of them answers the same
        mark; clearing on the first would silently drop the key from the rest
        and the reader would fall back to time without anything being wrong.
        """
        if not session_id:
            return None
        with self._lock:
            slot = self._slots.get(str(session_id))
            if slot is None:
                return None
            stamp, at = slot
            if ((time.time() if now is None else now) - at) > MAX_AGE_S:
                return None
            return stamp

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._slots.pop(str(session_id), None)


#: Process-wide, as `COMMITS` and `HEARD` are.
SPEECH_ENDS = SpeechEndRegistry()
