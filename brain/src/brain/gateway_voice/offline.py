"""BRIEF 423: one fixed line when the engine is down (decision 156).

"a fixed line is fine ... no need to put much effort into this". When a voice
turn ends because Tier A did not answer, the gateway speaks `OFFLINE_LINE`
through TTS, at most once per `OFFLINE_EVERY_S`, and counts it on
`/health.gateway.offline_lines`.

WHAT "THE ENGINE DOES NOT ANSWER" IS, HERE. The run's terminal frame
(`run_state`, state `error`) carrying `TierUnavailable`'s connect-failure text
(`gateway.errors.TIER_NOT_ANSWERING`, written by `gateway._map_transport` for a
refused or timed-out connect). Nothing on the voice turn's path reads the
tier's health endpoint, so a health reading is not a second trigger.

WHAT IT IS NOT. Not a turn: the run's rows (`runs`, `speech_cancelled`,
`turn_marks`, the speech outcome) are written exactly as they were, by the
code that wrote them, before this line is spoken. Nothing goes to the engine,
nothing is appended to the history, and the speech is not a reply on the
floor -- `VoiceSession.speak_fixed` sends `audio.start`, the PCM and
`audio.end` and touches none of the reply's bookkeeping.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from ..gateway.errors import TIER_NOT_ANSWERING

OFFLINE_LINE = "I'm offline for a few minutes."
#: The brief's bound: at most one line per five minutes, per process.
OFFLINE_EVERY_S = 300.0


def engine_down(state: Any, reason: Any, via: Any = "voice") -> bool:
    """A VOICE run that ended `error` because Tier A did not answer."""
    return (str(state or "") == "error" and str(via or "") == "voice"
            and TIER_NOT_ANSWERING in str(reason or ""))


class OfflineLine:
    """The five-minute bound and the counter. One per process, like `FLOOR`."""

    def __init__(self, monotonic: Callable[[], float] = time.monotonic) -> None:
        self.monotonic = monotonic
        #: Lines actually spoken: `/health.gateway.offline_lines`.
        self.lines = 0
        self._last: float | None = None

    def admit(self) -> bool:
        """True at most once per `OFFLINE_EVERY_S`; the window starts here."""
        now = self.monotonic()
        if self._last is not None and now - self._last < OFFLINE_EVERY_S:
            return False
        self._last = now
        return True

    def note_spoken(self) -> None:
        self.lines += 1

    def health(self) -> dict[str, int]:
        return {"offline_lines": self.lines}

    def reset(self) -> None:
        """Tests only."""
        self.lines = 0
        self._last = None


OFFLINE = OfflineLine()


__all__ = ["OFFLINE", "OFFLINE_EVERY_S", "OFFLINE_LINE", "OfflineLine", "engine_down"]
