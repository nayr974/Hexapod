"""Brief 679 (2): what the tag in front of clause 1 costs, as it happens.

675b starts request 2 at clause 0's cut, and on his replies since 18:29Z on
11-28 the first thing request 2 writes is usually the tag pair
(`[EMOTION:x] [LOOK:ryan]`, ~12 tokens at ~47 ms), so clause 1's first
spoken character reaches the gateway ~560 ms after request 2's first delta.
The store had no per-delta times, so that was read by interpolating token
counts (`bench/679/gx10-1-read`). This records the two instants directly:

* `first_delta` -- the first delta this socket receives after clause 0 has
  left the cutter (request 2's first, on the live path);
* `first_word` -- the first delta after which the cutter holds speakable text
  of the second sentence (tags never reach the cutter).

They go on clause 1's trace row as `t_first_delta_ms` and `t_first_word_ms`
(`TtsTrace` clock). Ryan ruled the pause between the first and second
sentences natural (679), so nothing here changes where a clause is cut.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class HandOver:
    """One reply's clause 0 -> clause 1 instants, monotonic."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.t_cut: float | None = None
        self.t_first_delta: float | None = None
        self.t_first_word: float | None = None

    def clause0_cut(self) -> None:
        """Clause 0 has left the cutter."""
        if self.t_cut is None:
            self.t_cut = self._clock()

    def decoded(self, nchars: int) -> None:
        """A delta of `nchars` raw characters (tags included) arrived."""
        if self.t_cut is not None and nchars > 0 and self.t_first_delta is None:
            self.t_first_delta = self._clock()

    def spoke(self) -> None:
        """The cutter now holds speakable text of the second sentence."""
        if self.t_cut is not None and self.t_first_word is None:
            self.t_first_word = self._clock()

    def times(self) -> dict[str, float | None]:
        return {"first_delta": self.t_first_delta, "first_word": self.t_first_word}
